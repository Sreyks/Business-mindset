# [(2) ЭТАП 2 Advanced — Web UI, Redis, worker, Docker: фоновый работник (worker)]
import json
import logging
import time

import redis

from datetime import date

from . import billing
from .cache import r
from .db import pool
from .events import QUEUE

log = logging.getLogger("asvt.worker")


def rub(kop: int) -> str:
    return f"{kop / 100:,.0f}".replace(",", " ") + " ₽"


def notify(conn, contract_id: int, kind: str, title: str, body: str = "") -> None:
    row = conn.execute(
        """INSERT INTO notifications (contract_id, kind, title, body) VALUES (%s, %s, %s, %s)
           RETURNING id, kind, title, body, created_at""", (contract_id, kind, title, body)).fetchone()
    row["created_at"] = row["created_at"].isoformat()
    r().publish(f"asvt:notify:{contract_id}", json.dumps(row, ensure_ascii=False))


def handle(event: dict) -> None:
    cid, kind = event["contract_id"], event["kind"]
    with pool.connection() as conn:
        if kind == "payment":
            bal = conn.execute("SELECT balance_kop FROM v_balance WHERE contract_id = %s", (cid,)).fetchone()
            notify(conn, cid, "payment", "Платёж зачислен",
                   f"На счёт поступило {rub(event['amount_kop'])}. Баланс: {rub(bal['balance_kop'])}.")
        elif kind == "request_new":
            notify(conn, cid, "request", f"Заявка № {event['request_id']} принята",
                   "Мы ответим в течение рабочего дня. Ответ появится здесь.")
        elif kind == "request_answered":
            notify(conn, cid, "answer", f"Ответ по заявке № {event['request_id']}", event.get("answer", "")[:240])


def low_balance_scan() -> int:
    with pool.connection() as conn:
        rows = conn.execute(
            """SELECT c.id, b.balance_kop, t.price_kop
               FROM contracts c
               JOIN v_balance b ON b.contract_id = c.id
               JOIN tariffs t   ON t.id = c.tariff_id
               WHERE c.status = 'active' AND b.balance_kop < t.price_kop
                 AND NOT EXISTS (SELECT 1 FROM notifications n
                                 WHERE n.contract_id = c.id AND n.kind = 'low_balance'
                                   AND n.created_at > now() - interval '7 days')
               LIMIT 200""").fetchall()
        for row in rows:
            body = (f"Баланс {rub(row['balance_kop'])}, а абонентская плата {rub(row['price_kop'])}. "
                    "Пополните счёт, чтобы интернет не отключился.")
            notify(conn, row["id"], "low_balance", "Баланс ниже абонентской платы", body)
    return len(rows)


def billing_scan() -> int:
    """Раз в минуту проверяем: абонплата за текущий месяц списана? Если нет — списываем (см. billing.py)."""
    with pool.connection() as conn:
        return billing.charge_month(conn, date.today().replace(day=1))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    pool.open(wait=True, timeout=60)
    log.info("worker запущен")
    next_scan = 0.0
    next_billing = 0.0
    while True:
        try:
            r().set("asvt:worker:heartbeat", int(time.time()), ex=30)
            if time.time() >= next_scan:
                n = low_balance_scan()
                next_scan = time.time() + 60
                if n:
                    log.info("напоминаний о балансе: %s", n)
            if time.time() >= next_billing:
                n = billing_scan()
                next_billing = time.time() + 3600   # раз в час достаточно: списание идемпотентно
                if n:
                    log.info("списана абонплата у договоров: %s", n)
            item = r().brpop(QUEUE, timeout=1)   # меньше таймаута сокета (2 с) в cache.r(), иначе пустая очередь давала ложную «ошибку Redis»
            if item:
                handle(json.loads(item[1]))
        except redis.RedisError as exc:
            log.warning("Redis недоступен: %s", exc)
            time.sleep(3)
        except Exception:
            log.exception("ошибка обработки события")
            time.sleep(1)


if __name__ == "__main__":
    main()
