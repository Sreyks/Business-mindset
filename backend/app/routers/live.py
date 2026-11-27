# [(2) ЭТАП 2 Advanced — живая лента для сотрудников: новые заявки появляются сами]
"""Новая заявка абонента или обращение гостя сразу видны сотрудникам — страницу обновлять не нужно.

Как это работает (SSE, «живая труба», как у абонентских уведомлений, но для сотрудников):
  1) сотрудник открывает рабочее место, страница один раз открывает GET /api/admin/stream;
  2) сервер каждые 2 секунды спрашивает у PostgreSQL «есть ли заявки новее последней, что я отправил?» и присылает их событием
     `incoming` (уровень срочности, текст, кто и когда). Когда меняется очередь (кто-то ответил, поменял уровень) —
     присылает событие `counts` с числом открытых по уровням и просроченных;
  3) страница показывает всплывающую строку, мигающий счётчик и сама обновляет список.
Почему опрос базы, а не Redis: лента работает и на ноутбуке без Redis, и в Docker — база одна, и она единственный источник правды.
Что видит сотрудник, решает право: заявки абонентов — `requests.handle`, обращения гостей — `inquiries.handle`."""
import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from .. import security
from ..db import pool
from ..security import require_staff

router = APIRouter()
POLL_SECONDS = 2


def cursors() -> tuple[int, int]:
    """С какого номера слушать: только то, что придёт ПОСЛЕ открытия ленты (старое сотрудник и так видит в списках)."""
    with pool.connection() as conn:
        a = conn.execute("SELECT COALESCE(max(id), 0) AS m FROM requests").fetchone()["m"]
        b = conn.execute("SELECT COALESCE(max(id), 0) AS m FROM inquiries").fetchone()["m"]
    return a, b


def fetch_new(req_after: int, inq_after: int, can_req: bool, can_inq: bool) -> tuple[list[dict], int, int]:
    """Новые заявки и обращения (номер больше последнего отправленного). Возвращает события и новые «закладки»."""
    events: list[dict] = []
    with pool.connection() as conn:
        if can_req:
            for r in conn.execute(
                    """SELECT r.id, r.kind, r.body, r.priority, r.priority_reason, r.created_at, r.due_at,
                              c.number, s.surname || ' ' || s.first_name AS name
                       FROM requests r JOIN contracts c ON c.id = r.contract_id JOIN subscribers s ON s.id = c.subscriber_id
                       WHERE r.id > %s ORDER BY r.id LIMIT 50""", (req_after,)).fetchall():
                events.append({"src": "request", "id": r["id"], "kind": r["kind"], "priority": r["priority"], "reason": r["priority_reason"],
                               "name": r["name"], "number": r["number"], "text": r["body"][:160],
                               "created_at": r["created_at"], "due_at": r["due_at"]})
                req_after = max(req_after, r["id"])
        if can_inq:
            for r in conn.execute(
                    """SELECT id, kind, name, body, priority, priority_reason, created_at, due_at
                       FROM inquiries WHERE id > %s ORDER BY id LIMIT 50""", (inq_after,)).fetchall():
                events.append({"src": "inquiry", "id": r["id"], "kind": r["kind"], "priority": r["priority"], "reason": r["priority_reason"],
                               "name": r["name"], "number": None, "text": r["body"][:160],
                               "created_at": r["created_at"], "due_at": r["due_at"]})
                inq_after = max(inq_after, r["id"])
    events.sort(key=lambda e: ({"red": 0, "orange": 1, "green": 2}[e["priority"]], e["created_at"]))
    return events, req_after, inq_after


def counts(can_req: bool, can_inq: bool) -> dict:
    """Сколько открытых по уровням и сколько просрочено — для счётчиков в меню."""
    out: dict = {}
    with pool.connection() as conn:
        for key, table, allowed in (("requests", "requests", can_req), ("inquiries", "inquiries", can_inq)):
            if not allowed:
                continue
            row = conn.execute(
                f"""SELECT count(*) FILTER (WHERE priority = 'red')    AS red,
                           count(*) FILTER (WHERE priority = 'orange') AS orange,
                           count(*) FILTER (WHERE priority = 'green')  AS green,
                           count(*) FILTER (WHERE due_at < now())      AS overdue
                    FROM {table} WHERE status IN ('new', 'in_work')""").fetchone()   # имя таблицы — из нашего списка выше, не от пользователя
            out[key] = dict(row)
    return out


def _json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, default=lambda o: o.isoformat())


@router.get("/api/admin/stream")
async def staff_stream(request: Request, user: dict = Depends(require_staff)):
    perms = security.perms_for(user)
    can_req, can_inq = "requests.handle" in perms, "inquiries.handle" in perms
    if not (can_req or can_inq):
        raise HTTPException(403, "Лента заявок доступна тем, кто разбирает заявки или обращения")

    async def events():
        req_after, inq_after = await asyncio.to_thread(cursors)
        last = await asyncio.to_thread(counts, can_req, can_inq)
        yield f"retry: 4000\nevent: hello\ndata: {_json(last)}\n\n"
        quiet = 0
        while not await request.is_disconnected():
            await asyncio.sleep(POLL_SECONDS)
            try:
                new, req_after, inq_after = await asyncio.to_thread(fetch_new, req_after, inq_after, can_req, can_inq)
                now = await asyncio.to_thread(counts, can_req, can_inq)
            except Exception:       # база на мгновение недоступна — следующая попытка через 2 секунды
                continue
            for e in new:
                yield f"event: incoming\ndata: {_json(e)}\n\n"
            if now != last or new:
                last = now
                yield f"event: counts\ndata: {_json(now)}\n\n"
                quiet = 0
            else:
                quiet += POLL_SECONDS
                if quiet >= 15:     # раз в 15 секунд «я жив», чтобы прокси не закрыл молчащее соединение
                    yield ": ping\n\n"
                    quiet = 0

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
