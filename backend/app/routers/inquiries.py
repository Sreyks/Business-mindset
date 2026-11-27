# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: обращения гостей]
"""Обращения людей без договора: заявка на подключение, проверка адреса, вопрос, «перезвоните».
Гость отправляет форму с сайта (вход не нужен), оператор разбирает их в админке."""
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from .. import cache, security, triage
from ..db import pool
from ..security import require_perm

router = APIRouter()


class InquiryIn(BaseModel):
    kind: Literal["connect", "address", "contact", "callback"]
    name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=254)
    body: str = Field(min_length=2, max_length=2000)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        if v is None or not v.strip():
            return None
        digits = re.sub(r"\D", "", v)
        if not 10 <= len(digits) <= 15:
            raise ValueError("Телефон: от 10 цифр")
        return ("+" if v.strip().startswith("+") else "") + digits

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        if v is None or not v.strip():
            return None
        v = v.strip()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
            raise ValueError("Проверьте почту")
        return v


@router.post("/api/inquiries")
def create_inquiry(request: Request, body: InquiryIn):
    """Публичный адрес: вход не нужен, но стоит лимит (5 обращений в час с одного адреса) и защита X-ASVT."""
    ip = security.client_ip(request)   # адрес посетителя; заголовку X-Real-IP верим только от своего nginx
    if not cache.allow(f"inquiry:{ip}", 5, 3600):
        raise HTTPException(429, "Слишком много обращений с вашего адреса. Попробуйте позже или позвоните нам.")
    if body.phone is None and body.email is None:
        raise HTTPException(422, "Оставьте телефон или почту — иначе нам некуда ответить")
    level, why = triage.classify(body.kind, body.body)        # «светофор»: зелёный / оранжевый / красный и срок ответа
    with pool.connection() as conn:
        row = conn.execute(
            """INSERT INTO inquiries (kind, name, phone, email, body, priority, priority_reason, due_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, now() + make_interval(mins => %s)) RETURNING id""",
            (body.kind, body.name.strip(), body.phone, body.email, body.body.strip(), level, why, triage.SLA_MINUTES[level])).fetchone()
    cache.forget("admin:stats")
    return {"id": row["id"]}


@router.get("/api/inquiries/{inquiry_id}/status")
def inquiry_status(request: Request, inquiry_id: int, contact: str = ""):
    """Проверка на странице поддержки: номер + контакт (почта или последние 4 цифры телефона), чтобы нельзя было
    перебрать подряд идущие номера. Отдаём только статус и дату: ни текст, ни ответ оператора не раскрываем."""
    ip = security.client_ip(request)   # адрес посетителя; заголовку X-Real-IP верим только от своего nginx
    if not cache.allow(f"inqstatus:{ip}", 30, 60):
        raise HTTPException(429, "Слишком часто. Подождите минуту.")
    with pool.connection() as conn:
        row = conn.execute("SELECT id, status, created_at, phone, email FROM inquiries WHERE id = %s", (inquiry_id,)).fetchone()
    contact = contact.strip()
    ok = False
    if row is not None and contact:
        if "@" in contact:
            ok = bool(row["email"]) and row["email"].lower() == contact.lower()
        else:
            tail = re.sub(r"\D", "", contact)[-4:]
            ok = len(tail) == 4 and bool(row["phone"]) and row["phone"].endswith(tail)
    if not ok:      # одинаковый ответ и «нет номера», и «контакт не тот»: не подсказываем, какие номера существуют
        raise HTTPException(404, "Заявка не найдена: проверьте номер и контакт")
    return {"id": row["id"], "status": row["status"], "created_at": row["created_at"]}


# ── оператору ─────────────────────────────────────────────────────────────
@router.get("/api/admin/inquiries")
def admin_inquiries(status: str = "open", user: dict = Depends(require_perm("inquiries.handle"))):
    statuses = {"open": ("new", "in_work"), "closed": ("done", "rejected")}.get(status, ("new", "in_work"))
    with pool.connection() as conn:
        return conn.execute(
            """SELECT id, kind, name, phone, email, body, status, answer, created_at, answered_at,
                      priority, priority_reason, due_at, (due_at < now() AND status IN ('new', 'in_work')) AS overdue,
                      attempts, last_attempt_at,
                      (extract(hour FROM created_at AT TIME ZONE 'Europe/Moscow') >= 22 OR extract(hour FROM created_at AT TIME ZONE 'Europe/Moscow') < 8) AS at_night
               FROM inquiries WHERE status = ANY(%s)
               ORDER BY CASE WHEN status IN ('new', 'in_work') THEN CASE priority WHEN 'red' THEN 0 WHEN 'orange' THEN 1 ELSE 2 END END,
                        created_at DESC LIMIT 200""", (list(statuses),)).fetchall()


