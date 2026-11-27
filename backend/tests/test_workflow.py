# [(2) ЭТАП 2 Advanced — рабочий процесс: взять заявку, чат с файлами, услуги через мастера, перезвоны]
"""Проверяем правила, которые придумал хозяин:
  • взять в работу — видно, кто взял; чужую заявку без «перехвата» не отнять;
  • закрыть заявку без ответа нельзя;
  • в чате последние 10 сообщений, файлы проверяются по сигнатуре, чужую заявку абонент не откроет;
  • услугу «внешний IP» оператор не включает сам — она ждёт мастера, и подтвердить её может только закреплённый мастер;
  • полный паспорт не показывается никому."""
import base64

import pytest

from app import security
from app.db import pool
from scripts.common import owner_connect

H = {"X-ASVT": "1"}
PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\x00" * 40).decode()
EXE = base64.b64encode(b"MZ\x90\x00" + b"\x00" * 40).decode()


def headers_of(login=None, role=None):
    with pool.connection() as conn:
        row = conn.execute("SELECT id, role, full_name FROM staff WHERE active AND (login = %s OR (%s::text IS NULL AND role = %s)) ORDER BY id LIMIT 1",
                           (login, login, role)).fetchone()
    assert row, (login, role)
    token = security.create_session({"contract_id": None, "staff_id": row["id"], "role": row["role"], "name": row["full_name"]})
    return token, {"Authorization": f"Bearer {token}", **H}, row


@pytest.fixture()
def world():
    """Абонент с одной заявкой + два оператора; в конце всё созданное удаляем."""
    with pool.connection() as conn:
        cid = conn.execute(
            """SELECT c.id FROM contracts c WHERE c.status = 'active'
               AND NOT EXISTS (SELECT 1 FROM contract_services cs JOIN services sv ON sv.id = cs.service_id WHERE cs.contract_id = c.id AND sv.code = 'STATIC_IP')
               ORDER BY c.id LIMIT 1""").fetchone()["id"]
    sub_t = security.create_session({"contract_id": cid, "staff_id": None, "role": "subscriber", "name": "T"})
    sub = {"Authorization": f"Bearer {sub_t}", **H}
    t1, op1, _ = headers_of("operator1")
    t2, op2, _ = headers_of("operator2")
    ids = {"contract": cid, "request": None}
    yield {"cid": cid, "sub": sub, "op1": op1, "op2": op2, "ids": ids}
    for t in (sub_t, t1, t2):
        security.drop_session(t)
    with owner_connect(autocommit=True) as conn:
        conn.execute("DELETE FROM requests WHERE body LIKE 'ТЕСТ-ПРОЦЕССА%' OR body LIKE 'Чат: ТЕСТ-ПРОЦЕССА%'")
        conn.execute("DELETE FROM contract_services WHERE contract_id = %s AND service_id = (SELECT id FROM services WHERE code = 'STATIC_IP')", (cid,))
        conn.execute("DELETE FROM notifications WHERE contract_id = %s AND (title LIKE 'Новое сообщение по заявке%%' OR title LIKE 'Заказ услуги%%' OR title LIKE 'Услуга подключена%%' OR title LIKE 'Ответ%%')", (cid,))
        conn.execute("DELETE FROM audit_log WHERE contract_id = %s AND action IN ('request_take','request_answer','service_order','service_confirm','service_decline')", (cid,))


def new_request(client, w, body="ТЕСТ-ПРОЦЕССА обычный вопрос"):
    r = client.post("/api/cabinet/requests", headers=w["sub"], json={"kind": "question", "body": body})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_take_shows_who_and_blocks_others(client, world):
    rid = new_request(client, world)
    r = client.post(f"/api/admin/requests/{rid}/take", headers=world["op1"])
    assert r.status_code == 200 and r.json()["taken_name"]
    row = [x for x in client.get("/api/admin/requests?status=open", headers=world["op2"]).json() if x["id"] == rid][0]
    assert row["status"] == "in_work" and row["taken_name"] == r.json()["taken_name"]
    assert client.post(f"/api/admin/requests/{rid}/take", headers=world["op2"]).status_code == 409           # чужую не отнять
    assert client.post(f"/api/admin/requests/{rid}/take?force=true", headers=world["op2"]).status_code == 200   # но можно перехватить явно


def test_cannot_close_without_answer(client, world):
    rid = new_request(client, world)
    assert client.post(f"/api/admin/requests/{rid}", headers=world["op1"], json={"status": "done", "answer": ""}).status_code == 422
    assert client.post(f"/api/admin/requests/{rid}", headers=world["op1"], json={"status": "done", "answer": "Починили, проверьте"}).status_code == 200
    summary = client.get("/api/admin/requests/summary", headers=world["op1"]).json()
    assert summary["total"] >= summary["open"] + summary["closed"] - 0 and summary["done"] >= 1


