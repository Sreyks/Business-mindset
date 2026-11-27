# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL]
"""Показывает «уравнение» денег одного договора прямо в терминале.

  docker compose run --rm tools python -m scripts.report 123456
"""
import sys

from scripts.common import owner_connect


def rub(k: int) -> str:
    return f"{k / 100:,.2f}".replace(",", " ").replace(".", ",")


def main() -> None:
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        sys.exit("Укажите номер договора: python -m scripts.report 123456")
    with owner_connect() as conn:
        c = conn.execute(
            """SELECT c.id, c.number, s.surname || ' ' || s.first_name AS name, t.code, b.balance_kop
               FROM contracts c JOIN subscribers s ON s.id = c.subscriber_id
               JOIN tariffs t ON t.id = c.tariff_id JOIN v_balance b ON b.contract_id = c.id
               WHERE c.number = %s""", (sys.argv[1],)).fetchone()
        if c is None:
            sys.exit("Такого договора нет")
        rows = conn.execute(
            """SELECT happened_at, amount_kop, title, balance_after_kop
               FROM v_ledger WHERE contract_id = %s ORDER BY happened_at, id""", (c["id"],)).fetchall()

    print(f"Договор {c['number']} — {c['name']} — тариф {c['code']}\n")
    print(f"{'Когда':<17} {'Сумма':>12} {'Баланс после':>14}  Что")
    for r in rows:
        print(f"{r['happened_at']:%d.%m.%Y %H:%M} {rub(r['amount_kop']):>12} {rub(r['balance_after_kop']):>14}  {r['title']}")
    terms = " ".join(("+" if r["amount_kop"] > 0 else "−") + rub(abs(r["amount_kop"])) for r in rows)
    print(f"\nУравнение: 0 {terms} = {rub(c['balance_kop'])} ₽")
    check = sum(r["amount_kop"] for r in rows)
    print("Проверка: сумма операций", "СХОДИТСЯ" if check == c["balance_kop"] else "НЕ СХОДИТСЯ", "с балансом")


if __name__ == "__main__":
    main()
