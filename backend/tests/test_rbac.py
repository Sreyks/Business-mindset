# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: роли и права сотрудников]
"""Проверяем «кто что может»: каждая роль делает своё и получает 403 на чужое, иерархия рангов, сброс пароля по паспорту."""
import os
import uuid

import pytest

from app import security
from app.db import pool
from scripts.common import owner_connect

H = {"X-ASVT": "1"}


def headers_for(role: str):
    with pool.connection() as conn:
        row = conn.execute("SELECT id FROM staff WHERE role = %s AND active ORDER BY id LIMIT 1", (role,)).fetchone()
    token = security.create_session({"contract_id": None, "staff_id": row["id"], "role": role, "name": "T"})
    return token, {"Authorization": f"Bearer {token}", **H}


@pytest.fixture(scope="module")
def who():
    tokens, out = [], {}
    for role in ("owner", "admin", "dev", "billing", "operator", "sales", "tech"):
        t, h = headers_for(role)
        tokens.append(t)
        out[role] = h
    yield out
    for t in tokens:
        security.drop_session(t)


@pytest.fixture()
def person(client):
    """Новый абонент для опытов, чтобы не портить 100 «настоящих». Убираем за собой."""
    email = f"rbac.{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/register", headers=H, json={"name": "Права Тестов", "email": email, "password": "Proverka-2026"})
    assert r.status_code == 200, r.text
    client.post("/api/logout", headers=H)
    with owner_connect(autocommit=True) as conn:   # «купил первый тариф»: в тестах пропускаем почту и личность
        conn.execute("UPDATE contracts SET tariff_id = (SELECT id FROM tariffs WHERE active ORDER BY price_kop LIMIT 1), status = 'active' WHERE subscriber_id IN (SELECT id FROM subscribers WHERE email = %s)", (email,))
    with pool.connection() as conn:
        cid = conn.execute("SELECT c.id FROM contracts c JOIN subscribers s ON s.id = c.subscriber_id WHERE s.email = %s", (email,)).fetchone()["id"]
    yield cid
    with owner_connect(autocommit=True) as conn:
        for t in ("sessions", "requests", "notifications", "audit_log", "contract_services", "subscriber_accounts"):
            conn.execute(f"DELETE FROM {t} WHERE contract_id = %s", (cid,))
        conn.execute("DELETE FROM contracts WHERE id = %s", (cid,))
        conn.execute("DELETE FROM subscribers WHERE lower(email) = lower(%s)", (email,))


def test_roles_catalog(client, who):
    data = client.get("/api/admin/roles", headers=who["dev"]).json()          # у разработчика есть staff.view
    codes = [r["code"] for r in data["roles"]]
    assert codes[:2] == ["root", "owner"] and {"admin", "billing", "operator", "sales", "tech", "dev"} <= set(codes)
    assert len(data["permissions"]) >= 15
    owner = next(r for r in data["roles"] if r["code"] == "owner")
    assert len(owner["permissions"]) == len(data["permissions"]) - 2           # Глава — все права, кроме двух «денежных»: баланс меняет только root
    assert "operations.add" not in owner["permissions"]
    root = next(r for r in data["roles"] if r["code"] == "root")
    assert "operations.add" in root["permissions"] and "operations.refund" in root["permissions"]


def test_me_lists_permissions(client, who):
    me = client.get("/api/admin/me", headers=who["billing"]).json()
    assert me["role"] == "billing" and "operations.refund" not in me["permissions"] and "tariff.change" not in me["permissions"]


def test_subscriber_is_not_staff(client):
    assert client.get("/api/admin/me").status_code == 401


def test_tech_does_not_see_contacts_or_money(client, who, person):
    card = client.get(f"/api/admin/contracts/{person}", headers=who["tech"]).json()
    assert card["phone"] is None and card["email"] is None and card["operations"] == []
    op = client.get(f"/api/admin/contracts/{person}", headers=who["operator"]).json()
    assert op["email"]                                                          # колл-центр контакты видит
    assert client.get("/api/admin/audit", headers=who["tech"]).status_code == 403


