# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL]
"""Самостоятельная регистрация (миграция 003): человек + договор + пароль, вход по почте или номеру."""
import uuid

import pytest

from scripts.common import owner_connect

H = {"X-ASVT": "1"}


@pytest.fixture()
def fresh_email():
    email = f"autotest.{uuid.uuid4().hex[:8]}@example.com"
    yield email
    with owner_connect(autocommit=True) as conn:   # убираем за собой: тестовый человек не остаётся в базе
        conn.execute("""DELETE FROM sessions WHERE contract_id IN
                        (SELECT c.id FROM contracts c JOIN subscribers s ON s.id = c.subscriber_id WHERE s.email = %s)""", (email,))
        conn.execute("""DELETE FROM contracts WHERE subscriber_id IN (SELECT id FROM subscribers WHERE email = %s)""", (email,))
        conn.execute("DELETE FROM subscribers WHERE email = %s", (email,))


def test_register_then_login_by_email_and_number(client, fresh_email):
    r = client.post("/api/register", headers=H, json={"name": "Авто Тестов", "email": fresh_email, "password": "Proverka-2026"})
    assert r.status_code == 200, r.text
    number = r.json()["contract"]
    assert len(number) == 6 and number.isdigit()
    assert client.get("/api/me").json()["contract"] == number          # сразу вошли
    client.post("/api/logout", headers=H)
    by_mail = client.post("/api/login", headers=H, json={"login": fresh_email.upper(), "password": "Proverka-2026"})
    assert by_mail.status_code == 200                                   # регистр почты не важен
    client.post("/api/logout", headers=H)
    by_num = client.post("/api/login", headers=H, json={"login": number, "password": "Proverka-2026"})
    assert by_num.status_code == 200
    card = client.get("/api/cabinet").json()
    assert card["balance_kop"] == 0 and card["birth_date"] is None and card["status"] == "new" and card["tariff_code"] is None
    client.post("/api/logout", headers=H)


def test_duplicate_email_rejected(client, fresh_email):
    body = {"name": "Авто Тестов", "email": fresh_email, "password": "Proverka-2026"}
    assert client.post("/api/register", headers=H, json=body).status_code == 200
    again = client.post("/api/register", headers=H, json={**body, "email": fresh_email.upper()})
    assert again.status_code == 409
    client.post("/api/logout", headers=H)


@pytest.mark.parametrize("bad", [
    {"name": "А", "email": "a@example.com", "password": "Proverka-2026"},
    {"name": "Авто", "email": "not-an-email", "password": "Proverka-2026"},
    {"name": "Авто", "email": "ok@example.com", "password": "short"},
    {"name": "Авто", "email": "ok@example.com", "password": "Proverka-2026", "phone": "89001112233"},
])
def test_bad_input_rejected(client, bad):
    assert client.post("/api/register", headers=H, json=bad).status_code == 422


def test_wrong_password_by_email(client, fresh_email):
    client.post("/api/register", headers=H, json={"name": "Авто Тестов", "email": fresh_email, "password": "Proverka-2026"})
    client.post("/api/logout", headers=H)
    assert client.post("/api/login", headers=H, json={"login": fresh_email, "password": "wrong-password"}).status_code == 401
    assert client.post("/api/login", headers=H, json={"login": "nobody@example.com", "password": "x"}).status_code == 401