def test_chat_last_ten_files_and_privacy(client, world):
    rid = new_request(client, world)
    for i in range(12):
        assert client.post(f"/api/cabinet/requests/{rid}/messages", headers=world["sub"], json={"body": f"сообщение {i}"}).status_code == 200
    page = client.get(f"/api/admin/requests/{rid}/messages", headers=world["op1"]).json()
    assert len(page["messages"]) == 10 and page["has_more"] and page["messages"][-1]["body"] == "сообщение 11"
    older = client.get(f"/api/admin/requests/{rid}/messages?before={page['messages'][0]['id']}", headers=world["op1"]).json()
    assert len(older["messages"]) == 2 and not older["has_more"]
    # файл: картинка проходит и отдаётся, «exe» под видом картинки — нет
    ok = client.post(f"/api/cabinet/requests/{rid}/messages", headers=world["sub"], json={"body": "фото", "files": [{"name": "фото.png", "data": PNG}]})
    assert ok.status_code == 200
    bad = client.post(f"/api/cabinet/requests/{rid}/messages", headers=world["sub"], json={"body": "", "files": [{"name": "картинка.png", "data": EXE}]})
    assert bad.status_code == 422
    msgs = client.get(f"/api/admin/requests/{rid}/messages", headers=world["op1"]).json()["messages"]
    f = msgs[-1]["files"][0]
    assert f["image"] and f["mime"] == "image/png"
    got = client.get(f"/api/admin/chat-files/{f['id']}", headers=world["op1"])
    assert got.status_code == 200 and got.headers["content-type"].startswith("image/png") and got.headers["x-content-type-options"] == "nosniff"
    assert client.get(f"/api/cabinet/chat-files/{f['id']}", headers=world["sub"]).status_code == 200
    # сотрудник отвечает в чате — заявка уходит ему в работу, а закрыть можно без текста в поле
    assert client.post(f"/api/admin/requests/{rid}/messages", headers=world["op1"], json={"body": "Приняли, ждите звонка мастера"}).status_code == 200
    assert client.post(f"/api/admin/requests/{rid}", headers=world["op1"], json={"status": "done", "answer": ""}).status_code == 200
    # заявка закрыта — писать больше нельзя
    assert client.post(f"/api/cabinet/requests/{rid}/messages", headers=world["sub"], json={"body": "ещё"}).status_code == 409


def test_subscriber_cannot_open_foreign_request(client, world):
    rid = new_request(client, world)
    with pool.connection() as conn:
        other = conn.execute("SELECT id FROM contracts WHERE id <> %s AND status = 'active' ORDER BY id LIMIT 1", (world["cid"],)).fetchone()["id"]
    tok = security.create_session({"contract_id": other, "staff_id": None, "role": "subscriber", "name": "X"})
    try:
        assert client.get(f"/api/cabinet/requests/{rid}/messages", headers={"Authorization": f"Bearer {tok}", **H}).status_code == 404
    finally:
        security.drop_session(tok)


def test_static_ip_waits_for_master(client, world):
    r = client.post(f"/api/admin/contracts/{world['cid']}/services", headers=world["op1"], json={"code": "STATIC_IP", "on": True})
    assert r.status_code == 200 and r.json()["pending"] is True and r.json()["master_name"]
    card = client.get(f"/api/admin/contracts/{world['cid']}", headers=world["op1"]).json()
    assert "STATIC_IP" not in [s["code"] for s in card["services"]]                       # ещё не подключена, денег не берём
    pend = [s for s in card["pending_services"] if s["code"] == "STATIC_IP"][0]
    assert pend["master_name"] == r.json()["master_name"]
    # оператор подтвердить не может — у него нет права мастера
    assert client.post(f"/api/admin/tasks/{world['cid']}/STATIC_IP/confirm", headers=world["op1"]).status_code == 403
    # чужой мастер — тоже нет; закреплённый — да
    with pool.connection() as conn:
        mine = conn.execute("SELECT cs.assigned_to, st.login FROM contract_services cs JOIN staff st ON st.id = cs.assigned_to WHERE cs.contract_id = %s AND cs.status = 'pending'",
                            (world["cid"],)).fetchone()
        other = conn.execute("SELECT login FROM staff WHERE role = 'tech' AND active AND id <> %s ORDER BY id LIMIT 1", (mine["assigned_to"],)).fetchone()
    t_other, h_other, _ = headers_of(other["login"])
    t_mine, h_mine, _ = headers_of(mine["login"])
    try:
        assert client.post(f"/api/admin/tasks/{world['cid']}/STATIC_IP/confirm", headers=h_other).status_code == 403
        assert any(t["code"] == "STATIC_IP" for t in client.get("/api/admin/tasks", headers=h_mine).json())
        assert client.post(f"/api/admin/tasks/{world['cid']}/STATIC_IP/confirm", headers=h_mine).status_code == 200
    finally:
        security.drop_session(t_other)
        security.drop_session(t_mine)
    card = client.get(f"/api/admin/contracts/{world['cid']}", headers=world["op1"]).json()
    assert "STATIC_IP" in [s["code"] for s in card["services"]] and not card["pending_services"]


