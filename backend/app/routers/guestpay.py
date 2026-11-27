# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: оплата гостем по номеру договора]
"""Оплата без входа: человек вводит номер договора и сумму, выбирает способ.
Так работают настоящие операторы: платить можно и за другого (родителям, соседу), деньги только ПОСТУПАЮТ на счёт.
ЧЕСТНО: платёжного шлюза нет, режим sandbox — учебная имитация (как PAYMENT_MODE в cabinet.py)."""
import re
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .. import cache, security
from ..db import pool
from ..events import emit
from .cabinet import PAYMENT_MODE

router = APIRouter()


class LookupIn(BaseModel):
    number: str = Field(min_length=3, max_length=20)


class GuestPayIn(LookupIn):
    amount_rub: int = Field(ge=10, le=10000)
    method: Literal["sbp", "card"]


def _mask(surname: str, first: str) -> str:
    """«Морозов Степан» → «М******в С.» — чужому человеку показываем ровно столько, чтобы он сверил, тот ли договор."""
    s = surname or ""
    shown = (s[:1] + "*" * max(len(s) - 2, 1) + s[-1:]) if len(s) > 2 else s[:1] + "*"
    return f"{shown} {(first or '')[:1]}."


def _find(conn, number: str):
    num = re.sub(r"\s", "", number)
    return conn.execute(
        """SELECT c.id, c.number, c.status, s.surname, s.first_name
           FROM contracts c JOIN subscribers s ON s.id = c.subscriber_id WHERE c.number = %s""", (num,)).fetchone()


def _guard(request: Request, what: str):
    if PAYMENT_MODE != "sandbox":
        raise HTTPException(403, "Приём платежей сейчас отключён")
    # Перебор номеров договоров — главный риск гостевой формы: 15 проверок в минуту с одного адреса
    if not cache.allow(f"guestpay-{what}:{security.client_ip(request)}", 15, 60):
        raise HTTPException(429, "Слишком много попыток. Подождите минуту.")


@router.post("/api/pay/lookup")
def pay_lookup(request: Request, body: LookupIn):
    _guard(request, "lookup")
    with pool.connection() as conn:
        c = _find(conn, body.number)
    if not c:
        raise HTTPException(404, "Договор с таким номером не найден. Проверьте номер в договоре.")
    return {"number": c["number"], "holder": _mask(c["surname"], c["first_name"])}


@router.post("/api/pay")
def pay_guest(request: Request, body: GuestPayIn):
    _guard(request, "pay")
    with pool.connection() as conn:
        c = _find(conn, body.number)
        if not c:
            raise HTTPException(404, "Договор с таким номером не найден.")
        row = conn.execute(
            """INSERT INTO operations (contract_id, kind, amount_kop, title)
               VALUES (%s, 'payment', %s, %s) RETURNING id""",
            (c["id"], body.amount_rub * 100,
             "Пополнение счёта (без входа, QR)" if body.method == "sbp" else "Пополнение счёта (без входа, карта)")).fetchone()
        bal = conn.execute("SELECT balance_kop FROM v_balance WHERE contract_id = %s", (c["id"],)).fetchone()
    emit("payment", c["id"], amount_kop=body.amount_rub * 100)
    cache.forget("admin:stats")
    return {"operation_id": row["id"], "number": c["number"], "holder": _mask(c["surname"], c["first_name"]),
            "amount_kop": body.amount_rub * 100, "balance_kop": bal["balance_kop"], "sandbox": True}
