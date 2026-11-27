# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: вход и регистрация]
"""Вход, выход, регистрация, «кто я»."""
import os
import secrets

import psycopg
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .. import cache, security
from ..db import pool
from ..security import COOKIE

COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "0") == "1"   # 1 — когда сайт открыт по HTTPS

router = APIRouter()


# ── Вход и выход ──────────────────────────────────────────────────────────
class LoginIn(BaseModel):
    login: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=200)


def _authenticate(request: Request, body: LoginIn) -> tuple[dict, str]:
    # Первая линия: не больше 10 попыток в минуту с одного адреса (счётчик в Redis; адрес ставит nginx).
    ip = security.client_ip(request)   # адрес посетителя; заголовку X-Real-IP верим только от своего nginx
    if not cache.allow(f"login:{ip}", 10, 60):
        raise HTTPException(429, "Слишком много попыток входа. Подождите минуту.")
    try:
        user = security.check_login(body.login.strip(), body.password)
    except security.Locked:
        raise HTTPException(429, "Слишком много неверных попыток. Подождите 5 минут.")
    if user is None:
        raise HTTPException(401, "Неверный логин или пароль")
    return user, security.create_session(user)


@router.post("/api/login")
def login(request: Request, body: LoginIn, response: Response):
    user, token = _authenticate(request, body)
    # httponly — JavaScript не может прочитать cookie (защита от кражи через XSS)
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", secure=COOKIE_SECURE,
                        max_age=security.SESSION_HOURS * 3600, path="/")
    return {"role": user["role"], "name": user["name"]}


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=120)
    password: str = Field(min_length=8, max_length=200)
    phone: str | None = Field(default=None, pattern=r"^\+7\d{10}$")


@router.post("/api/register")
def register(request: Request, body: RegisterIn, response: Response):
    """Самостоятельная регистрация: человек + договор БЕЗ тарифа (статус «новый») + пароль, сразу вход.
    Номер договора (6 цифр) — логин, как у остальных; входить можно и по почте."""
    ip = security.client_ip(request)   # адрес посетителя; заголовку X-Real-IP верим только от своего nginx
    if not cache.allow(f"register:{ip}", 5, 3600):
        raise HTTPException(429, "Слишком много регистраций с вашего адреса. Попробуйте позже.")
    parts = body.name.strip().split()
    first, surname = (parts[0], " ".join(parts[1:])) if len(parts) > 1 else (parts[0], "—")
    with pool.connection() as conn:
        if conn.execute("SELECT 1 FROM subscribers WHERE lower(email) = lower(%s)", (body.email,)).fetchone():
            raise HTTPException(409, "Эта почта уже зарегистрирована. Войдите или восстановите пароль.")
        sub = conn.execute(
            """INSERT INTO subscribers (surname, first_name, phone, email)
               VALUES (%s, %s, %s, %s) RETURNING id""", (surname, first, body.phone, body.email.strip())).fetchone()
        for _ in range(20):   # 6 цифр — миллион вариантов; при совпадении берём другой
            number = f"{secrets.randbelow(900000) + 100000}"
            try:
                with conn.transaction():
                    contract = conn.execute(
                        """INSERT INTO contracts (number, subscriber_id, tariff_id, status, signed_at)
                           VALUES (%s, %s, NULL, 'new', current_date) RETURNING id""",
                        (number, sub["id"])).fetchone()
                break
            except psycopg.errors.UniqueViolation:
                continue
        else:
            raise HTTPException(503, "Не удалось выдать номер договора. Повторите попытку.")
        conn.execute("INSERT INTO subscriber_accounts (contract_id, pass_hash) VALUES (%s, %s)",
                     (contract["id"], security.hasher.hash(body.password)))
        conn.execute(
            """INSERT INTO notifications (contract_id, kind, title, body) VALUES (%s, 'news', %s, %s)""",
            (contract["id"], "Добро пожаловать в АСВТ",
             f"Ваш номер договора — {number}. Входить можно по нему или по почте. Выберите тариф и нажмите «Купить»: мы попросим подтвердить почту и личность."))
    user = {"contract_id": contract["id"], "staff_id": None, "role": "subscriber", "name": body.name.strip()}
    response.set_cookie(COOKIE, security.create_session(user), httponly=True, samesite="strict", secure=COOKIE_SECURE,
                        max_age=security.SESSION_HOURS * 3600, path="/")
    return {"role": "subscriber", "name": user["name"], "contract": number}


@router.post("/api/mobile/login")
def mobile_login(request: Request, body: LoginIn):
    """Для Android-приложения: у него нет cookie браузера, поэтому токен отдаётся в ответе
    и дальше едет в заголовке Authorization: Bearer <токен>."""
    user, token = _authenticate(request, body)
    return {"token": token, "role": user["role"], "name": user["name"]}


@router.post("/api/logout")
def logout(request: Request, response: Response):
    security.drop_session(security.token_of(request))
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/api/session")
def session_state(request: Request):
    """Вошёл ли посетитель — всегда 200 (у гостя role = null). Нужен главной странице: так в консоли браузера нет красных 401."""
    try:
        return {"role": security.current_user(request)["role"]}
    except HTTPException:
        return {"role": None}


@router.get("/api/me")
def me(request: Request):
    user = security.current_user(request)
    if user["role"] == "subscriber":
        with pool.connection() as conn:
            row = conn.execute(
                """SELECT s.first_name || ' ' || s.surname AS name, c.number
                   FROM contracts c JOIN subscribers s ON s.id = c.subscriber_id
                   WHERE c.id = %s""", (user["contract_id"],)).fetchone()
        return {"role": "subscriber", "name": row["name"], "contract": row["number"]}
    return {"role": user["role"], "name": user["name"]}
