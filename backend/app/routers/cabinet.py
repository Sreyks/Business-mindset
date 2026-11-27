# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: кабинет абонента]
"""Кабинет абонента: карточка, операции, пополнение, заявки, трафик, уведомления, живой поток, тарифы, FAQ."""
import asyncio
import os
from typing import Literal

import redis
import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .. import cache, triage
from ..db import pool
from ..events import emit
from .. import security
from ..security import require_subscriber
from ..shared import contract_card, ledger, requests_of

PAYMENT_MODE = os.environ.get("PAYMENT_MODE", "sandbox")   # sandbox — учебная имитация шлюза; off — приём платежей закрыт

router = APIRouter()


# ── Кабинет абонента ──────────────────────────────────────────────────────
# ── ГЛАВНЫЙ ПРИМЕР ДЛЯ ПОКАЗА: «GET» — получить данные ──────────────────────────
# 1) Браузер шлёт GET /api/cabinet (из frontend/connect/endpoints.js: Connect.cabinet.card()).
# 2) Depends(require_subscriber) — FastAPI СНАЧАЛА запускает проверку входа. Не вошёл — ошибка 401, до базы дело не дойдёт.
#    Если вошёл — в переменной user лежит словарь вида {"contract_id": 5, "role": "subscriber", ...}.
# 3) pool.connection() — берём соединение из пула (см. db.py). `with` сам вернёт его обратно.
# 4) contract_card(...) — функция выше: несколько SQL-запросов, собирающих карточку договора в один словарь.
# 5) return card — словарь превращается в JSON и уходит браузеру; JavaScript рисует цифры на экране.
@router.get("/api/cabinet")
def cabinet(user: dict = Depends(require_subscriber)):
    with pool.connection() as conn:
        card = contract_card(conn, user["contract_id"])
    card.pop("subscriber_id")   # служебный номер человека браузеру не нужен — убираем из ответа
    return card


@router.get("/api/cabinet/operations")
def cabinet_operations(user: dict = Depends(require_subscriber)):
    with pool.connection() as conn:
        return ledger(conn, user["contract_id"])


# ── ГЛАВНЫЙ ПРИМЕР ДЛЯ ПОКАЗА: «POST» — записать данные в базу ───────────────────
# TopupIn — это «шаблон входящих данных» (Pydantic). Браузер должен прислать JSON {"amount_rub": 500}.
# Field(ge=10, le=10000): ge = «больше или равно 10», le = «меньше или равно 10 000».
# Прислали 5 или слово «abc» — FastAPI САМ вернёт ошибку 422, наша функция даже не запустится.
class TopupIn(BaseModel):
    amount_rub: int = Field(ge=10, le=10000)


@router.post("/api/cabinet/topup")
def cabinet_topup(request: Request, body: TopupIn, user: dict = Depends(require_subscriber)):
    """Пополнение: новая строка «+N» в истории операций.
    ВАЖНО: настоящего платёжного шлюза нет. Режим sandbox (по умолчанию) — учебная имитация «банк подтвердил»;
    в настоящем сервисе здесь был бы платёж со статусом «ожидает», а деньги зачислял бы callback шлюза.
    PAYMENT_MODE=off полностью закрывает этот адрес."""
    if PAYMENT_MODE != "sandbox":
        raise HTTPException(403, "Приём платежей отключён")
    # Не больше 10 пополнений в минуту на договор: защита от скрипта, который засыпал бы историю тысячами строк
    if not cache.allow(f"topup:{user['contract_id']}:{security.client_ip(request)}", 10, 60):
        raise HTTPException(429, "Слишком много платежей подряд. Подождите минуту.")
    # body — уже проверенные данные (body.amount_rub). user — кто вошёл (из Depends).
    # Баланс НЕ меняем отдельной цифрой — мы ДОБАВЛЯЕМ строку в таблицу operations (история денег).
    # Баланс потом посчитается сам как сумма строк (VIEW v_balance в db/migrations/001_init.sql).
    with pool.connection() as conn:
        # %s — «место для значения». Значения передаём отдельным списком ниже — так SQL защищён от взлома
        # (это называется «параметризованный запрос»; никогда не склеивай SQL из строк руками!).
        conn.execute(
            """INSERT INTO operations (contract_id, kind, amount_kop, title)
               VALUES (%s, 'payment', %s, 'Пополнение счёта')""",
            (user["contract_id"], body.amount_rub * 100))
        bal = conn.execute("SELECT balance_kop FROM v_balance WHERE contract_id = %s",
                           (user["contract_id"],)).fetchone()
    emit("payment", user["contract_id"], amount_kop=body.amount_rub * 100)   # worker создаст уведомление
    cache.forget("admin:stats")
    return {"balance_kop": bal["balance_kop"], "sandbox": True}


