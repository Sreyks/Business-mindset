# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: обращения гостей]
"""Форма «Оставить заявку» на сайте: гость без входа → таблица inquiries → оператор в админке."""
import pytest

from app import security
from app.db import pool
from scripts.common import owner_connect

H = {"X-ASVT": "1"}
GOOD = {"kind": "connect", "name": "Тест Гость", "phone": "+7 000 123-45-67", "body": "Хочу подключить тариф «Дом 300»."}


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    """Лимит «5 обращений в час» живёт в Redis; для тестов его отключаем, отдельно проверяем ниже."""
    from app.routers import inquiries
    monkeypatch.setattr(inquiries.cache, "allow", lambda *a, **k: True)


@pytest.fixture(scope="module")
def staff(client):
    with pool.connection() as conn:
        row = conn.execute("SELECT id FROM staff WHERE role = 'operator' AND active ORDER BY id LIMIT 1").fetchone()
    token = security.create_session({"contract_id": None, "staff_id": row["id"], "role": "operator", "name": "T"})
    yield {"Authorization": f"Bearer {token}", **H}
    security.drop_session(token)


@pytest.fixture()
def made():
    ids = []
    yield ids
    with owner_connect(autocommit=True) as conn:      # сайт удалять не умеет (нет права DELETE) — убираем от имени владельца
        conn.execute("DELETE FROM inquiries WHERE id = ANY(%s)", (ids,))
        conn.execute("DELETE FROM audit_log WHERE action = 'inquiry_answer' AND details LIKE ANY(%s)", ([f"обращение {i} %" for i in ids],))


def test_guest_can_send_without_login(client, made):
    r = client.post("/api/inquiries", headers=H, json=GOOD)
    assert r.status_code == 200, r.text
    made.append(r.json()["id"])
    with pool.connection() as conn:
        row = conn.execute("SELECT phone, status FROM inquiries WHERE id = %s", (made[0],)).fetchone()
    assert row["phone"] == "+70001234567" and row["status"] == "new"   # телефон приведён к цифрам


def test_requires_csrf_header(client):
    assert client.post("/api/inquiries", json=GOOD).status_code == 403


def test_needs_a_way_to_reply(client):
    bad = {**GOOD}
    bad.pop("phone")
    assert client.post("/api/inquiries", headers=H, json=bad).status_code == 422
    assert client.post("/api/inquiries", headers=H, json={**GOOD, "phone": "123"}).status_code == 422
    assert client.post("/api/inquiries", headers=H, json={**GOOD, "kind": "hack"}).status_code == 422
    assert client.post("/api/inquiries", headers=H, json={**GOOD, "phone": None, "email": "не-почта"}).status_code == 422


def test_status_check_hides_the_text(client, made):
    made.append(client.post("/api/inquiries", headers=H, json=GOOD).json()["id"])
    url = f"/api/inquiries/{made[0]}/status"
    r = client.get(url, params={"contact": "4567"})                      # последние 4 цифры телефона из GOOD
    assert r.status_code == 200 and set(r.json()) == {"id", "status", "created_at"}   # ни текста, ни телефона
    assert client.get(url).status_code == 404                           # без контакта — нельзя (иначе номера подряд можно перебрать)
    assert client.get(url, params={"contact": "0000"}).status_code == 404
    assert client.get("/api/inquiries/999999999/status", params={"contact": "4567"}).status_code == 404


def test_staff_sees_and_answers(client, staff, made):
    made.append(client.post("/api/inquiries", headers=H, json=GOOD).json()["id"])
    assert client.get("/api/admin/inquiries").status_code in (401, 403)           # без входа — нельзя
    rows = client.get("/api/admin/inquiries", headers=staff).json()
    assert any(x["id"] == made[0] for x in rows)
    ok = client.post(f"/api/admin/inquiries/{made[0]}", headers=staff, json={"status": "done", "answer": "Перезвонили, договорились."})
    assert ok.status_code == 200
    assert client.get(f"/api/inquiries/{made[0]}/status", params={"contact": "+7 000 123-45-67"}).json()["status"] == "done"
    closed = client.get("/api/admin/inquiries", params={"status": "closed"}, headers=staff).json()
    assert any(x["id"] == made[0] for x in closed)
    assert client.post("/api/admin/inquiries/999999999", headers=staff, json={"status": "done", "answer": "ok"}).status_code == 404


def test_rate_limit_answers_429(client, monkeypatch):
    from app.routers import inquiries
    monkeypatch.setattr(inquiries.cache, "allow", lambda *a, **k: False)
    assert client.post("/api/inquiries", headers=H, json=GOOD).status_code == 429
