# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: управление договором сотрудником]
"""Что сотрудник может сделать с договором абонента: сменить тариф, подключить/отключить услугу,
приостановить/возобновить договор, сбросить пароль (после проверки паспорта по последним 4 цифрам).

У каждого действия своё право (см. таблицу permissions): тариф — tariff.change, услуги — services.manage,
статус — contract.status, пароль — password.reset + passport.verify. Каждое действие пишется в журнал,
а абонент получает уведомление в кабинете."""
import os
import secrets
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import cache, changes, security
from ..db import pool
from ..security import require_perm
from ..shared import audit

PASSPORT_KEY = os.environ.get("PASSPORT_KEY", "")

router = APIRouter()
WORDS = ["kot", "les", "more", "dom", "luna", "zima", "leto", "reka", "gora", "sova", "lis", "yozh", "klen", "dub"]


def temp_password() -> str:
    """Временный пароль: слово-цифры-хвост (≥ 8 знаков). Показывается сотруднику один раз, в базе лежит только хэш."""
    return f"{secrets.choice(WORDS)}-{secrets.randbelow(9000) + 1000}-{secrets.token_hex(2)}"


def _notify(conn, contract_id: int, title: str, body: str) -> None:
    conn.execute("INSERT INTO notifications (contract_id, kind, title, body) VALUES (%s, 'answer', %s, %s)",
                 (contract_id, title, body))


