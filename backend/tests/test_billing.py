# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: тест биллинга]
"""Списание абонплаты: работает и не списывает дважды (идемпотентность). Данные откатываются — база после теста прежняя."""
from datetime import date

from app import billing
from app.db import pool


def test_charge_title_matches_seed_format():
    assert billing.charge_title("Абонентская плата «X»", date(2026, 11, 1)) == "Абонентская плата «X» за ноябрь 2026"


def test_second_run_charges_nothing(client):
    month = date.today().replace(day=1)
    with pool.connection() as conn:
        billing.charge_month(conn, month)
        before = conn.execute("SELECT count(*) AS n FROM operations WHERE kind = 'charge'").fetchone()["n"]
        again = billing.charge_month(conn, month)
        after = conn.execute("SELECT count(*) AS n FROM operations WHERE kind = 'charge'").fetchone()["n"]
        conn.rollback()   # ничего не оставляем в базе
    assert again == 0 and before == after
