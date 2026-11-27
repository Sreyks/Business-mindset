# [(2) ЭТАП 2 Advanced — оплата гостем по номеру договора]
"""Без входа: проверка номера, пополнение, чужой номер, границы суммы, защита заголовком."""
from app.db import pool

H = {"X-ASVT": "1"}


def test_guest_pay(client):
    with pool.connection() as conn:
        c = conn.execute("SELECT id, number FROM contracts ORDER BY id LIMIT 1").fetchone()
        before = conn.execute("SELECT balance_kop FROM v_balance WHERE contract_id = %s", (c["id"],)).fetchone()["balance_kop"]
    r = client.post("/api/pay/lookup", json={"number": c["number"]}, headers=H)
    assert r.status_code == 200 and "*" in r.json()["holder"]        # фамилия скрыта звёздочками
    assert client.post("/api/pay/lookup", json={"number": "000111"}, headers=H).status_code == 404
    assert client.post("/api/pay", json={"number": c["number"], "amount_rub": 5, "method": "sbp"}, headers=H).status_code == 422
    assert client.post("/api/pay", json={"number": c["number"], "amount_rub": 100, "method": "cash"}, headers=H).status_code == 422
    assert client.post("/api/pay", json={"number": c["number"], "amount_rub": 100, "method": "card"}).status_code == 403   # без X-ASVT
    r = client.post("/api/pay", json={"number": c["number"], "amount_rub": 100, "method": "card"}, headers=H)
    assert r.status_code == 200 and r.json()["balance_kop"] == before + 10000