def test_money_rules(client, who, person):
    body = {"kind": "refund", "amount_kop": -100, "comment": "тест"}
    assert client.post(f"/api/admin/contracts/{person}/operations", headers=who["operator"], json={**body, "kind": "payment", "amount_kop": 100}).status_code == 403
    # баланс меняет ТОЛЬКО root: у биллинга, администратора и Главы права на операции нет
    zero = {"kind": "payment", "amount_kop": 0, "comment": "тест права"}
    for role in ("billing", "tech", "admin", "owner"):
        if role in who:
            assert client.post(f"/api/admin/contracts/{person}/operations", headers=who[role], json=zero).status_code == 403, role
    assert client.get("/api/admin/stats", headers=who["billing"]).status_code == 200
    assert client.post("/api/admin/csv?filename=x.csv", headers=who["operator"], content="contract;date;amount_rub\n").status_code == 403


def test_tariff_change_by_operator(client, who, person):
    url = f"/api/admin/contracts/{person}/tariff"
    assert client.post(url, headers=who["billing"], json={"tariff_code": "INET500"}).status_code == 403   # биллингу тарифы не доверены
    ok = client.post(url, headers=who["operator"], json={"tariff_code": "INET500", "comment": "по просьбе абонента"})
    assert ok.status_code == 200, ok.text
    assert client.post(url, headers=who["operator"], json={"tariff_code": "INET500"}).status_code == 409   # уже этот тариф
    assert client.post(url, headers=who["operator"], json={"tariff_code": "INET50"}).status_code == 422    # архивный
    assert client.post(url, headers=who["operator"], json={"tariff_code": "NOPE99"}).status_code == 422
    with pool.connection() as conn:
        assert conn.execute("SELECT t.code FROM contracts c JOIN tariffs t ON t.id = c.tariff_id WHERE c.id = %s", (person,)).fetchone()["code"] == "INET500"
        assert conn.execute("SELECT count(*) AS n FROM notifications WHERE contract_id = %s AND title = 'Тариф изменён'", (person,)).fetchone()["n"] == 1
        assert conn.execute("SELECT count(*) AS n FROM audit_log WHERE contract_id = %s AND action = 'tariff_change'", (person,)).fetchone()["n"] == 1


def test_services_and_status(client, who, person):
    sv = f"/api/admin/contracts/{person}/services"
    assert client.post(sv, headers=who["tech"], json={"code": "TV_BASE", "on": True}).status_code == 200
    card = client.get(f"/api/admin/contracts/{person}", headers=who["operator"]).json()
    assert [s["code"] for s in card["services"]] == ["TV_BASE"]
    assert client.post(sv, headers=who["tech"], json={"code": "TV_BASE", "on": False}).status_code == 200
    assert client.post(sv, headers=who["dev"], json={"code": "TV_BASE", "on": True}).status_code == 403       # разработчик договоры не правит
    st = f"/api/admin/contracts/{person}/status"
    assert client.post(st, headers=who["tech"], json={"status": "paused"}).status_code == 200
    assert client.post(st, headers=who["tech"], json={"status": "paused"}).status_code == 409
    assert client.post(st, headers=who["operator"], json={"status": "active"}).status_code == 200


def test_password_reset_needs_passport_tail(client, who):
    with owner_connect() as conn:
        row = conn.execute("""SELECT c.id, right(pgp_sym_decrypt(p.number_enc, %s), 4) AS tail, a.pass_hash
                              FROM contracts c JOIN passports p ON p.subscriber_id = c.subscriber_id
                              JOIN subscriber_accounts a ON a.contract_id = c.id LIMIT 1""", (os.environ["PASSPORT_KEY"],)).fetchone()
    url = f"/api/admin/contracts/{row['id']}/reset-password"
    try:
        assert client.post(url, headers=who["sales"], json={"passport_tail": row["tail"]}).status_code == 403      # у продаж права нет
        wrong = "0000" if row["tail"] != "0000" else "1111"
        assert client.post(url, headers=who["operator"], json={"passport_tail": wrong}).status_code == 403
        assert client.post(url, headers=who["operator"], json={"passport_tail": "12"}).status_code == 422
        ok = client.post(url, headers=who["operator"], json={"passport_tail": row["tail"]})
        assert ok.status_code == 200 and len(ok.json()["temp_password"]) >= 8
        with pool.connection() as conn:
            acts = [r["details"] for r in conn.execute("SELECT details FROM audit_log WHERE contract_id = %s AND action = 'passport_verify' ORDER BY id DESC LIMIT 2", (row["id"],)).fetchall()]
        assert any("НЕ совпал" in a for a in acts) and any("подтверждён" in a for a in acts)   # и промах, и успех — в журнале
    finally:
        with owner_connect(autocommit=True) as conn:
            conn.execute("UPDATE subscriber_accounts SET pass_hash = %s WHERE contract_id = %s", (row["pass_hash"], row["id"]))


