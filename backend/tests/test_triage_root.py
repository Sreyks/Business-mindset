# [(2) ЭТАП 2 Advanced — светофор срочности, роль «Разработчик системы», живая лента]
"""Проверяем: правила светофора, что у разработчика все права, смену уровня и ленту новых заявок для сотрудников."""
import pytest

from app import security, triage
from app.db import pool
from app.routers import live
from scripts.common import owner_connect

H = {"X-ASVT": "1"}


@pytest.mark.parametrize("kind,text,level", [
    ("question", "Из розетки дым и искры, помогите!", "red"),
    ("question", "С меня два раза списали деньги", "red"),
    ("question", "Пропал интернет с утра", "orange"),
    ("master", "Хочу подключить ещё одну комнату", "orange"),
    ("callback", "", "orange"),
    ("question", "Подскажите, как сменить тариф?", "green"),
    ("question", "Что-то странное!!!", "orange"),
])
def test_classify_levels(kind, text, level):
    assert triage.classify(kind, text)[0] == level


def test_classify_ё_and_sla():
    assert triage.classify("question", "Задымление в щитке")[0] == "red"
    assert triage.SLA_MINUTES["red"] < triage.SLA_MINUTES["orange"] < triage.SLA_MINUTES["green"]


def _staff_headers(role):
    with pool.connection() as conn:
        row = conn.execute("SELECT id FROM staff WHERE role = %s AND active ORDER BY id LIMIT 1", (role,)).fetchone()
    if not row:
        pytest.skip(f"в базе нет сотрудника с ролью {role} (запустите seed_fake.py)")
    token = security.create_session({"contract_id": None, "staff_id": row["id"], "role": role, "name": "T"})
    return token, {"Authorization": f"Bearer {token}", **H}


def test_root_has_every_permission(client):
    token, h = _staff_headers("root")
    try:
        me = client.get("/api/admin/me", headers=h).json()
        allp = {p["code"] for p in client.get("/api/admin/roles", headers=h).json()["permissions"]}
        assert me["role"] == "root" and me["rank"] == 200
        assert allp and allp <= set(me["permissions"])
        roles = {r["code"]: r["rank"] for r in client.get("/api/admin/roles", headers=h).json()["roles"]}
        assert roles["root"] > roles["owner"] > roles["admin"]
    finally:
        security.drop_session(token)


def test_only_one_root():
    with pool.connection() as conn:
        n = conn.execute("SELECT count(*) AS n FROM staff WHERE role = 'root'").fetchone()["n"]
    assert n <= 1


def test_priority_change_and_live_feed(client):
    """Абонент вводит срочную заявку → она попадает в ленту сотрудника с красным уровнем → сотрудник меняет уровень."""
    with pool.connection() as conn:
        row = conn.execute("SELECT c.id, c.number FROM contracts c ORDER BY c.id LIMIT 1").fetchone()
        req0, inq0 = live.cursors()
    from app import cache  # noqa: F401  (проверка, что модуль грузится без Redis)
    token_sub = security.create_session({"contract_id": row["id"], "staff_id": None, "role": "subscriber", "name": "T"})
    sub_h = {"Authorization": f"Bearer {token_sub}", **H}
    tok_op, op_h = _staff_headers("operator")
    rid = None
    try:
        r = client.post("/api/cabinet/requests", headers=sub_h, json={"kind": "question", "body": "ТЕСТ-ЛЕНТЫ из розетки дым и искры"})
        assert r.status_code == 200, r.text
        events, _, _ = live.fetch_new(req0, inq0, True, False)
        mine = [e for e in events if "ТЕСТ-ЛЕНТЫ" in e["text"]]
        assert mine and mine[0]["priority"] == "red" and mine[0]["due_at"] is not None
        rid = mine[0]["id"]
        # без права разбирать заявки событий нет
        assert live.fetch_new(req0, inq0, False, False)[0] == []
        # сотрудник меняет уровень; плохое значение отклоняется
        assert client.post(f"/api/admin/requests/{rid}/priority", headers=op_h, json={"priority": "green"}).status_code == 200
        assert client.post(f"/api/admin/requests/{rid}/priority", headers=op_h, json={"priority": "purple"}).status_code in (400, 422)
        with pool.connection() as conn:
            assert conn.execute("SELECT priority FROM requests WHERE id = %s", (rid,)).fetchone()["priority"] == "green"
        assert live.counts(True, False)["requests"]["green"] >= 1
    finally:
        security.drop_session(token_sub)
        security.drop_session(tok_op)
        with owner_connect(autocommit=True) as conn:
            conn.execute("DELETE FROM audit_log WHERE details LIKE %s", (f"заявка {rid}%",)) if rid else None
            conn.execute("DELETE FROM requests WHERE body LIKE '%ТЕСТ-ЛЕНТЫ%'")


def test_stream_requires_staff(client):
    assert client.get("/api/admin/stream", headers=H).status_code in (401, 403)


# ── новый абонент: сначала тариф, потом почта и личность ────────────────────────────────
def test_new_subscriber_buys_only_after_email_and_identity(client):
    import uuid
    email = f"onb.{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/register", headers=H, json={"name": "Новый Покупатель", "email": email, "password": "Proverka-2026"})
    assert r.status_code == 200, r.text
    try:
        card = client.get("/api/cabinet", headers=H).json()
        assert card["status"] == "new" and card["tariff_code"] is None and card["balance_kop"] == 0   # ни тарифа, ни долга
        buy = lambda: client.post("/api/cabinet/purchase", headers=H, json={"tariff_code": "INET300"})   # noqa: E731
        assert buy().json()["detail"] == "need_email"
        code = client.post("/api/cabinet/email/send", headers=H).json()["code"]
        assert client.post("/api/cabinet/email/confirm", headers=H, json={"code": "000000" if code != "000000" else "111111"}).status_code == 400
        assert client.post("/api/cabinet/email/confirm", headers=H, json={"code": code}).json()["email_verified"] is True
        assert buy().json()["detail"] == "need_identity"
        assert client.post("/api/cabinet/identity", headers=H, json={"method": "sber"}).status_code == 200
        assert buy().status_code == 200
        card = client.get("/api/cabinet", headers=H).json()
        assert card["status"] == "active" and card["tariff_code"] == "INET300"
        assert buy().status_code == 409                       # второй раз «первый тариф» не купить
    finally:
        client.post("/api/logout", headers=H)
        with owner_connect(autocommit=True) as conn:
            cid = [r["id"] for r in conn.execute("SELECT c.id FROM contracts c JOIN subscribers s ON s.id = c.subscriber_id WHERE lower(s.email) = lower(%s)", (email,)).fetchall()]
            for t in ("sessions", "requests", "notifications", "audit_log", "contract_services", "subscriber_accounts", "email_codes", "operations"):
                conn.execute(f"DELETE FROM {t} WHERE contract_id = ANY(%s)", (cid,))
            conn.execute("DELETE FROM contracts WHERE id = ANY(%s)", (cid,))
            conn.execute("DELETE FROM subscribers WHERE lower(email) = lower(%s)", (email,))
