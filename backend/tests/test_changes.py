# [(2) ЭТАП 2 Advanced — очередь изменений и замок на баланс]
"""Тариф, услуги и статус не меняются мгновенно (на сайте — через 5 минут), а баланс меняет только root."""
import pytest

from app import changes, security
from app.db import pool
from scripts.common import owner_connect

H = {"X-ASVT": "1"}


def session(role=None, login=None):
    with pool.connection() as conn:
        row = conn.execute("SELECT id, role, full_name FROM staff WHERE active AND (role = %s OR login = %s) ORDER BY id LIMIT 1", (role, login)).fetchone()
    tok = security.create_session({"contract_id": None, "staff_id": row["id"], "role": row["role"], "name": row["full_name"]})
    return tok, {"Authorization": f"Bearer {tok}", **H}


@pytest.fixture()
def delayed(monkeypatch):
    monkeypatch.setattr(changes, "DELAY", 300)      # как на настоящем сайте: 5 минут
    with pool.connection() as conn:
        c = conn.execute("SELECT id, tariff_id FROM contracts WHERE status = 'active' ORDER BY id LIMIT 1").fetchone()
    yield c
    with owner_connect(autocommit=True) as conn:
        conn.execute("DELETE FROM pending_changes WHERE contract_id = %s", (c["id"],))
        conn.execute("UPDATE contracts SET tariff_id = %s, status = 'active' WHERE id = %s", (c["tariff_id"], c["id"]))


def tariff_of(c):
    with pool.connection() as conn:
        return conn.execute("SELECT tariff_id FROM contracts WHERE id = %s", (c["id"],)).fetchone()["tariff_id"]


def time_passes(c):
    with owner_connect(autocommit=True) as conn:        # «прошло 5 минут»
        conn.execute("UPDATE pending_changes SET apply_at = now() - interval '1 second' WHERE contract_id = %s", (c["id"],))


def test_tariff_waits_then_applies(client, delayed):
    tok, op = session(login="operator1")
    try:
        with pool.connection() as conn:
            t = conn.execute("SELECT code, id FROM tariffs WHERE active AND id <> %s ORDER BY id LIMIT 1", (delayed["tariff_id"],)).fetchone()
        r = client.post(f"/api/admin/contracts/{delayed['id']}/tariff", headers=op, json={"tariff_code": t["code"]})
        assert r.status_code == 200 and r.json()["pending"] is True
        assert tariff_of(delayed) == delayed["tariff_id"]                             # пока ничего не изменилось
        lst = client.get("/api/admin/changes", headers=op).json()
        assert any(c["contract_id"] == delayed["id"] and "тариф" in c["summary"].lower() for c in lst)
        card = client.get(f"/api/admin/contracts/{delayed['id']}", headers=op).json()
        assert len(card["pending_changes"]) == 1
        again = client.post(f"/api/admin/contracts/{delayed['id']}/tariff", headers=op, json={"tariff_code": t["code"]})
        assert again.status_code == 409                                               # дубль в очередь не попадёт
        changes.apply_due()
        assert tariff_of(delayed) == delayed["tariff_id"]                             # время ещё не вышло
        time_passes(delayed)
        assert changes.apply_due() >= 1
        assert tariff_of(delayed) == t["id"]
    finally:
        security.drop_session(tok)


def test_cancel_before_apply(client, delayed):
    tok, op = session(login="operator1")
    tok2, other = session(login="operator2")
    try:
        assert client.post(f"/api/admin/contracts/{delayed['id']}/status", headers=op, json={"status": "paused"}).json()["pending"] is True
        cid = [c for c in client.get("/api/admin/changes", headers=op).json() if c["contract_id"] == delayed["id"]][0]["id"]
        assert client.post(f"/api/admin/changes/{cid}/cancel", headers=other).status_code == 403    # чужое изменение отменить нельзя
        assert client.post(f"/api/admin/changes/{cid}/cancel", headers=op).status_code == 200
        time_passes(delayed)
        changes.apply_due()
        with pool.connection() as conn:
            assert conn.execute("SELECT status FROM contracts WHERE id = %s", (delayed["id"],)).fetchone()["status"] == "active"
    finally:
        security.drop_session(tok)
        security.drop_session(tok2)


def test_balance_only_root_three_locks(client, delayed):
    cid = delayed["id"]
    body = {"kind": "payment", "amount_kop": 100, "comment": "тест замка"}
    for role in ("admin", "owner", "billing"):
        tok, h = session(role=role)
        try:
            assert client.post(f"/api/admin/contracts/{cid}/operations", headers=h, json=body).status_code == 403, role      # замки 1 и 2: права и код
        finally:
            security.drop_session(tok)
    with pool.connection() as conn:                                                                                        # замок 3: триггер базы
        admin_id = conn.execute("SELECT id FROM staff WHERE role = 'admin' AND active LIMIT 1").fetchone()["id"]
        with pytest.raises(Exception) as e:
            conn.execute("INSERT INTO operations (contract_id, kind, amount_kop, title, staff_id, comment) VALUES (%s, 'payment', 100, 'x', %s, 'x')", (cid, admin_id))
        assert "Баланс" in str(e.value)
    tok, own = session(role="root")
    try:
        assert client.post("/api/admin/roles/billing/permissions", headers=own, json={"permissions": ["operations.add"]}).status_code == 403
    finally:
        security.drop_session(tok)
