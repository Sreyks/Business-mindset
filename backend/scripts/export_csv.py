# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL]
"""Выгрузка договоров с балансами в CSV (открывается в Excel). БЕЗ паспортов и паролей.

  docker compose run --rm tools python -m scripts.export_csv
  → data/export-ГГГГ-ММ-ДД.csv
"""
import csv
import pathlib
from datetime import date

from scripts.common import owner_connect

OUT = pathlib.Path("/srv/data")


def main() -> None:
    with owner_connect() as conn:
        rows = conn.execute(
            """SELECT c.number AS "Договор", s.surname || ' ' || s.first_name || ' ' || s.patronymic AS "ФИО",
                      s.phone AS "Телефон", t.code AS "Тариф", c.status AS "Статус",
                      round(b.balance_kop / 100.0, 2) AS "Баланс, руб", b.operations AS "Операций"
               FROM contracts c JOIN subscribers s ON s.id = c.subscriber_id
               JOIN tariffs t ON t.id = c.tariff_id JOIN v_balance b ON b.contract_id = c.id
               ORDER BY s.surname, s.first_name""").fetchall()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"export-{date.today():%Y-%m-%d}.csv"
    # utf-8-sig и «;» — чтобы русский Excel открыл файл без кракозябр и по столбцам
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["Договор"], delimiter=";")
        w.writeheader()
        for r in rows:
            r["Баланс, руб"] = str(r["Баланс, руб"]).replace(".", ",")
            w.writerow(r)
    print(f"Выгружено строк: {len(rows)} → data/{path.name}")


if __name__ == "__main__":
    main()
