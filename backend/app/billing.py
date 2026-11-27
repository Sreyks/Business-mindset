# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: ежемесячное списание абонентской платы]
"""Биллинг: раз в месяц списываем абонентскую плату — тариф плюс подключённые услуги.

Это та самая бизнес-логика оператора. Базу НЕ меняем: списание — обычная строка в таблице operations
с видом 'charge' и отрицательной суммой (баланс = сумма строк, см. 001_init.sql).

Идемпотентность (важное слово!): функцию можно запускать хоть каждую минуту — второй раз она ничего не спишет,
потому что видит, что строка с таким названием за этот месяц уже есть. Без этого после перезапуска worker
абонентов списали бы дважды.
"""
from datetime import date

MONTHS = ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август",
          "сентябрь", "октябрь", "ноябрь", "декабрь"]   # те же названия, что и в scripts/seed_fake.py


def charge_title(name: str, month: date) -> str:
    return f"{name} за {MONTHS[month.month - 1]} {month.year}"


def charge_month(conn, month: date) -> int:
    """Списывает за месяц у всех активных договоров. Возвращает, сколько договоров списали."""
    contracts = conn.execute(
        """SELECT c.id, t.name AS tariff_name, t.price_kop
           FROM contracts c JOIN tariffs t ON t.id = c.tariff_id
           WHERE c.status = 'active' AND c.signed_at <= %s""", (month,)).fetchall()
    charged = 0
    for c in contracts:
        items = [(f"Абонентская плата «{c['tariff_name']}»", c["price_kop"])]
        items += [(s["name"], s["price_kop"]) for s in conn.execute(
            """SELECT sv.name, sv.price_kop FROM contract_services cs JOIN services sv ON sv.id = cs.service_id
               WHERE cs.contract_id = %s AND cs.status = 'active' AND cs.since <= %s""", (c["id"], month)).fetchall()]
        did = False
        for name, price in items:
            if price <= 0:
                continue
            title = charge_title(name, month)
            exists = conn.execute("SELECT 1 FROM operations WHERE contract_id = %s AND kind = 'charge' AND title = %s",
                                  (c["id"], title)).fetchone()
            if not exists:
                conn.execute("INSERT INTO operations (contract_id, kind, amount_kop, title) VALUES (%s, 'charge', %s, %s)",
                             (c["id"], -price, title))
                did = True
        charged += did
    return charged