@router.get("/api/cabinet/requests")
def cabinet_requests(limit: int = Query(50, ge=1, le=1000), user: dict = Depends(require_subscriber)):
    """Заявки договора, новые сверху. ?limit=N — сколько вернуть (страница «Заявки»: 3, потом 10, потом все — до 1000)."""
    with pool.connection() as conn:
        return requests_of(conn, user["contract_id"], limit)


class RequestIn(BaseModel):
    kind: Literal["question", "tariff_change", "pause", "master"]
    body: str = Field(min_length=3, max_length=2000)


@router.post("/api/cabinet/requests")
def cabinet_new_request(request: Request, body: RequestIn, user: dict = Depends(require_subscriber)):
    # Не больше 20 заявок в час на договор: оператор не должен утонуть в мусоре от одного абонента
    if not cache.allow(f"request:{user['contract_id']}:{security.client_ip(request)}", 20, 3600):
        raise HTTPException(429, "Слишком много заявок за час. Позвоните в поддержку, если дело срочное.")
    level, why = triage.classify(body.kind, body.body)        # «светофор»: зелёный / оранжевый / красный и срок ответа
    with pool.connection() as conn:
        row = conn.execute(
            """INSERT INTO requests (contract_id, kind, body, priority, priority_reason, due_at)
               VALUES (%s, %s, %s, %s, %s, now() + make_interval(mins => %s)) RETURNING id""",
            (user["contract_id"], body.kind, body.body.strip(), level, why, triage.SLA_MINUTES[level])).fetchone()
    emit("request_new", user["contract_id"], request_id=row["id"])
    cache.forget("admin:stats")
    return {"id": row["id"]}


# Самый простой пример: адрес БЕЗ входа (нет Depends) — тарифы видны всем, даже незарегистрированным.
# SQL: SELECT колонки FROM таблица WHERE условие ORDER BY сортировка. Здесь: «активные тарифы от дешёвых к дорогим».
@router.get("/api/tariffs")
def tariffs():
    """Публичный список тарифов. Меняется редко, поэтому 5 минут лежит в Redis."""
    def load():
        with pool.connection() as conn:
            return conn.execute(
                """SELECT code, name, speed_mbps, price_kop, description
                   FROM tariffs WHERE active ORDER BY price_kop""").fetchall()
    return cache.cached("tariffs", 300, load)


@router.get("/api/cabinet/usage")
def cabinet_usage(days: int = 30, user: dict = Depends(require_subscriber)):
    days = min(max(days, 7), 90)
    with pool.connection() as conn:
        rows = conn.execute(
            """SELECT day, down_gb, up_gb FROM usage_daily
               WHERE contract_id = %s AND day > current_date - %s ORDER BY day""",
            (user["contract_id"], days)).fetchall()
    down = sum(float(x["down_gb"]) for x in rows)
    up = sum(float(x["up_gb"]) for x in rows)
    return {"days": rows, "down_gb": round(down, 1), "up_gb": round(up, 1),
            "avg_gb": round((down + up) / len(rows), 1) if rows else 0}


# ── Уведомления ───────────────────────────────────────────────────────────
@router.get("/api/cabinet/notifications")
def cabinet_notifications(user: dict = Depends(require_subscriber)):
    with pool.connection() as conn:
        items = conn.execute(
            """SELECT id, kind, title, body, created_at, read_at FROM notifications
               WHERE contract_id = %s ORDER BY created_at DESC, id DESC LIMIT 50""",
            (user["contract_id"],)).fetchall()
        unread = conn.execute(
            "SELECT count(*) AS n FROM notifications WHERE contract_id = %s AND read_at IS NULL",
            (user["contract_id"],)).fetchone()["n"]
    return {"unread": unread, "items": items}


@router.post("/api/cabinet/notifications/read")
def cabinet_notifications_read(user: dict = Depends(require_subscriber)):
    with pool.connection() as conn:
        conn.execute("UPDATE notifications SET read_at = now() WHERE contract_id = %s AND read_at IS NULL",
                     (user["contract_id"],))
    return {"ok": True}


