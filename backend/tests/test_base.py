# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL]
"""Автотесты. Проверяют главные обещания базы и API, а не «что-то работает».

  docker compose run --rm tools pytest -q

Тесты ничего не портят: всё, что они меняют, откатывается (rollback).
"""
import os

import psycopg
import pytest

from app.db import conninfo
from scripts.common import owner_connect


@pytest.fixture
def owner():
    conn = owner_connect()
    yield conn
    conn.rollback()
    conn.close()


@pytest.fixture
def app_conn():
    """Подключение под ролью сайта — проверяем, что ей НЕЛЬЗЯ лишнего."""
    conn = psycopg.connect(conninfo("APP_USER", "APP_PASSWORD"))
    yield conn
    conn.rollback()
    conn.close()


def test_balance_is_sum_of_operations(owner):
    # Для каждого договора баланс = сумма операций (VIEW считает то же, что и «руками»)
    bad = owner.execute(
        """SELECT b.contract_id FROM v_balance b
           WHERE b.balance_kop <> (SELECT COALESCE(sum(amount_kop), 0) FROM operations o
                                   WHERE o.contract_id = b.contract_id)""").fetchall()
    assert bad == []


def test_running_balance_ends_with_balance(owner):
    # Последняя строка «бегущего» баланса равна итоговому балансу
    bad = owner.execute(
        """SELECT b.contract_id FROM v_balance b
           JOIN LATERAL (SELECT balance_after_kop FROM v_ledger l WHERE l.contract_id = b.contract_id
                         ORDER BY happened_at DESC, id DESC LIMIT 1) last ON true
           WHERE last.balance_after_kop <> b.balance_kop""").fetchall()
    assert bad == []


def test_operation_cannot_be_changed(owner):
    with pytest.raises(psycopg.errors.RaiseException, match="нельзя менять"):
        owner.execute("UPDATE operations SET amount_kop = amount_kop + 1 WHERE id = (SELECT min(id) FROM operations)")


def test_operation_cannot_be_deleted(owner):
    with pytest.raises(psycopg.errors.RaiseException, match="нельзя менять"):
        owner.execute("DELETE FROM operations WHERE id = (SELECT min(id) FROM operations)")


def test_payment_must_be_positive(owner):
    with pytest.raises(psycopg.errors.CheckViolation):
        owner.execute("""INSERT INTO operations (contract_id, kind, amount_kop, title)
                         VALUES ((SELECT min(id) FROM contracts), 'payment', -100, 'тест')""")


def test_bad_passport_rejected(owner):
    sub = owner.execute("SELECT min(id) AS id FROM subscribers").fetchone()["id"]
    with pytest.raises(psycopg.errors.CheckViolation, match="4 цифры"):
        owner.execute("SELECT passport_put(%s, '12A4', '123456', 'тест', '2020-01-01', '000-000', %s)",
                      (sub, os.environ["PASSPORT_KEY"]))


def test_passport_is_encrypted(owner):
    # В таблице — байты, а не цифры: без ключа паспорт не прочитать
    row = owner.execute("SELECT series_enc FROM passports LIMIT 1").fetchone()
    assert not bytes(row["series_enc"]).isdigit()


def test_app_role_cannot_read_passports(app_conn):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app_conn.execute("SELECT * FROM passports")


def test_app_role_cannot_delete_money(app_conn):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        app_conn.execute("DELETE FROM operations")


def test_contract_number_is_six_digits(owner):
    with pytest.raises(psycopg.errors.CheckViolation):
        owner.execute("""INSERT INTO contracts (number, subscriber_id, service_address, tariff_id, signed_at)
                         VALUES ('12345', (SELECT min(id) FROM subscribers), 'тест',
                                 (SELECT min(id) FROM tariffs), current_date)""")


def test_faq_search_in_russian(owner):
    rows = owner.execute("""SELECT question FROM faq
                            WHERE search @@ websearch_to_tsquery('russian', 'не работает интернет')""").fetchall()
    assert any("интернет" in r["question"].lower() for r in rows)


# ── API ───────────────────────────────────────────────────────────────────
def test_cabinet_requires_login(client):
    assert client.get("/api/cabinet").status_code == 401


def test_post_without_header_rejected(client):
    assert client.post("/api/login", json={"login": "x", "password": "y"}).status_code == 403


def test_faq_fallback_any_word(client):
    # Не все слова есть в одном ответе — запасной поиск «хотя бы одно слово» должен сработать
    r = client.get("/api/faq", params={"q": "как заплатить за интернет"})
    assert r.status_code == 200 and len(r.json()) > 0


def test_wrong_password(client):
    r = client.post("/api/login", json={"login": "000000", "password": "нет"}, headers={"X-ASVT": "1"})
    assert r.status_code == 401
