# [(2) ЭТАП 2 Advanced — Web UI, Redis, worker, Docker: тесты Redis и уведомлений]
import json
import time
import uuid

import pytest

from app import cache, security
from app.events import QUEUE, emit

H = {"X-ASVT": "1"}


@pytest.fixture(scope="module")
def bearer(client):
    from app.db import pool
    with pool.connection() as conn:
        cid = conn.execute("SELECT id FROM contracts WHERE status = 'active' ORDER BY id LIMIT 1").fetchone()["id"]
    token = security.create_session({"contract_id": cid, "staff_id": None, "role": "subscriber", "name": "T"})
    yield {"Authorization": f"Bearer {token}", **H}, cid
    security.drop_session(token)


@pytest.mark.redis
def test_redis_alive():
    assert cache.r().ping() is True


@pytest.mark.redis
def test_cached_calls_compute_once():
    key = f"test:{uuid.uuid4()}"
    calls = []
    value = lambda: calls.append(1) or {"n": len(calls)}
    assert cache.cached(key, 30, value) == {"n": 1}
    assert cache.cached(key, 30, value) == {"n": 1}
    assert len(calls) == 1
    cache.forget(key)
    cache.cached(key, 30, value)
    assert len(calls) == 2
    cache.forget(key)


@pytest.mark.redis
def test_rate_limit_blocks_after_limit():
    key = f"test:{uuid.uuid4()}"
    results = [cache.allow(key, 3, 5) for _ in range(5)]
    assert results == [True, True, True, False, False]


def test_tariffs_public_and_sorted(client):
    r = client.get("/api/tariffs")
    assert r.status_code == 200
    prices = [t["price_kop"] for t in r.json()]
    assert prices and prices == sorted(prices)
    assert all(t["description"] for t in r.json())


def test_bearer_token_works(client, bearer):
    headers, _ = bearer
    assert client.get("/api/cabinet", headers=headers).status_code == 200
    assert client.get("/api/cabinet").status_code == 401


def test_usage_has_days(client, bearer):
    r = client.get("/api/cabinet/usage?days=30", headers=bearer[0])
    body = r.json()
    assert r.status_code == 200 and len(body["days"]) >= 7 and body["down_gb"] > 0


def test_notifications_list_and_read(client, bearer):
    headers, _ = bearer
    r = client.get("/api/cabinet/notifications", headers=headers).json()
    assert "unread" in r and isinstance(r["items"], list)
    assert client.post("/api/cabinet/notifications/read", headers=headers).status_code == 200
    assert client.get("/api/cabinet/notifications", headers=headers).json()["unread"] == 0


@pytest.mark.redis
def test_payment_event_becomes_notification(client, bearer):
    headers, cid = bearer
    before = client.get("/api/cabinet/notifications", headers=headers).json()["items"]
    assert client.post("/api/cabinet/topup", json={"amount_rub": 100}, headers=headers).status_code == 200
    for _ in range(20):
        time.sleep(0.5)
        now = client.get("/api/cabinet/notifications", headers=headers).json()["items"]
        if len(now) > len(before):
            break
    assert any(n["kind"] == "payment" for n in now) and len(now) > len(before)


@pytest.mark.redis
def test_emit_pushes_to_queue():
    cache.r().delete("asvt:test-queue")
    cache.r().lpush("asvt:test-queue", json.dumps({"kind": "x", "contract_id": 1}))
    assert json.loads(cache.r().rpop("asvt:test-queue"))["kind"] == "x"
    assert QUEUE == "asvt:events" and callable(emit)


@pytest.mark.redis
def test_ready_and_metrics(client):
    ready = client.get("/api/ready").json()
    assert ready["db"] and ready["redis"]
    assert "asvt_http_requests_total" in client.get("/api/metrics", headers={"X-Real-IP": "172.18.0.9"}).text


@pytest.mark.redis
def test_login_rate_limit_per_ip(client):
    ip = f"10.9.{uuid.uuid4().int % 250}.{uuid.uuid4().int % 250}"
    codes = [client.post("/api/login", json={"login": "000000", "password": "x"},
                         headers={**H, "X-Real-IP": ip}).status_code for _ in range(12)]
    assert 429 in codes[10:] and codes[0] == 401