@router.get("/api/cabinet/stream")
async def cabinet_stream(request: Request, user: dict = Depends(require_subscriber)):
    """SSE — «живая труба»: страница открывает её один раз, а сервер присылает уведомления сам,
    как только worker опубликовал их в Redis (канал asvt:notify:<договор>)."""
    channel = f"asvt:notify:{user['contract_id']}"

    async def events():
        if not os.environ.get("REDIS_URL"):   # без Redis живых уведомлений нет — просто держим соединение
            yield "retry: 30000\n\n"
            while not await request.is_disconnected():
                yield ": ping\n\n"
                await asyncio.sleep(15)
            return
        client = aioredis.from_url(os.environ["REDIS_URL"], decode_responses=True)
        pubsub = client.pubsub()
        await pubsub.subscribe(channel)
        try:
            yield "retry: 5000\n\n"
            while not await request.is_disconnected():
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=15)
                yield f"event: notify\ndata: {msg['data']}\n\n" if msg else ": ping\n\n"
        except (redis.RedisError, asyncio.CancelledError):
            pass
        finally:
            await pubsub.aclose()
            await client.aclose()

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/api/faq")
def faq(q: str = ""):
    """Поиск ответа по-русски. Сначала ищем все слова сразу, не нашли — хотя бы одно."""
    q = q.strip()[:200]
    if not q:
        return cache.cached("faq:all", 300, lambda: _faq_search(q))
    return _faq_search(q)


def _faq_search(q: str):
    with pool.connection() as conn:
        if not q:
            return conn.execute(
                "SELECT id, category, question, answer FROM faq WHERE active ORDER BY sort, id").fetchall()
        rows = conn.execute(
            """SELECT id, category, question, answer, ts_rank(search, query) AS rank
               FROM faq, websearch_to_tsquery('russian', %s) AS query
               WHERE active AND search @@ query ORDER BY rank DESC LIMIT 5""", (q,)).fetchall()
        if not rows:
            rows = conn.execute(
                """SELECT id, category, question, answer, ts_rank(search, query) AS rank
                   FROM faq, to_tsquery('simple', NULLIF(replace(plainto_tsquery('russian', %s)::text, ' & ', ' | '), '')) AS query
                   WHERE active AND search @@ query ORDER BY rank DESC LIMIT 5""", (q,)).fetchall()
        return rows


# Список дополнительных услуг — тоже открыт без входа (нужен главной странице и разделу «Услуги»).
@router.get("/api/services")
def services():
    def load():
        with pool.connection() as conn:
            return conn.execute(
                "SELECT code, name, description, price_kop FROM services ORDER BY price_kop, code").fetchall()
    return cache.cached("services", 300, load)


class PasswordIn(BaseModel):
    old_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=8, max_length=200)


@router.post("/api/cabinet/password")
def cabinet_password(request: Request, body: PasswordIn, user: dict = Depends(require_subscriber)):
    """Смена пароля: сначала проверяем старый, потом сохраняем argon2-хэш нового.
    Все остальные сессии этого договора закрываются, чтобы чужой вход не пережил смену пароля."""
    # Тот, кто сел за чужой открытый кабинет, не должен подбирать старый пароль перебором: 5 попыток за 10 минут
    if not cache.allow(f"pwchange:{user['contract_id']}:{security.client_ip(request)}", 5, 600):
        raise HTTPException(429, "Слишком много попыток сменить пароль. Подождите 10 минут.")
    if body.new_password == body.old_password:
        raise HTTPException(422, "Новый пароль должен отличаться от текущего")
    with pool.connection() as conn:
        row = conn.execute("SELECT pass_hash FROM subscriber_accounts WHERE contract_id = %s",
                           (user["contract_id"],)).fetchone()
        if row is None or not security._password_ok(row["pass_hash"], body.old_password):
            raise HTTPException(403, "Текущий пароль указан неверно")
        conn.execute("UPDATE subscriber_accounts SET pass_hash = %s WHERE contract_id = %s",
                     (security.hasher.hash(body.new_password), user["contract_id"]))
    closed = security.drop_other_sessions(user["contract_id"], security.token_of(request))
    return {"ok": True, "closed_sessions": closed}
