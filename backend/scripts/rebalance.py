# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL]
"""Делает долги реалистичнее: после сидера должников бывает ~80%, а в жизни — каждый шестой-седьмой.

Что делает: большинству должников (кроме приостановленных договоров) дописывает свежий платёж «погасил долг и
оплатил следующий месяц». История не переписывается — это обычные новые строки в operations (баланс всё так же
равен сумме операций). Потом обновляет колонку «Баланс» в файле логинов (пароли не трогает).

Запуск:  python -m scripts.rebalance            (повторный запуск ничего не меняет, если должников уже мало)
"""
import os
import pathlib
import random
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from scripts.common import owner_connect

TZ = ZoneInfo("Europe/Moscow")
KEEP_DEBTORS = 14          # столько должников оставляем (включая приостановленных)
TITLES = ["Оплата банковской картой", "Оплата через СБП", "Оплата в терминале", "Автоплатёж с карты"]


def round_up(kop: int, step_rub: int = 100) -> int:
    step = step_rub * 100
    return -(-kop // step) * step


def main() -> None:
    rng = random.Random(2026)
    now = datetime.now(TZ)
    with owner_connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT b.contract_id, b.balance_kop, c.status, c.number
                       FROM v_balance b JOIN contracts c ON c.id = b.contract_id
                       WHERE b.balance_kop < 0 ORDER BY b.contract_id""")
        debtors = cur.fetchall()
        active = [d for d in debtors if d["status"] == "active"]
        paused = len(debtors) - len(active)
        to_pay = max(0, len(active) - max(0, KEEP_DEBTORS - paused))
        rng.shuffle(active)
        fixed = 0
        for d in active[:to_pay]:
            # месячная плата = списания последнего месяца, в котором они были
            cur.execute("""SELECT COALESCE(-sum(amount_kop), 0) AS fee FROM operations
                           WHERE contract_id = %s AND kind = 'charge'
                             AND date_trunc('month', happened_at) = (SELECT date_trunc('month', max(happened_at))
                                                                     FROM operations WHERE contract_id = %s AND kind = 'charge')""",
                        (d["contract_id"], d["contract_id"]))
            fee = int(cur.fetchone()["fee"])
            cur.execute("SELECT max(happened_at) AS t FROM operations WHERE contract_id = %s", (d["contract_id"],))
            last = cur.fetchone()["t"]
            when = max(now - timedelta(days=rng.randint(0, 9), hours=rng.randint(0, 20)), last + timedelta(minutes=5))
            when = min(when, now)
            amount = round_up(-d["balance_kop"] + fee + rng.choice([0, 0, 10000, 20000]))
            cur.execute("""INSERT INTO operations (contract_id, happened_at, kind, amount_kop, title)
                           VALUES (%s, %s, 'payment', %s, %s)""", (d["contract_id"], when, amount, rng.choice(TITLES)))
            fixed += 1
        conn.commit()
        cur.execute("SELECT c.number, b.balance_kop FROM v_balance b JOIN contracts c ON c.id = b.contract_id")
        bal = {r["number"]: r["balance_kop"] for r in cur.fetchall()}
        cur.execute("SELECT count(*) AS n FROM v_balance WHERE balance_kop < 0")
        left = cur.fetchone()["n"]
    print(f"  погашено долгов: {fixed}, осталось должников: {left}")

    path = pathlib.Path(os.environ.get("LOGINS_DIR", "/srv/data")) / "ЛОГИНЫ-ДЕМО.md"
    if path.exists():
        row = re.compile(r"^\| `(\d{6})` \| (`[^`]+`) \| (.*?) \| (-?[\d.]+) \| (\w+) \|$")
        out = []
        for line in path.read_text(encoding="utf-8").splitlines():
            m = row.match(line)
            if m and m.group(1) in bal:
                line = f"| `{m.group(1)}` | {m.group(2)} | {m.group(3)} | {bal[m.group(1)] / 100:.2f} | {m.group(5)} |"
            out.append(line)
        path.write_text("\n".join(out) + "\n", encoding="utf-8")
        print(f"  балансы в {path.name} обновлены")


if __name__ == "__main__":
    main()