def test_passport_is_never_shown(client, world):
    assert client.post(f"/api/admin/contracts/{world['cid']}/passport", headers=world["op1"]).status_code == 410
    me = client.get("/api/admin/me", headers=world["op1"]).json()
    assert "passport.view" not in me["permissions"]


def test_callbacks_list_and_attempts(client, world):
    with owner_connect(autocommit=True) as conn:
        iid = conn.execute("INSERT INTO inquiries (kind, name, phone, body, priority) VALUES ('callback', 'Тест Звонка', '+79990001122', 'ТЕСТ-ПРОЦЕССА перезвоните', 'orange') RETURNING id").fetchone()["id"]
    try:
        rows = client.get("/api/admin/callbacks", headers=world["op1"]).json()
        assert any(r["id"] == iid for r in rows)
        assert client.post(f"/api/admin/inquiries/{iid}/call", headers=world["op1"], json={"result": "no_answer"}).status_code == 200
        row = [r for r in client.get("/api/admin/callbacks", headers=world["op1"]).json() if r["id"] == iid][0]
        assert row["attempts"] == 1
        assert client.post(f"/api/admin/inquiries/{iid}/call", headers=world["op1"], json={"result": "reached"}).status_code == 200
        assert not any(r["id"] == iid for r in client.get("/api/admin/callbacks", headers=world["op1"]).json())
    finally:
        with owner_connect(autocommit=True) as conn:
            conn.execute("DELETE FROM audit_log WHERE action = 'inquiry_call' AND details LIKE %s", (f"обращение {iid}:%",))
            conn.execute("DELETE FROM inquiries WHERE id = %s", (iid,))


def test_support_chat_bot_then_operator(client, world):
    """Чат поддержки: до первого сообщения заявки нет; первое сообщение создаёт её, помощник здоровается и зовёт оператора;
    оператор отвечает от своего имени, абонент получает уведомление с его ФИО."""
    with owner_connect(autocommit=True) as conn:
        conn.execute("DELETE FROM requests WHERE contract_id = %s AND via_chat AND status IN ('new', 'in_work')", (world["cid"],))   # чистый старт
    assert client.get("/api/cabinet/support", headers=world["sub"]).json()["request"] is None
    r = client.post("/api/cabinet/support/messages", headers=world["sub"], json={"body": "ТЕСТ-ПРОЦЕССА нет интернета второй день"})
    assert r.status_code == 200 and r.json()["created"] is True
    rid = r.json()["request_id"]
    thread = client.get("/api/cabinet/support", headers=world["sub"]).json()
    who = [m["name"] for m in thread["messages"]]
    assert thread["request"]["id"] == rid and len(thread["messages"]) == 3
    assert who[0] == "Помощник АСВТ" and who[2] == "Помощник АСВТ" and "оператор" in thread["messages"][2]["body"].lower()
    again = client.post("/api/cabinet/support/messages", headers=world["sub"], json={"body": "алло"}).json()
    assert again["created"] is False and again["request_id"] == rid                    # второй раз заявка не плодится
    row = [x for x in client.get("/api/admin/requests?status=open", headers=world["op1"]).json() if x["id"] == rid][0]
    assert row["via_chat"] is True
    assert client.post(f"/api/admin/requests/{rid}/messages", headers=world["op1"], json={"body": "Добрый день, уже смотрю"}).status_code == 200
    mine = client.get("/api/cabinet/support", headers=world["sub"]).json()["messages"][-1]
    assert mine["author"] == "staff" and mine["name"] != "Помощник АСВТ"
    note = client.get("/api/cabinet/notifications", headers=world["sub"]).json()
    assert any("ответил(а) в чате" in n["title"] for n in (note if isinstance(note, list) else note.get("items", [])))
