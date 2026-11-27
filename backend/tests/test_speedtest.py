# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL]
"""Проверка скорости в кабинете: адреса закрыты входом, поток байт идёт, приём считает всё, что прислали."""
import time
import uuid

import pytest

from scripts.common import owner_connect

H = {"X-ASVT": "1"}


@pytest.fixture()
def person(client):
    email = f"speed.{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/register", headers=H, json={"name": "Скорость Тестов", "email": email, "password": "Proverka-2026"})
    assert r.status_code == 200, r.text
    with owner_connect(autocommit=True) as conn:   # «купил первый тариф»: в тестах пропускаем почту и личность
        conn.execute("UPDATE contracts SET tariff_id = (SELECT id FROM tariffs WHERE active ORDER BY price_kop LIMIT 1), status = 'active' WHERE subscriber_id IN (SELECT id FROM subscribers WHERE email = %s)", (email,))
    yield email
    client.post("/api/logout", headers=H)
    with owner_connect(autocommit=True) as conn:
        for table in ("sessions", "requests", "notifications"):
            conn.execute(f"DELETE FROM {table} WHERE contract_id IN (SELECT c.id FROM contracts c JOIN subscribers s ON s.id = c.subscriber_id WHERE s.email = %s)", (email,))
        conn.execute("DELETE FROM contracts WHERE subscriber_id IN (SELECT id FROM subscribers WHERE email = %s)", (email,))
        conn.execute("DELETE FROM subscribers WHERE email = %s", (email,))


def test_speedtest_requires_login(client):
    client.post("/api/logout", headers=H)
    assert client.get("/api/cabinet/speedtest/down").status_code == 401
    assert client.post("/api/cabinet/speedtest/up", headers=H, content=b"x" * 10).status_code == 401


def test_speedtest_upload_needs_csrf_header(client, person):
    assert client.post("/api/cabinet/speedtest/up", content=b"x" * 10).status_code == 403   # без X-ASVT


def test_speedtest_upload_counts_bytes(client, person):
    r = client.post("/api/cabinet/speedtest/up", headers=H, content=b"\0" * 200_000)
    assert r.status_code == 200 and r.json() == {"bytes": 200_000}


def test_speedtest_upload_has_size_limit(client, person):
    r = client.post("/api/cabinet/speedtest/up", headers=H, content=b"\0" * (25 * 1024 * 1024))
    assert r.status_code == 413


def test_speedtest_download_is_not_capped_by_default(client, person):
    """По умолчанию поток идёт на полной скорости: тест показывает скорость канала, а не тариф."""
    card = client.get("/api/cabinet").json()
    cap = card["speed_mbps"] * 125_000
    got = 0
    started = time.perf_counter()
    with client.stream("GET", "/api/cabinet/speedtest/down") as r:
        assert r.status_code == 200
        for chunk in r.iter_bytes():
            got += len(chunk)
            if time.perf_counter() - started > 0.5:
                break
    spent = time.perf_counter() - started
    assert got > cap * spent * 1.5, "поток всё ещё упирается в тариф"


def test_speedtest_page_allows_cloudflare_in_csp(client):
    """Страница замера ходит за байтами на speed.cloudflare.com — CSP это разрешает, остальным чужим адресам нельзя."""
    csp = client.get("/speed.html").headers["content-security-policy"]
    assert "connect-src 'self' https://speed.cloudflare.com;" in csp
    assert "script-src 'self';" in csp


def test_speedtest_download_streams_bytes_not_faster_than_plan(client, person, monkeypatch):
    """Если включить шейпинг (SPEEDTEST_SHAPE_TO_PLAN=1), поток притормаживается до скорости тарифа."""
    monkeypatch.setenv("SPEEDTEST_SHAPE_TO_PLAN", "1")
    card = client.get("/api/cabinet").json()
    cap = card["speed_mbps"] * 125_000                      # байт в секунду по тарифу
    got = 0
    started = time.perf_counter()
    with client.stream("GET", "/api/cabinet/speedtest/down") as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("application/octet-stream")
        for chunk in r.iter_bytes():
            got += len(chunk)
            if time.perf_counter() - started > 0.6:
                break
    spent = time.perf_counter() - started
    assert got > 100_000, "поток не идёт"
    assert got <= cap * (spent + 0.35), f"получили {got} байт за {spent:.2f} с — быстрее тарифа {card['speed_mbps']} Мбит/с"
