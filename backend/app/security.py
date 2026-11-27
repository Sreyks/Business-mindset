# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: вход, пароли, сессии]
"""Вход, пароли и сессии.

Пароль в базе не хранится — только его argon2-хэш. Проверка: хэшируем введённое и сравниваем.
md5/sha256 для паролей не годятся: они быстрые, видеокарта перебирает миллиарды в секунду.
argon2 специально медленный и жрёт память — перебор становится очень дорогим.
"""
import hashlib
import ipaddress
import json
import re
import secrets

import redis
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException, Request

from .cache import r
from .db import pool

COOKIE = "asvt_session"
SESSION_HOURS = 8
MAX_FAILS = 5            # после 5 неверных паролей подряд…
LOCK_MINUTES = 5         # …вход закрывается на 5 минут
CONTRACT_RE = re.compile(r"\d{6}")

hasher = PasswordHasher()
_DUMMY_HASH = hasher.hash("timing-equalizer")   # для ровного времени ответа, см. check_login


class Locked(Exception):
    pass


def _password_ok(pass_hash: str, password: str) -> bool:
    try:
        return hasher.verify(pass_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def check_login(login: str, password: str) -> dict | None:
    """Шесть цифр — это абонент (номер договора), иначе — сотрудник. Возвращает пользователя или None."""
    with pool.connection() as conn:
        if "@" in login:
            # Вход по почте: находим договор человека (если их несколько — самый ранний) и дальше как по номеру
            found = conn.execute(
                """SELECT c.number FROM contracts c JOIN subscribers s ON s.id = c.subscriber_id
                   WHERE lower(s.email) = lower(%s) ORDER BY c.id LIMIT 1""", (login,)).fetchone()
            login = found["number"] if found else "000000"   # нет такой почты — идём по ветке «договора нет»
        if CONTRACT_RE.fullmatch(login):
            row = conn.execute(
                """SELECT a.contract_id, a.pass_hash, a.locked_until > now() AS locked,
                          s.first_name || ' ' || s.surname AS name
                   FROM subscriber_accounts a
                   JOIN contracts c   ON c.id = a.contract_id
                   JOIN subscribers s ON s.id = c.subscriber_id
                   WHERE c.number = %s""", (login,)).fetchone()
            if row is None:
                _password_ok(_DUMMY_HASH, password)   # тратим столько же времени: нельзя угадать, есть ли логин
                return None
            if row["locked"]:
                raise Locked
            if not _password_ok(row["pass_hash"], password):
                conn.execute(
                    """UPDATE subscriber_accounts
                       SET failed_attempts = failed_attempts + 1,
                           locked_until = CASE WHEN failed_attempts + 1 >= %s
                                               THEN now() + make_interval(mins => %s) END
                       WHERE contract_id = %s""", (MAX_FAILS, LOCK_MINUTES, row["contract_id"]))
                return None
            conn.execute("""UPDATE subscriber_accounts
                            SET failed_attempts = 0, locked_until = NULL, last_login_at = now()
                            WHERE contract_id = %s""", (row["contract_id"],))
            return {"contract_id": row["contract_id"], "staff_id": None, "role": "subscriber", "name": row["name"]}

        row = conn.execute(
            """SELECT id, pass_hash, role, full_name, locked_until > now() AS locked
               FROM staff WHERE login = %s AND active""", (login.lower(),)).fetchone()
        if row is None:
            _password_ok(_DUMMY_HASH, password)
            return None
        if row["locked"]:
            raise Locked
        if not _password_ok(row["pass_hash"], password):
            conn.execute(
                """UPDATE staff
                   SET failed_attempts = failed_attempts + 1,
                       locked_until = CASE WHEN failed_attempts + 1 >= %s
                                           THEN now() + make_interval(mins => %s) END
                   WHERE id = %s""", (MAX_FAILS, LOCK_MINUTES, row["id"]))
            return None
        conn.execute("UPDATE staff SET failed_attempts = 0, locked_until = NULL WHERE id = %s", (row["id"],))
        return {"contract_id": None, "staff_id": row["id"], "role": row["role"], "name": row["full_name"]}


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(user: dict) -> str:
    """Случайный токен уходит в cookie браузера, а в базу — только его хэш."""
    token = secrets.token_urlsafe(32)
    with pool.connection() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at < now()")
        conn.execute(
            """INSERT INTO sessions (token_hash, contract_id, staff_id, expires_at)
               VALUES (%s, %s, %s, now() + make_interval(hours => %s))""",
            (_hash_token(token), user["contract_id"], user["staff_id"], SESSION_HOURS))
    return token


def drop_staff_sessions(staff_id: int) -> None:
    """Выкинуть все входы сотрудника: из базы и из кэша Redis (там роль помнится минуту — после смены роли
    или блокировки нельзя ждать, пока кэш устареет)."""
    with pool.connection() as conn:
        hashes = [r["token_hash"] for r in conn.execute("SELECT token_hash FROM sessions WHERE staff_id = %s", (staff_id,)).fetchall()]
        conn.execute("DELETE FROM sessions WHERE staff_id = %s", (staff_id,))
    try:
        for h in hashes:
            r().delete(f"sess:{h}")
    except redis.RedisError:
        pass


def drop_session(token: str | None) -> None:
    if token:
        try:
            r().delete(f"sess:{_hash_token(token)}")
        except redis.RedisError:
            pass
        with pool.connection() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = %s", (_hash_token(token),))


def drop_other_sessions(contract_id: int, keep_token: str | None) -> int:
    """Закрыть все входы абонента, кроме текущего. Вызывается после смены пароля: если пароль украли и кто-то
    уже сидит в кабинете с другого устройства, новая сессия ему не поможет — старая перестаёт действовать сразу.
    Возвращает, сколько сессий закрыто."""
    keep = _hash_token(keep_token) if keep_token else ""
    with pool.connection() as conn:
        rows = conn.execute("DELETE FROM sessions WHERE contract_id = %s AND token_hash <> %s RETURNING token_hash",
                            (contract_id, keep)).fetchall()
    try:
        for row in rows:                       # и из кэша Redis: там сессия помнится ещё минуту
            r().delete(f"sess:{row['token_hash']}")
    except redis.RedisError:
        pass
    return len(rows)


def client_ip(request: Request) -> str:
    """Адрес посетителя — по нему считаются лимиты попыток.
    За nginx настоящий адрес лежит в заголовке X-Real-IP. Но заголовок может прислать кто угодно, поэтому верим ему,
    только когда запрос пришёл от «своего» соседа (nginx во внутренней сети Docker, этот же компьютер).
    Иначе злоумышленник менял бы заголовок на каждом запросе и обходил бы лимит входа."""
    peer = request.client.host if request.client else ""
    forwarded = request.headers.get("x-real-ip")
    if forwarded and _trusted_peer(peer):
        return forwarded.strip()[:64]
    return peer or "?"


def _trusted_peer(peer: str) -> bool:
    if peer == "testclient":                   # так представляется встроенный клиент автотестов
        return True
    try:
        ip = ipaddress.ip_address(peer)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_private


def token_of(request: Request) -> str | None:
    """Сайт носит токен в cookie, мобильное приложение — в заголовке Authorization: Bearer ..."""
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip() or None
    return request.cookies.get(COOKIE)


def current_user(request: Request) -> dict:
    """Кто пришёл: по токену находим сессию. Нет сессии — 401, и страница отправит на вход.
    Результат на минуту запоминается в Redis, чтобы не ходить в базу на каждый запрос."""
    token = token_of(request)
    if not token:
        raise HTTPException(401, "Нужно войти")
    key = f"sess:{_hash_token(token)}"
    try:
        hit = r().get(key)
        if hit:
            return json.loads(hit)
    except redis.RedisError:
        pass
    user = _load_session(token)
    try:
        r().set(key, json.dumps(user), ex=60)
    except redis.RedisError:
        pass
    return user


def _load_session(token: str) -> dict:
    with pool.connection() as conn:
        row = conn.execute(
            """SELECT s.contract_id, s.staff_id, st.role, st.full_name, st.active
               FROM sessions s
               LEFT JOIN staff st ON st.id = s.staff_id
               WHERE s.token_hash = %s AND s.expires_at > now()""", (_hash_token(token),)).fetchone()
    if row is None or (row["staff_id"] is not None and not row["active"]):
        raise HTTPException(401, "Сессия закончилась — войдите заново")
    return {"contract_id": row["contract_id"], "staff_id": row["staff_id"],
            "role": row["role"] or "subscriber", "name": row["full_name"]}


def require_subscriber(request: Request) -> dict:
    user = current_user(request)
    if user["role"] != "subscriber":
        raise HTTPException(403, "Это страница абонента")
    return user


def require_staff(request: Request) -> dict:
    """Любой сотрудник (роль не важна). Что именно можно — решает require_perm."""
    user = current_user(request)
    if user.get("staff_id") is None:
        raise HTTPException(403, "Только для сотрудников")
    return user


def require_admin(request: Request) -> dict:
    user = current_user(request)
    if user["role"] not in ("root", "owner", "admin"):
        raise HTTPException(403, "Только для администратора")
    return user


# ── Роли и права (таблицы roles / permissions / role_permissions, миграция 006) ─────────
_PERMS: dict[str, tuple[float, frozenset]] = {}      # роль → (когда загрузили, её права); держим 20 секунд
_RANKS: dict[str, int] = {}


def perms_of(role: str) -> frozenset:
    """Какие права у роли. Короткий кэш в памяти: права меняются редко, а проверка нужна на каждый запрос."""
    import time
    hit = _PERMS.get(role)
    if hit and time.monotonic() - hit[0] < 20:
        return hit[1]
    with pool.connection() as conn:
        if role == "root":    # Разработчик системы: ВСЕ права из таблицы permissions, в том числе добавленные позже
            rows = conn.execute("SELECT code AS perm_code FROM permissions").fetchall()
        else:
            rows = conn.execute("SELECT perm_code FROM role_permissions WHERE role_code = %s", (role,)).fetchall()
    perms = frozenset(r["perm_code"] for r in rows)
    _PERMS[role] = (time.monotonic(), perms)
    return perms


_PERSON: dict[int, tuple[float, frozenset]] = {}     # сотрудник → (когда загрузили, его итоговые права)


def perms_for(user: dict) -> frozenset:
    """Итоговые права человека = права роли + личные добавки − личные запреты (таблица staff_permissions)."""
    import time
    sid = user.get("staff_id")
    hit = _PERSON.get(sid)
    if hit and time.monotonic() - hit[0] < 20:
        return hit[1]
    with pool.connection() as conn:
        rows = conn.execute("SELECT perm_code, allow FROM staff_permissions WHERE staff_id = %s", (sid,)).fetchall()
    perms = (perms_of(user["role"]) | {r["perm_code"] for r in rows if r["allow"]}) - {r["perm_code"] for r in rows if not r["allow"]}
    _PERSON[sid] = (time.monotonic(), frozenset(perms))
    return _PERSON[sid][1]


def rank_of(role: str) -> int:
    if role not in _RANKS:
        with pool.connection() as conn:
            row = conn.execute("SELECT rank FROM roles WHERE code = %s", (role,)).fetchone()
        _RANKS[role] = row["rank"] if row else 0
    return _RANKS[role]


def forget_perms() -> None:
    _PERMS.clear()
    _RANKS.clear()
    _PERSON.clear()


def require_perm(*codes: str):
    """Зависимость FastAPI: пропускает сотрудника, у чьей роли есть ВСЕ перечисленные права.
    Пример: Depends(require_perm("tariff.change")). Нет права — 403 с понятным текстом."""
    def check(request: Request) -> dict:
        user = require_staff(request)
        have = perms_for(user)
        missing = [c for c in codes if c not in have]
        if missing:
            raise HTTPException(403, "У вашей роли нет права на это действие")
        return {**user, "perms": have}
    return check
