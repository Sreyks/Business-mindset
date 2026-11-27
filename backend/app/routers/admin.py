# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: админка оператора]
"""Рабочее место оператора: статистика, абоненты, договор, паспорт, операции, заявки, журнал."""
import os
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import cache, triage
from ..db import pool
from ..events import emit
from ..security import require_perm
from ..shared import _like, _like_variants, audit, contract_card, ledger

PASSPORT_KEY = os.environ.get("PASSPORT_KEY", "")   # ключ шифрования паспортов (лежит в .env, не в коде)

router = APIRouter()


# ── Админка оператора ─────────────────────────────────────────────────────
@router.get("/api/admin/stats")
def admin_stats(user: dict = Depends(require_perm("stats.view"))):
    def load():
        with pool.connection() as conn:
            return conn.execute(
                """SELECT (SELECT count(*) FROM subscribers)                         AS subscribers,
                          (SELECT count(*) FROM contracts WHERE status = 'active')    AS active_contracts,
                          (SELECT count(*) FROM v_balance WHERE balance_kop < 0)      AS debtors,
                          (SELECT COALESCE(sum(balance_kop), 0)::bigint FROM v_balance) AS total_balance_kop,
                          (SELECT count(*) FROM requests WHERE status IN ('new', 'in_work')) AS open_requests,
                          (SELECT count(*) FROM inquiries WHERE status IN ('new', 'in_work')) AS open_inquiries,
                          (SELECT count(*) FROM operations)                           AS operations,
                          (SELECT count(*) FROM requests WHERE status = 'in_work')    AS in_work_requests,
                          (SELECT count(*) FROM requests WHERE status IN ('new', 'in_work') AND due_at < now()) AS overdue_requests,
                          (SELECT count(*) FROM requests WHERE status = 'done' AND answered_at >= date_trunc('day', now()))  AS done_today,
                          (SELECT count(*) FROM requests WHERE status = 'done' AND answered_at >= now() - interval '3 days') AS done_3d,
                          (SELECT count(*) FROM requests WHERE status = 'done' AND answered_at >= now() - interval '7 days') AS done_7d,
                          (SELECT count(*) FROM requests WHERE status = 'rejected' AND answered_at >= now() - interval '7 days') AS rejected_7d,
                          (SELECT count(*) FROM requests WHERE created_at >= date_trunc('day', now())) AS new_today,
                          (SELECT count(*) FROM contract_services WHERE status = 'pending') AS pending_services,
                          (SELECT count(*) FROM pending_changes WHERE status = 'pending') AS pending_changes""").fetchone()
    return cache.cached("admin:stats", 15, load)   # тяжёлые count(*) — не чаще раза в 15 секунд


@router.get("/api/admin/subscribers")
def admin_subscribers(q: str = "", debtors: bool = False, offset: int = 0,
                      user: dict = Depends(require_perm("subscribers.view"))):
    q = q.strip()[:100]
    with pool.connection() as conn:
        rows = conn.execute(
            """SELECT c.id AS contract_id, c.number, c.status,
                      s.surname || ' ' || s.first_name || ' ' || s.patronymic AS full_name,
                      s.phone, t.code AS tariff_code, b.balance_kop
               FROM contracts c
               JOIN subscribers s ON s.id = c.subscriber_id
               LEFT JOIN tariffs t ON t.id = c.tariff_id
               JOIN v_balance b   ON b.contract_id = c.id
               WHERE (%(q)s = ''
                      OR c.number = %(q)s
                      OR (s.surname || ' ' || s.first_name || ' ' || s.patronymic) LIKE ANY(%(likes)s)   -- lower() в этой базе не понимает кириллицу, поэтому сравниваем с тремя написаниями запроса
                      OR (%(contacts)s AND s.phone LIKE %(like)s))   -- по телефону ищут только те, кто его видит
                 AND (NOT %(debtors)s OR b.balance_kop < 0)
               ORDER BY s.surname, s.first_name, c.number
               LIMIT 50 OFFSET %(offset)s""",
            {"q": q, "like": _like(q), "likes": _like_variants(q), "contacts": "subscribers.contacts" in user["perms"], "debtors": debtors, "offset": max(0, offset)}).fetchall()
    if "subscribers.contacts" not in user["perms"]:      # роль без права на контакты (например, техподдержка) телефон не видит
        for r in rows:
            r["phone"] = None
    return rows


