# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: тесты рабочего места оператора]
import pytest

from app import security
from app.db import pool

H = {"X-ASVT": "1"}


@pytest.fixture(scope="module")
def staff(client):
    with pool.connection() as conn:
        row = conn.execute("SELECT id FROM staff WHERE role = 'admin' AND active ORDER BY id LIMIT 1").fetchone()
    token = security.create_session({"contract_id": None, "staff_id": row["id"], "role": "admin", "name": "T"})
    yield {"Authorization": f"Bearer {token}", **H}
    security.drop_session(token)


@pytest.fixture(scope="module")
def contract_id(client):
    with pool.connection() as conn:
        return conn.execute("SELECT id FROM contracts ORDER BY id LIMIT 1").fetchone()["id"]


def test_stats_has_numbers(client, staff):
    data = client.get("/api/admin/stats", headers=staff).json()
    assert data["subscribers"] >= 1 and "debtors" in data


def test_subscribers_search_and_debtors(client, staff):
    assert len(client.get("/api/admin/subscribers", headers=staff).json()) <= 50
    assert isinstance(client.get("/api/admin/subscribers", params={"debtors": "true"}, headers=staff).json(), list)
    assert client.get("/api/admin/subscribers", params={"q": "%"}, headers=staff).json() == []   # «%» не находит всех подряд


def test_contract_card_and_404(client, staff, contract_id):
    card = client.get(f"/api/admin/contracts/{contract_id}", headers=staff).json()
    assert "balance_kop" in card and "operations" in card
    assert client.get("/api/admin/contracts/99999999", headers=staff).status_code == 404


def test_operation_rules_enforced_by_database(client, staff, contract_id):
    from app import security
    from app.db import pool
    with pool.connection() as conn:
        root = conn.execute("SELECT id, full_name FROM staff WHERE role = 'root' AND active").fetchone()
    tok = security.create_session({"contract_id": None, "staff_id": root["id"], "role": "root", "name": root["full_name"]})
    staff = {"Authorization": f"Bearer {tok}", "X-ASVT": "1"}                   # операции с балансом — только у root
    url = f"/api/admin/contracts/{contract_id}/operations"
    zero = client.post(url, json={"kind": "correction", "amount_kop": 0, "comment": "ноль"}, headers=staff)
    assert zero.status_code == 422
    wrong_sign = client.post(url, json={"kind": "payment", "amount_kop": -100, "comment": "минус платёж"}, headers=staff)
    assert wrong_sign.status_code == 422   # CHECK в базе: платёж только со знаком плюс


def test_answering_unknown_request_is_404(client, staff):
    r = client.post("/api/admin/requests/99999999", json={"status": "done", "answer": "ок"}, headers=staff)
    assert r.status_code == 404


def test_audit_is_admin_only_and_readable(client, staff):
    assert isinstance(client.get("/api/admin/audit", headers=staff).json(), list)
    assert client.get("/api/admin/audit", headers=H).status_code == 401


def test_csv_upload_rejects_garbage(client, staff):
    r = client.post("/api/admin/csv", content="это не csv".encode(), headers={**staff, "Content-Type": "text/csv"})
    assert r.status_code == 422


def test_search_by_surname_any_case(client, staff):
    """Регистр букв не важен: «морозов», «Морозов» и «МОРОЗОВ» находят одного и того же человека."""
    with pool.connection() as conn:
        surname = conn.execute("SELECT surname FROM subscribers WHERE surname ~ '^[А-Я]' LIMIT 1").fetchone()["surname"]
    found = [len(client.get("/api/admin/subscribers", params={"q": q}, headers=staff).json())
             for q in (surname, surname.lower(), surname.upper(), surname[:3].lower())]
    assert all(n >= 1 for n in found), found


def test_audit_filters(client, staff):
    rows = client.get("/api/admin/audit", params={"action": "card_view"}, headers=staff).json()
    assert all(r["action"] == "card_view" for r in rows) and len(rows) <= 100
    assert client.get("/api/admin/audit", params={"action": "no_such_action"}, headers=staff).json() == []
    assert client.get("/api/admin/audit", params={"offset": 100}, headers=staff).status_code == 200