def test_staff_hierarchy(client, who):
    login = "t" + uuid.uuid4().hex[:8]
    new = {"login": login, "full_name": "Тест Сотрудников", "role": "operator", "title": "Практикант"}
    created = []
    try:
        assert client.post("/api/admin/staff", headers=who["operator"], json=new).status_code == 403          # оператор не нанимает
        r = client.post("/api/admin/staff", headers=who["admin"], json=new)
        assert r.status_code == 200 and len(r.json()["temp_password"]) >= 8
        created.append(r.json()["id"])
        assert client.post("/api/admin/staff", headers=who["admin"], json=new).status_code == 409             # логин занят
        assert client.post("/api/admin/staff", headers=who["admin"], json={**new, "login": login + "a", "role": "admin"}).status_code == 403   # админ админа не создаст
        assert client.post("/api/admin/staff", headers=who["admin"], json={**new, "login": login + "b", "role": "owner"}).status_code == 403
        sid = created[0]
        assert client.post(f"/api/admin/staff/{sid}", headers=who["admin"], json={"role": "billing"}).status_code == 200
        assert client.post(f"/api/admin/staff/{sid}", headers=who["admin"], json={"role": "admin"}).status_code == 403   # повысить выше себя нельзя
        assert client.post(f"/api/admin/staff/{sid}", headers=who["admin"], json={"active": False}).status_code == 200
        assert client.post(f"/api/admin/staff/{sid}/reset-password", headers=who["admin"]).json()["temp_password"]
        with pool.connection() as conn:
            owner_id = conn.execute("SELECT id FROM staff WHERE role = 'owner'").fetchone()["id"]
        assert client.post(f"/api/admin/staff/{owner_id}", headers=who["admin"], json={"active": False}).status_code == 403   # Главу не трогать
        assert client.post(f"/api/admin/staff/{owner_id}", headers=who["owner"], json={"active": False}).status_code == 409   # и себя блокировать нельзя
    finally:
        with owner_connect(autocommit=True) as conn:
            conn.execute("DELETE FROM audit_log WHERE staff_id = ANY(%s) OR details LIKE %s", (created, f"{login}%"))
            conn.execute("DELETE FROM sessions WHERE staff_id = ANY(%s)", (created,))
            conn.execute("DELETE FROM staff WHERE login LIKE %s", (login + "%",))


def test_only_owner_changes_role_permissions(client, who):
    url = "/api/admin/roles/tech/permissions"
    with pool.connection() as conn:
        before = [r["perm_code"] for r in conn.execute("SELECT perm_code FROM role_permissions WHERE role_code = 'tech' ORDER BY 1").fetchall()]
    assert client.post(url, headers=who["admin"], json={"permissions": before}).status_code == 403
    assert client.post("/api/admin/roles/owner/permissions", headers=who["owner"], json={"permissions": []}).status_code == 409
    assert client.post(url, headers=who["owner"], json={"permissions": ["nonexistent.perm"]}).status_code == 422
    try:
        assert client.post(url, headers=who["owner"], json={"permissions": before + ["stats.view"]}).status_code == 200
        assert "stats.view" in client.get("/api/admin/me", headers=who["tech"]).json()["permissions"]          # изменение действует сразу
    finally:
        client.post(url, headers=who["owner"], json={"permissions": before})


def test_change_own_password(client, who):
    with owner_connect() as conn:
        row = conn.execute("SELECT id, pass_hash FROM staff WHERE role = 'dev' ORDER BY id LIMIT 1").fetchone()
    h = who["dev"]
    try:
        assert client.post("/api/admin/me/password", headers=h, json={"old_password": "wrong-pass1", "new_password": "Novyj-2026-x"}).status_code == 403
        assert client.post("/api/admin/me/password", headers=h, json={"old_password": "x", "new_password": "onlyletters"}).status_code in (403, 422)
    finally:
        with owner_connect(autocommit=True) as conn:
            conn.execute("UPDATE staff SET pass_hash = %s WHERE id = %s", (row["pass_hash"], row["id"]))