@router.get("/api/admin/contracts/{contract_id}")
def admin_contract(contract_id: int, user: dict = Depends(require_perm("subscribers.view"))):
    with pool.connection() as conn:
        card = contract_card(conn, contract_id)
        card["operations"] = ledger(conn, contract_id) if "operations.view" in user["perms"] else []
        # для сотрудника у заявки видно, кто её ведёт, срок и сколько сообщений в чате
        card["pending_changes"] = conn.execute(
            """SELECT c.id, c.kind, c.summary, c.apply_at, c.requested_by, s.full_name AS requested_name
               FROM pending_changes c LEFT JOIN staff s ON s.id = c.requested_by
               WHERE c.contract_id = %s AND c.status = 'pending' ORDER BY c.apply_at""", (contract_id,)).fetchall()
        card["requests"] = conn.execute(
            """SELECT r.id, r.kind, r.body, r.status, r.answer, r.created_at, r.answered_at, r.priority, r.priority_reason, r.due_at,
                      (r.due_at < now() AND r.status IN ('new', 'in_work')) AS overdue, r.via_chat, r.taken_by, tk.full_name AS taken_name,
                      (SELECT count(*) FROM request_messages m WHERE m.request_id = r.id) AS messages
               FROM requests r LEFT JOIN staff tk ON tk.id = r.taken_by
               WHERE r.contract_id = %s ORDER BY r.created_at DESC, r.id DESC LIMIT 50""", (contract_id,)).fetchall()
        audit(conn, user, contract_id, "card_view")
    if "subscribers.contacts" not in user["perms"]:
        for k in ("phone", "email", "reg_address", "service_address", "birth_date"):
            card[k] = None
    card["can"] = sorted(user["perms"])                  # фронт по этому списку рисует кнопки
    return card


@router.post("/api/admin/contracts/{contract_id}/passport")
def admin_passport(contract_id: int, user: dict = Depends(require_perm("subscribers.view"))):
    """Полный паспорт не показывается НИКОМУ (с миграции 011). Сотрудник видит только две последние цифры и может проверить
    последние четыре цифры при сбросе пароля. Адрес оставлен, чтобы старый клиент получил понятный отказ, а не 404."""
    raise HTTPException(410, "Паспорт целиком не показывается никому. Доступны две последние цифры и проверка по последним четырём.")


class OperationIn(BaseModel):
    kind: Literal["payment", "correction", "refund"]
    amount_kop: int = Field(ge=-10_000_000, le=10_000_000)
    comment: str = Field(min_length=3, max_length=500)


