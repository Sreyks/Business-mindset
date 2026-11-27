# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: тесты «договора» API]
"""Проверяем снаружи, как это увидит браузер: адреса на месте, чужих не пускает, заголовки безопасности стоят."""
import pytest

from app import security
from app.db import pool

H = {"X-ASVT": "1"}


@pytest.fixture(scope="module")
def sub(client):
    with pool.connection() as conn:
        cid = conn.execute("SELECT id FROM contracts WHERE status = 'active' ORDER BY id LIMIT 1").fetchone()["id"]
    token = security.create_session({"contract_id": cid, "staff_id": None, "role": "subscriber", "name": "T"})
    yield {"Authorization": f"Bearer {token}", **H}
    security.drop_session(token)


def test_all_expected_routes_exist(client):
    paths = set(client.get("/api/openapi.json").json()["paths"])
    for p in ["/api/login", "/api/register", "/api/me", "/api/cabinet", "/api/cabinet/topup", "/api/tariffs",
              "/api/admin/stats", "/api/admin/csv", "/api/health", "/api/ready", "/api/metrics"]:
        assert p in paths, p


def test_private_routes_need_login(client):
    for url in ["/api/cabinet", "/api/cabinet/operations", "/api/admin/stats", "/api/admin/audit"]:
        assert client.get(url).status_code == 401, url


def test_subscriber_cannot_open_admin(client, sub):
    assert client.get("/api/admin/stats", headers=sub).status_code == 403


def test_post_without_csrf_header_is_rejected(client, sub):
    bad = {k: v for k, v in sub.items() if k != "X-ASVT"}
    assert client.post("/api/cabinet/topup", json={"amount_rub": 100}, headers=bad).status_code == 403


def test_security_headers_present(client):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"


def test_topup_sandbox_is_marked(client, sub):
    r = client.post("/api/cabinet/topup", json={"amount_rub": 10}, headers=sub)
    assert r.status_code == 200 and r.json()["sandbox"] is True


def test_topup_rejects_bad_amounts(client, sub):
    for amount in (0, 9, 10001, -5):
        assert client.post("/api/cabinet/topup", json={"amount_rub": amount}, headers=sub).status_code == 422


def test_topup_closed_when_payments_off(client, sub, monkeypatch):
    from app.routers import cabinet
    monkeypatch.setattr(cabinet, "PAYMENT_MODE", "off")
    assert client.post("/api/cabinet/topup", json={"amount_rub": 100}, headers=sub).status_code == 403


def test_wrong_password_is_401_not_500(client):
    r = client.post("/api/login", json={"login": "123456", "password": "nope"}, headers=H)
    assert r.status_code in (401, 429)


def test_sql_injection_in_search_is_harmless(client):
    r = client.get("/api/faq", params={"q": "'; DROP TABLE faq; --"})
    assert r.status_code == 200
    assert client.get("/api/faq").status_code == 200