def test_role_change_logs_user_out_at_once(client):
    """Сотрудника переназначили или отключили — его старый вход перестаёт работать сразу, а не через минуту (кэш Redis)."""
    login = "s" + uuid.uuid4().hex[:8]
    with owner_connect(autocommit=True) as conn:
        sid = conn.execute("INSERT INTO staff (login, full_name, role, pass_hash) VALUES (%s, 'Сессия Тестова', 'tech', 'x') RETURNING id", (login,)).fetchone()["id"]
    token = security.create_session({"contract_id": None, "staff_id": sid, "role": "tech", "name": "T"})
    h = {"Authorization": f"Bearer {token}", **H}
    try:
        assert client.get("/api/admin/me", headers=h).status_code == 200
        _, admin_h = headers_for("admin")
        assert client.post(f"/api/admin/staff/{sid}", headers=admin_h, json={"role": "sales"}).status_code == 200
        assert client.get("/api/admin/me", headers=h).status_code == 401
    finally:
        with owner_connect(autocommit=True) as conn:
            conn.execute("DELETE FROM audit_log WHERE staff_id = %s OR details LIKE %s", (sid, login + "%"))
            conn.execute("DELETE FROM sessions WHERE staff_id = %s", (sid,))
            conn.execute("DELETE FROM staff WHERE id = %s", (sid,))


# ── Личные исключения из прав роли и отделы (миграция 007) ───────────────────────────────
def _staff_id(role: str) -> int:
    with pool.connection() as conn:
        return conn.execute("SELECT id FROM staff WHERE role = %s AND active ORDER BY id DESC LIMIT 1", (role,)).fetchone()["id"]


def _reset_personal(sid: int):
    with owner_connect(autocommit=True) as conn:
        conn.execute("DELETE FROM staff_permissions WHERE staff_id = %s", (sid,))
    security.forget_perms()


def test_personal_allow_and_deny(client, who):
    sid = _staff_id("operator")
    try:
        r = client.post(f"/api/admin/staff/{sid}/permissions", headers=who["admin"],
                        json={"allow": ["operations.add"], "deny": ["password.reset"]})
        assert r.status_code == 403, r.text                                     # баланс личной добавкой не выдаётся никому
        r = client.post(f"/api/admin/staff/{sid}/permissions", headers=who["admin"],
                        json={"allow": ["audit.view"], "deny": ["password.reset"]})
        assert r.status_code == 200, r.text
        assert r.json() == {"ok": True, "allow": ["audit.view"], "deny": ["password.reset"]}
        got = client.get(f"/api/admin/staff/{sid}/permissions", headers=who["admin"]).json()
        assert "audit.view" in got["allow"] and "password.reset" in got["deny"]
        # итоговые права человека
        tok = security.create_session({"contract_id": None, "staff_id": sid, "role": "operator", "name": "T"})
        try:
            me = client.get("/api/admin/me", headers={"Authorization": f"Bearer {tok}", **H}).json()
            assert "audit.view" in me["permissions"] and "password.reset" not in me["permissions"]
        finally:
            security.drop_session(tok)
    finally:
        _reset_personal(sid)


def test_personal_perms_safety_rules(client, who):
    op = _staff_id("operator")
    try:
        # право управлять сотрудниками личной добавкой не выдаётся
        r = client.post(f"/api/admin/staff/{op}/permissions", headers=who["admin"], json={"allow": ["staff.manage"]})
        assert r.status_code == 403
        # оператор (нет staff.manage) ничего никому не настраивает
        assert client.post(f"/api/admin/staff/{op}/permissions", headers=who["operator"], json={"allow": []}).status_code == 403
        # админ не трогает равного/высшего (Глава)
        owner = _staff_id("owner")
        assert client.post(f"/api/admin/staff/{owner}/permissions", headers=who["admin"], json={"deny": ["stats.view"]}).status_code == 403
        # неизвестное право и «и добавить, и отнять»
        assert client.post(f"/api/admin/staff/{op}/permissions", headers=who["admin"], json={"allow": ["no.such"]}).status_code == 422
        assert client.post(f"/api/admin/staff/{op}/permissions", headers=who["admin"],
                           json={"allow": ["csv.import"], "deny": ["csv.import"]}).status_code == 422
    finally:
        _reset_personal(op)


def test_departments_and_staff_list(client, who):
    deps = client.get("/api/admin/departments", headers=who["admin"]).json()
    assert {"callcenter", "billing"} <= {d["code"] for d in deps}
    rows = client.get("/api/admin/staff", headers=who["admin"]).json()
    ops = [x for x in rows if x["role"] == "operator"]
    assert ops and all(x["department"] == "callcenter" for x in ops)
    assert "overrides" in rows[0] and "shift" not in rows[0]
