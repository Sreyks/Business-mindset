# [(2) ЭТАП 2 Advanced — защита сайта]
"""Защита: заголовки безопасности, лимиты попыток (в том числе без Redis), чужие сессии после смены пароля,
доверие заголовку X-Real-IP только от своего прокси."""
import pathlib
import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import cache, security
from scripts.common import owner_connect

H = {"X-ASVT": "1"}
PASSWORD = "Proverka-2026"
FRONT = pathlib.Path(__file__).resolve().parents[2] / "frontend"


@pytest.fixture()
def person(client):
    """Временный абонент: регистрируется перед тестом и бесследно удаляется после."""
    email = f"hard.{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/register", headers=H, json={"name": "Защита Тестов", "email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    yield email
    client.post("/api/logout", headers=H)
    who = "(SELECT c.id FROM contracts c JOIN subscribers s ON s.id = c.subscriber_id WHERE s.email = %s)"
    with owner_connect(autocommit=True) as conn:
        for table in ("sessions", "requests", "notifications"):
            conn.execute(f"DELETE FROM {table} WHERE contract_id IN {who}", (email,))
        conn.execute("DELETE FROM contracts WHERE subscriber_id IN (SELECT id FROM subscribers WHERE email = %s)", (email,))
        conn.execute("DELETE FROM subscribers WHERE email = %s", (email,))


def test_security_headers_on_api(client):
    h = client.get("/api/session").headers
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "DENY"
    assert h["cross-origin-opener-policy"] == "same-origin"
    assert "camera=()" in h["permissions-policy"]
    assert h["cache-control"] == "no-store"                     # ответы API браузер не сохраняет
    csp = h["content-security-policy"]
    for rule in ("default-src 'self'", "script-src 'self'", "object-src 'none'", "frame-ancestors 'none'", "form-action 'self'"):
        assert rule in csp, rule
    assert "unsafe-eval" not in csp and "script-src 'self' 'unsafe-inline'" not in csp


@pytest.mark.skipif(not FRONT.exists(), reason="нет папки frontend рядом с backend")
def test_pages_are_revalidated_not_cached_blindly(client):
    """Страницы и скрипты отдаются с no-cache: браузер переспрашивает «изменилось?», а не показывает старую версию."""
    assert client.get("/login").headers["cache-control"] == "no-cache"
    assert client.get("/js/cab/shell.js").headers["cache-control"] == "no-cache"


@pytest.mark.skipif(not FRONT.exists(), reason="нет папки frontend рядом с backend")
def test_clean_urls_survive_revalidation(client):
    """Адрес без «.html» (/admin, /cabinet) должен работать и при повторном заходе, когда браузер присылает метку ETag
    и ждёт ответ 304 «не изменилось». Раньше в этом случае сервер отвечал страницей 404."""
    for path in ("/admin", "/cabinet", "/login"):
        first = client.get(path)
        assert first.status_code == 200, path
        again = client.get(path, headers={"If-None-Match": first.headers["etag"]})
        assert again.status_code == 304, f"{path}: {again.status_code}"


def test_rate_limit_blocks_after_limit():
    """Работает и с Redis, и без него (тогда считает запасной счётчик в памяти)."""
    key = f"unit:{uuid.uuid4().hex}:testclient"
    assert cache.allow(key, 2, 60) and cache.allow(key, 2, 60)
    assert not cache.allow(key, 2, 60)


def test_local_rate_limit_fallback():
    key = f"unit-local:{uuid.uuid4().hex}"
    assert [cache._allow_local(key, 3, 60) for _ in range(5)] == [True, True, True, False, False]
    cache.reset_local()
    assert cache._allow_local(key, 3, 60)
    assert cache._allow_local(key + ":x", 1, 0) and cache._allow_local(key + ":x", 1, 0)   # окно 0 секунд — счёт каждый раз заново


def test_real_ip_header_trusted_only_from_own_proxy():
    def request(peer, header=None):
        return SimpleNamespace(client=SimpleNamespace(host=peer), headers={"x-real-ip": header} if header else {})

    assert security.client_ip(request("8.8.8.8", "1.2.3.4")) == "8.8.8.8"           # чужой из интернета подделал заголовок — не верим
    assert security.client_ip(request("172.18.0.3", "1.2.3.4")) == "1.2.3.4"        # nginx во внутренней сети — верим
    assert security.client_ip(request("127.0.0.1")) == "127.0.0.1"
    assert security.client_ip(SimpleNamespace(client=None, headers={})) == "?"


def test_password_change_closes_other_sessions(client, person):
    from app.main import app
    other = TestClient(app)                                      # «второе устройство» того же абонента
    assert other.post("/api/login", headers=H, json={"login": person, "password": PASSWORD}).status_code == 200
    assert other.get("/api/cabinet").status_code == 200

    r = client.post("/api/cabinet/password", headers=H, json={"old_password": PASSWORD, "new_password": "Novyj-2026-xx"})
    assert r.status_code == 200 and r.json()["closed_sessions"] >= 1
    assert other.get("/api/cabinet").status_code == 401          # второе устройство выкинуло
    assert client.get("/api/cabinet").status_code == 200         # текущее — осталось


def test_requests_list_respects_limit(client, person):
    """Страница «Заявки» просит 3 → 10 → все: ?limit=N обрезает список, а слишком большой или нулевой — ошибка."""
    for i in range(4):
        assert client.post("/api/cabinet/requests", headers=H, json={"kind": "question", "body": f"Заявка для списка {i}"}).status_code == 200
    assert len(client.get("/api/cabinet/requests?limit=3").json()) == 3
    assert len(client.get("/api/cabinet/requests?limit=1000").json()) == 4
    assert [r["body"] for r in client.get("/api/cabinet/requests?limit=2").json()] == ["Заявка для списка 3", "Заявка для списка 2"]   # новые сверху
    assert client.get("/api/cabinet/requests?limit=0").status_code == 422
    assert client.get("/api/cabinet/requests?limit=1001").status_code == 422


def test_new_password_must_differ(client, person):
    r = client.post("/api/cabinet/password", headers=H, json={"old_password": PASSWORD, "new_password": PASSWORD})
    assert r.status_code == 422


def test_cabinet_actions_answer_429_when_limit_hit(client, person, monkeypatch):
    """Пополнение, заявка и смена пароля стоят за лимитом: когда он исчерпан, сервер отвечает 429 и в базу ничего не пишет."""
    before = client.get("/api/cabinet").json()["balance_kop"]
    monkeypatch.setattr(cache, "allow", lambda *a, **k: False)
    assert client.post("/api/cabinet/topup", headers=H, json={"amount_rub": 100}).status_code == 429
    assert client.post("/api/cabinet/requests", headers=H, json={"kind": "question", "body": "Проверка лимита"}).status_code == 429
    assert client.post("/api/cabinet/password", headers=H,
                       json={"old_password": PASSWORD, "new_password": "Novyj-2026-xx"}).status_code == 429
    monkeypatch.undo()
    assert client.get("/api/cabinet").json()["balance_kop"] == before
    assert client.get("/api/cabinet/requests").json() == []