class InquiryAnswerIn(BaseModel):
    status: Literal["in_work", "done", "rejected"]
    answer: str = Field(min_length=2, max_length=2000)


@router.post("/api/admin/inquiries/{inquiry_id}")
def admin_inquiry_answer(inquiry_id: int, body: InquiryAnswerIn, user: dict = Depends(require_perm("inquiries.handle"))):
    with pool.connection() as conn:
        row = conn.execute(
            """UPDATE inquiries SET status = %s, answer = %s, staff_id = %s,
                      answered_at = CASE WHEN %s IN ('done', 'rejected') THEN now() END
               WHERE id = %s RETURNING id""",
            (body.status, body.answer.strip(), user["staff_id"], body.status, inquiry_id)).fetchone()
        if row is None:
            raise HTTPException(404, "Обращение не найдено")
        conn.execute("INSERT INTO audit_log (staff_id, contract_id, action, details) VALUES (%s, NULL, 'inquiry_answer', %s)",
                     (user["staff_id"], f"обращение {inquiry_id} → {body.status}"))
    cache.forget("admin:stats")
    return {"ok": True}


class CallIn(BaseModel):
    result: Literal["reached", "no_answer"]
    note: str = Field(default="", max_length=500)


@router.get("/api/admin/callbacks")
def admin_callbacks(user: dict = Depends(require_perm("inquiries.handle"))):
    """Список «кому надо перезвонить»: открытые обращения с просьбой перезвонить и без дозвона, самые давние сверху.
    Ночью (22:00–08:00 по Москве) звонков никто не принимает, поэтому такие обращения помечены — с них начинается утро."""
    with pool.connection() as conn:
        return conn.execute(
            """SELECT id, name, phone, body, status, created_at, attempts, last_attempt_at, priority,
                      (extract(hour FROM created_at AT TIME ZONE 'Europe/Moscow') >= 22 OR extract(hour FROM created_at AT TIME ZONE 'Europe/Moscow') < 8) AS at_night
               FROM inquiries WHERE kind = 'callback' AND status IN ('new', 'in_work') AND phone IS NOT NULL
               ORDER BY created_at LIMIT 200""").fetchall()


@router.post("/api/admin/inquiries/{inquiry_id}/call")
def admin_inquiry_call(inquiry_id: int, body: CallIn, user: dict = Depends(require_perm("inquiries.handle"))):
    """Итог звонка. «Дозвонился» закрывает обращение, «не дозвонился» считает попытку и оставляет в списке."""
    with pool.connection() as conn:
        if body.result == "reached":
            row = conn.execute(
                """UPDATE inquiries SET status = 'done', staff_id = %s, answered_at = now(), attempts = attempts + 1, last_attempt_at = now(),
                          answer = COALESCE(NULLIF(%s, ''), 'Перезвонили, вопрос решён') WHERE id = %s AND status IN ('new', 'in_work') RETURNING id""",
                (user["staff_id"], body.note.strip(), inquiry_id)).fetchone()
        else:
            row = conn.execute(
                """UPDATE inquiries SET status = 'in_work', staff_id = %s, attempts = attempts + 1, last_attempt_at = now()
                   WHERE id = %s AND status IN ('new', 'in_work') RETURNING id""", (user["staff_id"], inquiry_id)).fetchone()
        if row is None:
            raise HTTPException(404, "Обращение не найдено или уже закрыто")
        conn.execute("INSERT INTO audit_log (staff_id, contract_id, action, details) VALUES (%s, NULL, 'inquiry_call', %s)",
                     (user["staff_id"], f"обращение {inquiry_id}: {'дозвонился' if body.result == 'reached' else 'не дозвонился'}"))
    cache.forget("admin:stats")
    return {"ok": True}


class PriorityIn(BaseModel):
    priority: Literal["green", "orange", "red"]


@router.post("/api/admin/inquiries/{inquiry_id}/priority")
def admin_inquiry_priority(inquiry_id: int, body: PriorityIn, user: dict = Depends(require_perm("inquiries.handle", "requests.priority"))):
    """Сотрудник меняет уровень срочности вручную. Срок ответа пересчитывается от времени создания по новому уровню."""
    with pool.connection() as conn:
        row = conn.execute(
            """UPDATE inquiries SET priority = %s, priority_reason = 'изменил сотрудник', priority_by = %s,
                      due_at = created_at + make_interval(mins => %s) WHERE id = %s RETURNING id""",
            (body.priority, user["staff_id"], triage.SLA_MINUTES[body.priority], inquiry_id)).fetchone()
        if row is None:
            raise HTTPException(404, "Обращение не найдено")
        conn.execute("INSERT INTO audit_log (staff_id, contract_id, action, details) VALUES (%s, NULL, 'priority_change', %s)",
                     (user["staff_id"], f"обращение {inquiry_id} → {body.priority}"))
    cache.forget("admin:stats")
    return {"ok": True, "priority": body.priority}
