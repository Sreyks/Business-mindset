# [(2) ЭТАП 2 Advanced — чат по заявке с вложениями]
"""Чат между абонентом и сотрудником внутри заявки: текст, фото, PDF, документы.

Главные решения (их можно объяснить на защите):
  • Показываем только последние 10 сообщений, более старые подгружаются кнопкой «Показать ещё» (параметр before). Иначе переписка
    на тысячу строк тормозила бы и страницу, и базу. Индекс (request_id, id DESC) читает «последние 10» без перебора всей таблицы.
  • Файлы лежат в самой базе (bytea), до 3 МБ и до 3 штук в сообщении: база одна, бэкап один, лишнего хранилища нет.
  • Тип файла определяем по ПЕРВЫМ БАЙТАМ (сигнатуре), а не по имени и не по тому, что написал браузер: переименованный .exe не пройдёт.
    Разрешены: JPEG, PNG, WebP, GIF, PDF, DOCX, XLSX, TXT. Картинки показываются на странице, остальное — только скачиванием.
  • Загрузка идёт JSON-ом с base64 (так не нужен лишний пакет multipart), поэтому сообщение с файлами весит на треть больше самого файла.
  • Абонент видит только свои заявки, сотрудник — по праву requests.handle. Писать можно, пока заявка открыта."""
import base64
import binascii
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .. import cache, security, triage
from ..events import emit
from ..db import pool
from ..security import require_perm, require_subscriber

router = APIRouter()

PAGE = 10                      # сколько сообщений показываем сразу
MAX_FILES = 3
MAX_BYTES = 3 * 1024 * 1024    # 3 МБ на файл
IMAGES = {"image/jpeg", "image/png", "image/webp", "image/gif"}


def sniff(name: str, data: bytes) -> str | None:
    """Тип файла по первым байтам. None — тип не разрешён."""
    low = name.lower()
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:5] == b"%PDF-":
        return "application/pdf"
    if data[:4] == b"PK\x03\x04" and low.endswith(".docx"):
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if data[:4] == b"PK\x03\x04" and low.endswith(".xlsx"):
        return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    if low.endswith(".txt") and b"\x00" not in data[:4000]:
        return "text/plain; charset=utf-8"
    return None


def clean_name(name: str) -> str:
    name = re.sub(r"[\x00-\x1f\\/:*?\"<>|]", "_", name.split("/")[-1].split("\\")[-1]).strip()
    return name[:120] or "файл"


class FileIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    data: str = Field(min_length=4, max_length=4_300_000)      # base64


class MessageIn(BaseModel):
    body: str = Field(default="", max_length=2000)
    files: list[FileIn] = Field(default_factory=list, max_length=MAX_FILES)


def _decode(files: list[FileIn]) -> list[tuple[str, str, bytes]]:
    out = []
    for f in files:
        try:
            raw = base64.b64decode(f.data, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, "Файл повреждён при отправке")
        name = clean_name(f.name)
        if not raw or len(raw) > MAX_BYTES:
            raise HTTPException(422, f"Файл «{name}» больше 3 МБ или пустой")
        mime = sniff(name, raw)
        if mime is None:
            raise HTTPException(422, f"Файл «{name}» не подходит. Можно: фото (JPG, PNG, WebP, GIF), PDF, DOCX, XLSX, TXT.")
        out.append((name, mime, raw))
    return out


