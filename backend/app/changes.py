# [(2) ЭТАП 2 Advanced — очередь изменений договора с задержкой]
"""Изменения тарифа, услуг и статуса договора не вступают в силу сразу.

Путь изменения:
  1) оператор нажимает «Сменить тариф» → schedule() кладёт строку в pending_changes с apply_at = сейчас + 5 минут;
     абонент получает уведомление «принято, вступит в силу в течение 5 минут», в админке изменение видно в списке «в очереди»;
  2) пока время не вышло, оператор (или Глава / Разработчик) может отменить — cancel();
  3) раз в 15 секунд фоновая задача loop() вызывает apply_due(): всё, что созрело, применяется, абонент получает «применено».

Зачем: ошибка или злой умысел одного сотрудника не бьют по абоненту мгновенно, у остальных есть время заметить.
Задержка задаётся переменной CHANGE_DELAY_SECONDS (0 — применять сразу; так работают тесты)."""
import asyncio
import json
import logging
import os

from fastapi import HTTPException

from . import cache
from .db import pool
from .shared import audit

log = logging.getLogger("asvt.changes")
DELAY = int(os.environ.get("CHANGE_DELAY_SECONDS", "300"))
BOSSES = ("owner", "root")


def _notify(conn, contract_id: int, title: str, body: str) -> None:
    conn.execute("INSERT INTO notifications (contract_id, kind, title, body) VALUES (%s, 'answer', %s, %s)", (contract_id, title, body))


def _wait_word() -> str:
    return "в течение 5 минут" if DELAY == 300 else f"через {max(1, round(DELAY / 60))} мин"


def schedule(conn, user: dict, contract_id: int, kind: str, payload: dict, summary: str) -> dict:
    """Поставить изменение в очередь. Одно и то же изменение дважды в очередь не попадёт."""
    code = payload.get("code") if kind == "service" else None
    dup = conn.execute(
        """SELECT 1 FROM pending_changes WHERE contract_id = %s AND status = 'pending' AND kind = %s
           AND (%s::text IS NULL OR payload->>'code' = %s::text)""", (contract_id, kind, code, code)).fetchone()
    if dup:
        raise HTTPException(409, "Такое изменение уже ждёт применения. Отмените его или дождитесь.")
    row = conn.execute(
        """INSERT INTO pending_changes (contract_id, kind, payload, summary, requested_by, apply_at)
           VALUES (%s, %s, %s::jsonb, %s, %s, now() + make_interval(secs => %s)) RETURNING id, apply_at""",
        (contract_id, kind, json.dumps(payload, ensure_ascii=False), summary, user["staff_id"], DELAY)).fetchone()
    audit(conn, user, contract_id, "change_schedule", f"{summary} (вступит в силу {_wait_word()})")
    if DELAY > 0:
        _notify(conn, contract_id, "Изменение принято", f"{summary}. Оно вступит в силу {_wait_word()}.")
    else:
        _apply_rows(conn)
    cache.forget("admin:stats")
    return {"pending": DELAY > 0, "change_id": row["id"], "apply_at": row["apply_at"], "delay_s": DELAY}


