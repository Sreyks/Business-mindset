# [(2) ЭТАП 2 Advanced — задачи мастера: подтверждение подключения услуг]
"""Мастер видит заказы услуг, которые оператор отправил ему, и подтверждает их.

Кто что может:
  • оператор оформляет услугу, которой нужен мастер (внешний IP, роутер, приставка), — она получает статус «ожидает мастера»
    и закрепляется за мастером с наименьшей очередью (manage.pick_master);
  • подтвердить может ТОЛЬКО закреплённый мастер (или Глава / Разработчик — как запасной выход, если мастер заболел);
    остальные получают отказ даже при наличии права: чужой заказ не закрыть;
  • после подтверждения услуга становится действующей, плата начинается с этого дня, абонент получает уведомление.
Отказ мастера удаляет заказ и тоже уведомляет абонента, причина обязательна."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import cache
from ..db import pool
from ..security import require_perm
from ..shared import audit

router = APIRouter()
BOSSES = ("owner", "root")      # могут закрыть чужой заказ


def _my_tasks(conn, user: dict, only_open: bool = True) -> list[dict]:
    boss = user["role"] in BOSSES
    return conn.execute(
        """SELECT cs.contract_id, sv.code, sv.name AS service, sv.price_kop, cs.requested_at, cs.assigned_to,
                  a.full_name AS master_name, a.phone AS master_phone, rq.full_name AS requested_name,
                  c.number, c.service_address, s.surname || ' ' || s.first_name AS subscriber, s.phone AS subscriber_phone
           FROM contract_services cs
           JOIN services sv ON sv.id = cs.service_id
           JOIN contracts c ON c.id = cs.contract_id
           JOIN subscribers s ON s.id = c.subscriber_id
           LEFT JOIN staff a  ON a.id = cs.assigned_to
           LEFT JOIN staff rq ON rq.id = cs.requested_by
           WHERE cs.status = 'pending' AND (%s OR cs.assigned_to = %s OR cs.assigned_to IS NULL)
           ORDER BY cs.requested_at""", (boss, user["staff_id"])).fetchall()


@router.get("/api/admin/tasks")
def my_tasks(user: dict = Depends(require_perm("services.confirm"))):
    with pool.connection() as conn:
        return _my_tasks(conn, user)


class DeclineIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


def _load(conn, contract_id: int, code: str, user: dict) -> dict:
    row = conn.execute(
        """SELECT cs.service_id, cs.assigned_to, sv.name FROM contract_services cs JOIN services sv ON sv.id = cs.service_id
           WHERE cs.contract_id = %s AND sv.code = %s AND cs.status = 'pending' FOR UPDATE OF cs""", (contract_id, code)).fetchone()
    if row is None:
        raise HTTPException(404, "Такого заказа нет или он уже обработан")
    if row["assigned_to"] not in (None, user["staff_id"]) and user["role"] not in BOSSES:
        raise HTTPException(403, "Этот заказ закреплён за другим мастером. Подтвердить его может только он.")
    return row


def _notify(conn, contract_id: int, title: str, body: str) -> None:
    conn.execute("INSERT INTO notifications (contract_id, kind, title, body) VALUES (%s, 'answer', %s, %s)", (contract_id, title, body))


@router.post("/api/admin/tasks/{contract_id}/{code}/confirm")
def confirm(contract_id: int, code: str, user: dict = Depends(require_perm("services.confirm"))):
    with pool.connection() as conn:
        row = _load(conn, contract_id, code, user)
        conn.execute(
            """UPDATE contract_services SET status = 'active', since = current_date, confirmed_by = %s, confirmed_at = now(), assigned_to = COALESCE(assigned_to, %s)
               WHERE contract_id = %s AND service_id = %s""", (user["staff_id"], user["staff_id"], contract_id, row["service_id"]))
        audit(conn, user, contract_id, "service_confirm", code)
        _notify(conn, contract_id, "Услуга подключена", f"Мастер подтвердил подключение: «{row['name']}». Плата начнётся с сегодняшнего дня.")
    cache.forget("admin:stats")
    return {"ok": True}


@router.post("/api/admin/tasks/{contract_id}/{code}/decline")
def decline(contract_id: int, code: str, body: DeclineIn, user: dict = Depends(require_perm("services.confirm"))):
    with pool.connection() as conn:
        row = _load(conn, contract_id, code, user)
        conn.execute("DELETE FROM contract_services WHERE contract_id = %s AND service_id = %s AND status = 'pending'", (contract_id, row["service_id"]))
        audit(conn, user, contract_id, "service_decline", f"{code}: {body.reason.strip()}")
        _notify(conn, contract_id, "Услугу не удалось подключить", f"«{row['name']}»: {body.reason.strip()}")
    cache.forget("admin:stats")
    return {"ok": True}