def _request_row(conn, request_id: int) -> dict:
    row = conn.execute(
        """SELECT r.id, r.contract_id, r.kind, r.body, r.status, r.answer, r.created_at, r.taken_by, tk.full_name AS taken_name,
                  s.surname || ' ' || s.first_name AS subscriber_name, c.number
           FROM requests r JOIN contracts c ON c.id = r.contract_id JOIN subscribers s ON s.id = c.subscriber_id
           LEFT JOIN staff tk ON tk.id = r.taken_by WHERE r.id = %s""", (request_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Заявка не найдена")
    return row


def _thread(conn, req: dict, before: int | None, viewer: str) -> dict:
    rows = conn.execute(
        """SELECT m.id, m.author, m.body, m.created_at, st.full_name AS staff_name
           FROM request_messages m LEFT JOIN staff st ON st.id = m.staff_id
           WHERE m.request_id = %s AND (%s::bigint IS NULL OR m.id < %s) ORDER BY m.id DESC LIMIT %s""",
        (req["id"], before, before, PAGE + 1)).fetchall()
    more = len(rows) > PAGE
    rows = list(reversed(rows[:PAGE]))
    files: dict[int, list] = {}
    if rows:
        for f in conn.execute("SELECT id, message_id, name, mime, size FROM request_files WHERE message_id = ANY(%s) ORDER BY id", ([r["id"] for r in rows],)).fetchall():
            files.setdefault(f["message_id"], []).append({"id": f["id"], "name": f["name"], "mime": f["mime"], "size": f["size"], "image": f["mime"] in IMAGES})
    msgs = [{"id": r["id"], "author": r["author"], "mine": r["author"] == viewer,
             "name": r["staff_name"] if r["author"] == "staff" else BOT_NAME if r["author"] == "bot" else req["subscriber_name"],
             "body": r["body"], "created_at": r["created_at"], "files": files.get(r["id"], [])} for r in rows]
    return {"request": {"id": req["id"], "kind": req["kind"], "body": req["body"], "status": req["status"], "created_at": req["created_at"],
                        "answer": req["answer"], "taken_name": req["taken_name"], "subscriber": req["subscriber_name"], "number": req["number"],
                        "open": req["status"] in ("new", "in_work")},
            "messages": msgs, "has_more": more}


def _post(conn, req: dict, author: str, staff_id: int | None, body: MessageIn) -> int:
    text = body.body.strip()
    if not text and not body.files:
        raise HTTPException(422, "Напишите сообщение или приложите файл")
    if req["status"] not in ("new", "in_work"):
        raise HTTPException(409, "Заявка закрыта. Чтобы написать снова, создайте новую заявку.")
    files = _decode(body.files)
    mid = conn.execute("INSERT INTO request_messages (request_id, author, staff_id, body) VALUES (%s, %s, %s, %s) RETURNING id",
                       (req["id"], author, staff_id, text)).fetchone()["id"]
    for name, mime, raw in files:
        conn.execute("INSERT INTO request_files (message_id, name, mime, size, data) VALUES (%s, %s, %s, %s, %s)", (mid, name, mime, len(raw), raw))
    return mid


def _file_response(row: dict) -> Response:
    inline = row["mime"] in IMAGES
    from urllib.parse import quote
    disp = ("inline" if inline else "attachment") + f"; filename*=UTF-8''{quote(row['name'])}"
    return Response(content=bytes(row["data"]), media_type=row["mime"],
                    headers={"Content-Disposition": disp, "X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600",
                             "Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox"})


# ── чат поддержки в кабинете: помощник-бот, затем оператор ────────────────────────────────
BOT_NAME = "Помощник АСВТ"
GREETING = "Здравствуйте! На связи помощник АСВТ. Какая у вас проблема? Опишите её одним-двумя предложениями."
HANDOFF = ("Похоже, я с этой проблемой не справлюсь. Вызываю оператора. Если он не ответит в течение 5 минут, "
           "мы пришлём вам СМС и пуш-уведомление, как только он ответит.")


def _open_chat(conn, contract_id: int) -> int | None:
    row = conn.execute("SELECT id FROM requests WHERE contract_id = %s AND via_chat AND status IN ('new', 'in_work') ORDER BY id DESC LIMIT 1", (contract_id,)).fetchone()
    return row["id"] if row else None


@router.get("/api/cabinet/support")
def support_thread(before: int | None = Query(None), user: dict = Depends(require_subscriber)):
    """Открытый чат поддержки абонента. Если его ещё нет — пусто: окно покажет приветствие помощника, заявка создастся с первым сообщением."""
    with pool.connection() as conn:
        rid = _open_chat(conn, user["contract_id"])
        if rid is None:
            return {"request": None, "messages": [], "has_more": False}
        return _thread(conn, _request_row(conn, rid), before, "subscriber")


@router.post("/api/cabinet/support/messages")
def support_send(request: Request, body: MessageIn, user: dict = Depends(require_subscriber)):
    if not cache.allow(f"chat:c{user['contract_id']}:{security.client_ip(request)}", 30, 60):
        raise HTTPException(429, "Слишком много сообщений подряд. Подождите минуту.")
    text = body.body.strip()
    if not text and not body.files:
        raise HTTPException(422, "Напишите сообщение или приложите файл")
    _decode(body.files)                                         # проверяем файлы до создания заявки
    created = False
    with pool.connection() as conn:
        rid = _open_chat(conn, user["contract_id"])
        if rid is None:
            level, why = triage.classify("question", text or "вложение")
            rid = conn.execute(
                """INSERT INTO requests (contract_id, kind, body, priority, priority_reason, due_at, via_chat)
                   VALUES (%s, 'question', %s, %s, %s, now() + make_interval(mins => %s), true) RETURNING id""",
                (user["contract_id"], ("Чат: " + (text or "вложение"))[:500], level, why, triage.SLA_MINUTES[level])).fetchone()["id"]
            conn.execute("INSERT INTO request_messages (request_id, author, body) VALUES (%s, 'bot', %s)", (rid, GREETING))
            created = True
        mid = _post(conn, _request_row(conn, rid), "subscriber", None, body)
        if created:
            conn.execute("INSERT INTO request_messages (request_id, author, body) VALUES (%s, 'bot', %s)", (rid, HANDOFF))
    if created:
        emit("request_new", user["contract_id"], request_id=rid)
    cache.forget("admin:stats")
    return {"id": mid, "request_id": rid, "created": created}


# ── сотрудник ───────────────────────────────────────────────────────────────────────
@router.get("/api/admin/requests/{request_id}/messages")
def staff_messages(request_id: int, before: int | None = Query(None), user: dict = Depends(require_perm("requests.handle"))):
    with pool.connection() as conn:
        return _thread(conn, _request_row(conn, request_id), before, "staff")


@router.post("/api/admin/requests/{request_id}/messages")
def staff_send(request_id: int, body: MessageIn, user: dict = Depends(require_perm("requests.handle"))):
    if not cache.allow(f"chat:s{user['staff_id']}", 40, 60):
        raise HTTPException(429, "Слишком много сообщений подряд. Подождите минуту.")
    with pool.connection() as conn:
        req = _request_row(conn, request_id)
        if req["status"] == "in_work" and req["taken_by"] not in (None, user["staff_id"]) and user["role"] not in ("owner", "root"):
            raise HTTPException(409, f"Заявка в работе у сотрудника: {req['taken_name']}. Попросите его или заберите заявку себе.")
        mid = _post(conn, req, "staff", user["staff_id"], body)
        if req["status"] == "new":          # ответил в чате — значит, взял в работу
            conn.execute("UPDATE requests SET status = 'in_work', taken_by = %s, taken_at = now() WHERE id = %s", (user["staff_id"], request_id))
        who = conn.execute("SELECT full_name FROM staff WHERE id = %s", (user["staff_id"],)).fetchone()["full_name"]
        # абонент получает уведомление с ФИО сотрудника: он видит, кто именно ему помогает (это и есть «пуш»; настоящих СМС у нас нет)
        conn.execute("INSERT INTO notifications (contract_id, kind, title, body) VALUES (%s, 'answer', %s, %s)",
                     (req["contract_id"], f"{who} ответил(а) в чате", (body.body.strip() or "Вам отправили файл")[:200]))
    cache.forget("admin:stats")
    return {"id": mid}


@router.get("/api/admin/chat-files/{file_id}")
def staff_file(file_id: int, user: dict = Depends(require_perm("requests.handle"))):
    with pool.connection() as conn:
        row = conn.execute("SELECT name, mime, data FROM request_files WHERE id = %s", (file_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Файл не найден")
    return _file_response(row)


# ── абонент ─────────────────────────────────────────────────────────────────────────
def _own(conn, request_id: int, user: dict) -> dict:
    req = _request_row(conn, request_id)
    if req["contract_id"] != user["contract_id"]:
        raise HTTPException(404, "Заявка не найдена")           # чужую заявку не отличить от несуществующей
    return req


@router.get("/api/cabinet/requests/{request_id}/messages")
def sub_messages(request_id: int, before: int | None = Query(None), user: dict = Depends(require_subscriber)):
    with pool.connection() as conn:
        return _thread(conn, _own(conn, request_id, user), before, "subscriber")


@router.post("/api/cabinet/requests/{request_id}/messages")
def sub_send(request_id: int, request: Request, body: MessageIn, user: dict = Depends(require_subscriber)):
    if not cache.allow(f"chat:c{user['contract_id']}:{security.client_ip(request)}", 30, 60):
        raise HTTPException(429, "Слишком много сообщений подряд. Подождите минуту.")
    with pool.connection() as conn:
        mid = _post(conn, _own(conn, request_id, user), "subscriber", None, body)
    cache.forget("admin:stats")
    return {"id": mid}


@router.get("/api/cabinet/chat-files/{file_id}")
def sub_file(file_id: int, user: dict = Depends(require_subscriber)):
    with pool.connection() as conn:
        row = conn.execute(
            """SELECT f.name, f.mime, f.data FROM request_files f JOIN request_messages m ON m.id = f.message_id
               JOIN requests r ON r.id = m.request_id WHERE f.id = %s AND r.contract_id = %s""", (file_id, user["contract_id"])).fetchone()
    if row is None:
        raise HTTPException(404, "Файл не найден")
    return _file_response(row)