def _apply_one(conn, ch: dict) -> None:
    """Выполнить одно изменение. Состояние проверяем заново: за 5 минут договор мог закрыться, а тариф сняться с продажи."""
    cid, p, who = ch["contract_id"], ch["payload"], {"staff_id": ch["requested_by"]}
    c = conn.execute("SELECT status FROM contracts WHERE id = %s FOR UPDATE", (cid,)).fetchone()
    if c is None or c["status"] in ("closed", "new"):
        raise ValueError("договор закрыт или ещё не активен")
    if ch["kind"] == "tariff":
        t = conn.execute("SELECT id, name, active FROM tariffs WHERE code = %s", (p["code"],)).fetchone()
        if t is None or not t["active"]:
            raise ValueError("тариф снят с продажи")
        conn.execute("UPDATE contracts SET tariff_id = %s WHERE id = %s", (t["id"], cid))
        audit(conn, who, cid, "tariff_change", f"→ {p['code']} (применено из очереди)")
        _notify(conn, cid, "Тариф изменён", f"Вы переведены на тариф «{t['name']}». Новая плата — со следующего списания.")
    elif ch["kind"] == "status":
        conn.execute("UPDATE contracts SET status = %s WHERE id = %s", (p["status"], cid))
        audit(conn, who, cid, "contract_status", f"→ {p['status']} (применено из очереди)")
        _notify(conn, cid, "Статус договора изменён", "Договор приостановлен." if p["status"] == "paused" else "Договор возобновлён, интернет снова доступен.")
    else:
        sv = conn.execute("SELECT id, name FROM services WHERE code = %s", (p["code"],)).fetchone()
        if sv is None:
            raise ValueError("услуга не найдена")
        if p["on"]:
            conn.execute("""INSERT INTO contract_services (contract_id, service_id, since, requested_by, confirmed_by, confirmed_at)
                            VALUES (%s, %s, current_date, %s, %s, now()) ON CONFLICT DO NOTHING""", (cid, sv["id"], ch["requested_by"], ch["requested_by"]))
        else:
            conn.execute("DELETE FROM contract_services WHERE contract_id = %s AND service_id = %s", (cid, sv["id"]))
        audit(conn, who, cid, "service_on" if p["on"] else "service_off", f"{p['code']} (применено из очереди)")
        _notify(conn, cid, "Услуги изменены", f"Услуга «{sv['name']}» {'подключена' if p['on'] else 'отключена'}.")


def _apply_rows(conn) -> int:
    rows = conn.execute(
        """SELECT id, contract_id, kind, payload, requested_by FROM pending_changes
           WHERE status = 'pending' AND apply_at <= now() ORDER BY id LIMIT 50 FOR UPDATE SKIP LOCKED""").fetchall()
    for ch in rows:
        try:
            with conn.transaction():                       # сбой одного изменения не ломает остальные
                _apply_one(conn, ch)
            conn.execute("UPDATE pending_changes SET status = 'applied', done_at = now() WHERE id = %s", (ch["id"],))
        except Exception as e:                             # noqa: BLE001 — любая причина записывается в note
            conn.execute("UPDATE pending_changes SET status = 'failed', done_at = now(), note = %s WHERE id = %s", (str(e)[:300], ch["id"]))
            log.warning("изменение %s не применено: %s", ch["id"], e)
    return len(rows)


def apply_due() -> int:
    """Применить всё, что созрело. Можно вызывать из нескольких процессов: FOR UPDATE SKIP LOCKED не даст применить дважды."""
    with pool.connection() as conn:
        n = _apply_rows(conn)
    if n:
        cache.forget("admin:stats")
    return n


def cancel(conn, change_id: int, user: dict) -> None:
    row = conn.execute("SELECT id, contract_id, requested_by, summary FROM pending_changes WHERE id = %s AND status = 'pending' FOR UPDATE", (change_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Изменение уже применено, отменено или не существует")
    if row["requested_by"] != user["staff_id"] and user["role"] not in BOSSES:
        raise HTTPException(403, "Отменить может тот, кто поставил изменение, либо Глава и Разработчик")
    conn.execute("UPDATE pending_changes SET status = 'cancelled', done_at = now() WHERE id = %s", (change_id,))
    audit(conn, user, row["contract_id"], "change_cancel", row["summary"])
    _notify(conn, row["contract_id"], "Изменение отменено", f"{row['summary']} — отменено до применения. Ничего не изменилось.")
    cache.forget("admin:stats")


async def loop() -> None:
    """Фоновая задача сайта: раз в 15 секунд применяет созревшие изменения."""
    while True:
        await asyncio.sleep(15)
        try:
            await asyncio.to_thread(apply_due)
        except Exception:                                  # noqa: BLE001 — цикл не должен умирать из-за одной ошибки
            log.exception("сбой применения очереди изменений")
