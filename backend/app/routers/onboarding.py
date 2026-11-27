# [(2) ЭТАП 2 Advanced — первый тариф нового абонента: почта, личность, покупка]
"""Путь нового человека: зарегистрировался → видит тарифы → «Купить» → подтверждает почту → проходит проверку личности → тариф подключён.

ЧЕСТНО про учебные части (как PAYMENT_MODE=sandbox в cabinet.py):
  • Письма с кодом на почту проект не отправляет (почтового сервера нет). Код показывается человеку в уведомлении кабинета
    и в ответе — в настоящем сервисе его получал бы только владелец почты.
  • Проверка личности через «Сбер ID» и «Госуслуги» — ИМИТАЦИЯ (IDENTITY_MODE=sandbox): договорённости с ними нет, наружу ничего
    не отправляется и данных не берётся. IDENTITY_MODE=off полностью закрывает проверку.
Правило «покупка только после почты и личности» проверяет СЕРВЕР, а не кнопка на экране: кнопку можно обойти, сервер — нет."""
import os
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .. import cache, security
from ..db import pool
from ..security import require_subscriber

router = APIRouter()
IDENTITY_MODE = os.environ.get("IDENTITY_MODE", "sandbox")   # sandbox — учебная имитация; off — проверка личности закрыта


def _state(conn, contract_id: int) -> dict:
    row = conn.execute(
        """SELECT c.status, c.tariff_id, s.email_verified_at, s.identity_verified_at, s.identity_method
           FROM contracts c JOIN subscribers s ON s.id = c.subscriber_id WHERE c.id = %s""", (contract_id,)).fetchone()
    return {"status": row["status"], "email_verified": row["email_verified_at"] is not None,
            "identity_verified": row["identity_verified_at"] is not None, "identity_method": row["identity_method"],
            "identity_mode": IDENTITY_MODE}


@router.get("/api/cabinet/onboarding")
def onboarding_state(user: dict = Depends(require_subscriber)):
    with pool.connection() as conn:
        return _state(conn, user["contract_id"])


@router.post("/api/cabinet/email/send")
def email_send(request: Request, user: dict = Depends(require_subscriber)):
    """Выдать код подтверждения почты. Не чаще 3 раз в 10 минут."""
    if not cache.allow(f"emailcode:{user['contract_id']}", 3, 600):
        raise HTTPException(429, "Код уже отправляли. Подождите несколько минут.")
    code = f"{secrets.randbelow(900000) + 100000}"
    with pool.connection() as conn:
        if _state(conn, user["contract_id"])["email_verified"]:
            raise HTTPException(409, "Почта уже подтверждена")
        conn.execute(
            """INSERT INTO email_codes (contract_id, code_hash, expires_at) VALUES (%s, %s, now() + interval '15 minutes')
               ON CONFLICT (contract_id) DO UPDATE SET code_hash = EXCLUDED.code_hash, expires_at = EXCLUDED.expires_at,
                                                       attempts = 0, sent_at = now()""",
            (user["contract_id"], security.hasher.hash(code)))
        conn.execute(
            "INSERT INTO notifications (contract_id, kind, title, body) VALUES (%s, 'news', %s, %s)",
            (user["contract_id"], "Код подтверждения почты",
             f"Ваш код: {code}. Действует 15 минут. (В этой версии письма не отправляются — код показан здесь.)"))
    return {"sent": True, "sandbox": True, "code": code}


class CodeIn(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


@router.post("/api/cabinet/email/confirm")
def email_confirm(body: CodeIn, user: dict = Depends(require_subscriber)):
    with pool.connection() as conn:
        row = conn.execute("SELECT code_hash, attempts, expires_at > now() AS alive FROM email_codes WHERE contract_id = %s",
                           (user["contract_id"],)).fetchone()
        if not row or not row["alive"]:
            raise HTTPException(400, "Код не найден или устарел. Запросите новый.")
        if row["attempts"] >= 5:
            raise HTTPException(429, "Слишком много неверных попыток. Запросите новый код.")
        if not security._password_ok(row["code_hash"], body.code):
            conn.execute("UPDATE email_codes SET attempts = attempts + 1 WHERE contract_id = %s", (user["contract_id"],))
            raise HTTPException(400, "Неверный код")
        conn.execute("UPDATE subscribers SET email_verified_at = now() WHERE id = (SELECT subscriber_id FROM contracts WHERE id = %s)",
                     (user["contract_id"],))
        conn.execute("DELETE FROM email_codes WHERE contract_id = %s", (user["contract_id"],))
        return _state(conn, user["contract_id"])


class IdentityIn(BaseModel):
    method: str = Field(pattern=r"^(sber|gosuslugi)$")


@router.post("/api/cabinet/identity")
def identity_verify(body: IdentityIn, user: dict = Depends(require_subscriber)):
    if IDENTITY_MODE != "sandbox":
        raise HTTPException(403, "Проверка личности отключена")
    with pool.connection() as conn:
        conn.execute(
            "UPDATE subscribers SET identity_verified_at = now(), identity_method = %s WHERE id = (SELECT subscriber_id FROM contracts WHERE id = %s)",
            (body.method, user["contract_id"]))
        return {**_state(conn, user["contract_id"]), "sandbox": True}


class BuyIn(BaseModel):
    tariff_code: str = Field(min_length=1, max_length=40)


@router.post("/api/cabinet/purchase")
def purchase(body: BuyIn, user: dict = Depends(require_subscriber)):
    """Купить первый тариф. Нужны подтверждённая почта и проверка личности; иначе 409 с кодом, чего не хватает."""
    with pool.connection() as conn:
        st = _state(conn, user["contract_id"])
        if st["status"] != "new":
            raise HTTPException(409, "Тариф уже подключён. Сменить его можно на странице «Услуги».")
        if not st["email_verified"]:
            raise HTTPException(409, "need_email")
        if not st["identity_verified"]:
            raise HTTPException(409, "need_identity")
        tariff = conn.execute("SELECT id, name FROM tariffs WHERE code = %s AND active", (body.tariff_code,)).fetchone()
        if not tariff:
            raise HTTPException(404, "Такого тарифа нет")
        conn.execute("UPDATE contracts SET tariff_id = %s, status = 'active' WHERE id = %s AND status = 'new'",
                     (tariff["id"], user["contract_id"]))
        conn.execute("INSERT INTO notifications (contract_id, kind, title, body) VALUES (%s, 'news', %s, %s)",
                     (user["contract_id"], "Тариф подключён",
                      f"Вы выбрали тариф «{tariff['name']}». Пополните счёт, чтобы пользоваться услугами."))
    cache.forget("admin:stats")
    return {"ok": True, "tariff": tariff["name"]}