def _contract(conn, contract_id: int) -> dict:
    row = conn.execute("SELECT id, status, tariff_id FROM contracts WHERE id = %s", (contract_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Договор не найден")
    if row["status"] == "closed":
        raise HTTPException(409, "Договор закрыт — менять его нельзя")
    if row["status"] == "new":
        raise HTTPException(409, "Абонент ещё не купил тариф — менять пока нечего (он сам выберет тариф в кабинете)")
    return row


class TariffIn(BaseModel):
    tariff_code: str = Field(min_length=3, max_length=20)
    comment: str = Field(default="", max_length=300)


@router.post("/api/admin/contracts/{contract_id}/tariff")
def change_tariff(contract_id: int, body: TariffIn, user: dict = Depends(require_perm("tariff.change"))):
    with pool.connection() as conn:
        c = _contract(conn, contract_id)
        t = conn.execute("SELECT id, name, active FROM tariffs WHERE code = %s", (body.tariff_code,)).fetchone()
        if t is None or not t["active"]:
            raise HTTPException(422, "Такого тарифа нет или он снят с продажи")
        if t["id"] == c["tariff_id"]:
            raise HTTPException(409, "У абонента уже этот тариф")
        res = changes.schedule(conn, user, contract_id, "tariff", {"code": body.tariff_code}, f"Смена тарифа на «{t['name']}»")
    return {"ok": True, "tariff": t["name"], **res}


class ServiceIn(BaseModel):
    code: str = Field(min_length=3, max_length=20)
    on: bool


def pick_master(conn) -> dict | None:
    """Мастер для заказа: активный сотрудник с правом services.confirm из техподдержки, у кого меньше всего заказов в ожидании."""
    return conn.execute(
        """SELECT st.id, st.full_name, st.phone FROM staff st
           WHERE st.active AND st.role = 'tech'
           ORDER BY (SELECT count(*) FROM contract_services cs WHERE cs.assigned_to = st.id AND cs.status = 'pending'), st.id LIMIT 1""").fetchone()


@router.post("/api/admin/contracts/{contract_id}/services")
def change_service(contract_id: int, body: ServiceIn, user: dict = Depends(require_perm("services.manage"))):
    """Подключить / отключить услугу.
    Отключить — сразу. Подключить услугу, которой нужен мастер (внешний IP, роутер, приставка), оператор сам НЕ может:
    создаётся заказ со статусом «ожидает мастера», он уходит мастеру, и услуга начнёт действовать, только когда мастер подтвердит."""
    with pool.connection() as conn:
        _contract(conn, contract_id)
        sv = conn.execute("SELECT id, name, needs_master FROM services WHERE code = %s", (body.code,)).fetchone()
        if sv is None:
            raise HTTPException(422, "Такой услуги нет")
        have = conn.execute("SELECT status FROM contract_services WHERE contract_id = %s AND service_id = %s", (contract_id, sv["id"])).fetchone()
        if body.on:
            if have:
                raise HTTPException(409, "Услуга уже подключена" if have["status"] == "active" else "Заказ уже отправлен мастеру, ждём его подтверждения")
            if sv["needs_master"]:
                m = pick_master(conn)
                conn.execute(
                    """INSERT INTO contract_services (contract_id, service_id, since, status, assigned_to, requested_by)
                       VALUES (%s, %s, current_date, 'pending', %s, %s)""", (contract_id, sv["id"], m and m["id"], user["staff_id"]))
                audit(conn, user, contract_id, "service_order", f"{body.code} → мастер {m['full_name'] if m else 'не назначен'}")
                _notify(conn, contract_id, "Заказ услуги принят",
                        f"Услуга «{sv['name']}» ожидает мастера." + (f" Мастер: {m['full_name']}" + (f", телефон {m['phone']}" if m["phone"] else "") + "." if m else ""))
                return {"ok": True, "pending": True, "master_name": m["full_name"] if m else None, "master_phone": m["phone"] if m else None}
        elif not have:
            raise HTTPException(409, "Услуга и так не подключена")
        # обычные услуги (без мастера) тоже не включаются мгновенно: попадают в очередь изменений
        res = changes.schedule(conn, user, contract_id, "service", {"code": body.code, "on": body.on},
                               f"{'Подключение' if body.on else 'Отключение'} услуги «{sv['name']}»")
    return {"ok": True, **res}


class StatusIn(BaseModel):
    status: Literal["active", "paused"]
    comment: str = Field(default="", max_length=300)


@router.post("/api/admin/contracts/{contract_id}/status")
def change_status(contract_id: int, body: StatusIn, user: dict = Depends(require_perm("contract.status"))):
    with pool.connection() as conn:
        c = _contract(conn, contract_id)
        if c["status"] == body.status:
            raise HTTPException(409, "Договор уже в этом состоянии")
        res = changes.schedule(conn, user, contract_id, "status", {"status": body.status},
                               "Приостановка договора" if body.status == "paused" else "Возобновление договора")
    return {"ok": True, **res}


class ResetIn(BaseModel):
    passport_tail: str = Field(pattern=r"^\d{4}$")     # ровно 4 последние цифры номера паспорта


@router.post("/api/admin/contracts/{contract_id}/reset-password")
def reset_password(contract_id: int, body: ResetIn,
                   user: dict = Depends(require_perm("password.reset", "passport.verify"))):
    """Пароль абонента никто не знает и не раздаёт. Если человек забыл — оператор по телефону просит последние
    4 цифры паспорта; совпало — система выдаёт временный пароль, оператор диктует его абоненту."""
    if not cache.allow(f"pwreset:{contract_id}", 5, 3600) or not cache.allow(f"pwreset-staff:{user['staff_id']}", 30, 3600):
        raise HTTPException(429, "Слишком много попыток проверки паспорта. Подождите час.")
    with pool.connection() as conn:
        _contract(conn, contract_id)
        if conn.execute("SELECT 1 FROM subscriber_accounts WHERE contract_id = %s", (contract_id,)).fetchone() is None:
            raise HTTPException(404, "У договора нет учётной записи")
        ok = conn.execute("SELECT passport_verify(%s, %s, %s, %s) AS ok",
                          (contract_id, user["staff_id"], body.passport_tail, PASSPORT_KEY)).fetchone()["ok"]
        pw = temp_password() if ok else None
        if ok:
            conn.execute("""UPDATE subscriber_accounts SET pass_hash = %s, failed_attempts = 0, locked_until = NULL
                            WHERE contract_id = %s""", (security.hasher.hash(pw), contract_id))
            conn.execute("DELETE FROM sessions WHERE contract_id = %s", (contract_id,))     # старые входы закрываем
            audit(conn, user, contract_id, "password_reset", "Выдан временный пароль после проверки паспорта")
    if not ok:      # отказ — ПОСЛЕ выхода из with: иначе ошибка откатила бы запись «паспорт НЕ совпал» в журнале
        raise HTTPException(403, "Паспорт не подтверждён: последние цифры не совпали или паспорт не внесён")
    return {"temp_password": pw, "note": "Продиктуйте пароль абоненту и попросите сразу сменить его в настройках."}



@router.get("/api/admin/changes")
def pending_list(user: dict = Depends(require_perm("subscribers.view"))):
    """Изменения, которые ждут применения: кто поставил, что меняется и когда вступит в силу."""
    with pool.connection() as conn:
        return conn.execute(
            """SELECT c.id, c.contract_id, ct.number, s.surname || ' ' || s.first_name AS subscriber, c.kind, c.summary, c.apply_at, c.requested_at,
                      c.requested_by, st.full_name AS requested_name
               FROM pending_changes c JOIN contracts ct ON ct.id = c.contract_id JOIN subscribers s ON s.id = ct.subscriber_id
               LEFT JOIN staff st ON st.id = c.requested_by
               WHERE c.status = 'pending' ORDER BY c.apply_at LIMIT 100""").fetchall()


@router.post("/api/admin/changes/{change_id}/cancel")
def pending_cancel(change_id: int, user: dict = Depends(require_perm("subscribers.view"))):
    with pool.connection() as conn:
        changes.cancel(conn, change_id, user)
    return {"ok": True}