@router.post("/api/admin/contracts/{contract_id}/operations")
def admin_add_operation(contract_id: int, body: OperationIn, user: dict = Depends(require_perm("operations.add"))):
    """Баланс меняет ТОЛЬКО Разработчик системы. Это второй замок поверх прав: даже если право кому-то выдали по ошибке, адрес откажет.
    Третий замок — триггер operations_only_root в базе (миграция 013)."""
    if user["role"] != "root":
        raise HTTPException(403, "Баланс может менять только Разработчик системы")
    titles = {"payment": "Платёж через оператора", "correction": "Корректировка", "refund": "Возврат средств"}
    if body.amount_kop == 0:
        raise HTTPException(422, "Сумма не может быть нулевой")
    with pool.connection() as conn:
        # Правила знака (платёж > 0, возврат < 0) проверит сама база через CHECK
        row = conn.execute(
            """INSERT INTO operations (contract_id, kind, amount_kop, title, staff_id, comment)
               VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
            (contract_id, body.kind, body.amount_kop, titles[body.kind], user["staff_id"],
             body.comment.strip())).fetchone()
        audit(conn, user, contract_id, "operation_add", f"{body.kind} {body.amount_kop} коп.")
    return {"id": row["id"]}


@router.get("/api/admin/requests")
def admin_requests(status: str = "open", user: dict = Depends(require_perm("requests.handle"))):
    statuses = {"open": ("new", "in_work"), "closed": ("done", "rejected")}.get(status, ("new", "in_work"))
    with pool.connection() as conn:
        return conn.execute(
            """SELECT r.id, r.kind, r.body, r.status, r.answer, r.created_at, r.answered_at,
                      r.priority, r.priority_reason, r.due_at, (r.due_at < now() AND r.status IN ('new', 'in_work')) AS overdue,
                      r.via_chat, r.taken_by, tk.full_name AS taken_name, r.taken_at,
                      (SELECT count(*) FROM request_messages m WHERE m.request_id = r.id) AS messages,
                      c.id AS contract_id, c.number, s.surname || ' ' || s.first_name AS name
               FROM requests r
               JOIN contracts c   ON c.id = r.contract_id
               JOIN subscribers s ON s.id = c.subscriber_id
               LEFT JOIN staff tk ON tk.id = r.taken_by
               WHERE r.status = ANY(%s)
               ORDER BY CASE WHEN r.status IN ('new', 'in_work') THEN CASE r.priority WHEN 'red' THEN 0 WHEN 'orange' THEN 1 ELSE 2 END END,
                        r.created_at DESC LIMIT 100""", (list(statuses),)).fetchall()


class PriorityIn(BaseModel):
    priority: Literal["green", "orange", "red"]


@router.post("/api/admin/requests/{request_id}/priority")
def admin_request_priority(request_id: int, body: PriorityIn, user: dict = Depends(require_perm("requests.handle", "requests.priority"))):
    """Сотрудник меняет уровень срочности вручную (светофор). Срок ответа пересчитывается от времени создания."""
    with pool.connection() as conn:
        row = conn.execute(
            """UPDATE requests SET priority = %s, priority_reason = 'изменил сотрудник', priority_by = %s,
                      due_at = created_at + make_interval(mins => %s) WHERE id = %s RETURNING contract_id""",
            (body.priority, user["staff_id"], triage.SLA_MINUTES[body.priority], request_id)).fetchone()
        if row is None:
            raise HTTPException(404, "Заявка не найдена")
        audit(conn, user, row["contract_id"], "priority_change", f"заявка {request_id} → {body.priority}")
    cache.forget("admin:stats")
    return {"ok": True, "priority": body.priority}


@router.get("/api/admin/requests/summary")
def admin_requests_summary(user: dict = Depends(require_perm("requests.handle"))):
    """Числа для верхнего блока страницы «Заявки»: открытые, в работе, закрытые, всего."""
    with pool.connection() as conn:
        return conn.execute(
            """SELECT count(*) FILTER (WHERE status = 'new')                    AS new,
                      count(*) FILTER (WHERE status = 'in_work')                AS in_work,
                      count(*) FILTER (WHERE status IN ('new', 'in_work'))      AS open,
                      count(*) FILTER (WHERE status = 'done')                   AS done,
                      count(*) FILTER (WHERE status = 'rejected')               AS rejected,
                      count(*) FILTER (WHERE status IN ('done', 'rejected'))    AS closed,
                      count(*)                                                   AS total,
                      count(*) FILTER (WHERE status IN ('new', 'in_work') AND due_at < now()) AS overdue,
                      count(*) FILTER (WHERE status = 'in_work' AND taken_by = %s) AS mine
               FROM requests""", (user["staff_id"],)).fetchone()


@router.post("/api/admin/requests/{request_id}/take")
def admin_take(request_id: int, force: bool = False, user: dict = Depends(require_perm("requests.handle"))):
    """«Взять в работу»: заявка закрепляется за сотрудником, остальные видят его имя. Чужую заявку без force=true не отнять."""
    with pool.connection() as conn:
        cur = conn.execute("SELECT status, taken_by, contract_id FROM requests WHERE id = %s FOR UPDATE", (request_id,)).fetchone()
        if cur is None:
            raise HTTPException(404, "Заявка не найдена")
        if cur["status"] in ("done", "rejected"):
            raise HTTPException(409, "Заявка уже закрыта")
        if cur["status"] == "in_work" and cur["taken_by"] not in (None, user["staff_id"]) and not force:
            who = conn.execute("SELECT full_name FROM staff WHERE id = %s", (cur["taken_by"],)).fetchone()
            raise HTTPException(409, f"Уже в работе у сотрудника: {who['full_name']}")
        conn.execute("UPDATE requests SET status = 'in_work', taken_by = %s, taken_at = now() WHERE id = %s", (user["staff_id"], request_id))
        audit(conn, user, cur["contract_id"], "request_take", f"заявка {request_id}")
        me = conn.execute("SELECT full_name FROM staff WHERE id = %s", (user["staff_id"],)).fetchone()
    cache.forget("admin:stats")
    return {"ok": True, "taken_by": user["staff_id"], "taken_name": me["full_name"]}


class AnswerIn(BaseModel):
    status: Literal["in_work", "done", "rejected"]
    answer: str = Field(default="", max_length=2000)


@router.post("/api/admin/requests/{request_id}")
def admin_answer(request_id: int, body: AnswerIn, user: dict = Depends(require_perm("requests.handle"))):
    """Закрыть заявку (done / rejected) можно только с ответом: либо текстом здесь, либо сообщением сотрудника в чате.
    «В работу» ответа не требует: оно просто закрепляет заявку за сотрудником."""
    text = body.answer.strip()
    with pool.connection() as conn:
        if body.status in ("done", "rejected"):
            if len(text) < 2:      # ответа в поле нет — берём последнее сообщение сотрудника из чата
                last = conn.execute("SELECT body FROM request_messages WHERE request_id = %s AND author = 'staff' AND body <> '' ORDER BY id DESC LIMIT 1",
                                    (request_id,)).fetchone()
                text = last["body"] if last else ""
            if len(text) < 2:
                raise HTTPException(422, "Напишите ответ абоненту: заявку нельзя закрыть без ответа")
        row = conn.execute(
            """UPDATE requests SET status = %s, answer = COALESCE(NULLIF(%s, ''), answer), staff_id = %s,
                      taken_by = COALESCE(taken_by, %s), taken_at = COALESCE(taken_at, now()),
                      answered_at = CASE WHEN %s IN ('done', 'rejected') THEN now() END
               WHERE id = %s RETURNING contract_id""",
            (body.status, text, user["staff_id"], user["staff_id"], body.status, request_id)).fetchone()
        if row is None:
            raise HTTPException(404, "Заявка не найдена")
        audit(conn, user, row["contract_id"], "request_answer", f"заявка {request_id} → {body.status}")
    if text:
        emit("request_answered", row["contract_id"], request_id=request_id, answer=text)
    cache.forget("admin:stats")
    return {"ok": True}


@router.get("/api/admin/audit")
def admin_audit(action: str = "", staff_id: int | None = None, offset: int = 0,
                user: dict = Depends(require_perm("audit.view"))):
    """Журнал с фильтрами (по действию и сотруднику) и подгрузкой по 100 записей."""
    with pool.connection() as conn:
        return conn.execute(
            """SELECT a.at, st.login, st.full_name, c.number, a.action, a.details
               FROM audit_log a
               LEFT JOIN staff st    ON st.id = a.staff_id
               LEFT JOIN contracts c ON c.id = a.contract_id
               WHERE (%(action)s = '' OR a.action = %(action)s)
                 AND (%(staff)s::int IS NULL OR a.staff_id = %(staff)s::int)
               ORDER BY a.at DESC, a.id DESC LIMIT 100 OFFSET %(offset)s""",
            {"action": action[:40], "staff": staff_id, "offset": max(0, offset)}).fetchall()
