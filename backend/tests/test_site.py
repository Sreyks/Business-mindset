# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL]
"""Сайт АСВТ (frontend/) и два адреса, добавленные под него: список услуг и смена пароля."""
import pathlib
import re
import uuid

import pytest

from scripts.common import owner_connect

H = {"X-ASVT": "1"}
FRONT = pathlib.Path(__file__).resolve().parents[2] / "frontend"
# В контейнере с инструментами папки frontend нет — тесты страниц там пропускаются (их гоняет ноутбук и CI)
needs_front = pytest.mark.skipif(not FRONT.exists(), reason="нет папки frontend рядом с backend")


@pytest.fixture()
def person(client):
    email = f"site.{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/register", headers=H, json={"name": "Сайт Тестов", "email": email, "password": "Proverka-2026"})
    assert r.status_code == 200, r.text
    yield email
    client.post("/api/logout", headers=H)
    with owner_connect(autocommit=True) as conn:
        conn.execute("DELETE FROM sessions WHERE contract_id IN (SELECT c.id FROM contracts c JOIN subscribers s ON s.id = c.subscriber_id WHERE s.email = %s)", (email,))
        conn.execute("DELETE FROM requests WHERE contract_id IN (SELECT c.id FROM contracts c JOIN subscribers s ON s.id = c.subscriber_id WHERE s.email = %s)", (email,))
        conn.execute("DELETE FROM notifications WHERE contract_id IN (SELECT c.id FROM contracts c JOIN subscribers s ON s.id = c.subscriber_id WHERE s.email = %s)", (email,))
        conn.execute("DELETE FROM contracts WHERE subscriber_id IN (SELECT id FROM subscribers WHERE email = %s)", (email,))
        conn.execute("DELETE FROM subscribers WHERE email = %s", (email,))


def test_services_are_public(client):
    r = client.get("/api/services")
    assert r.status_code == 200
    codes = {x["code"] for x in r.json()}
    assert {"TV_BASE", "ROUTER"} <= codes and all(x["price_kop"] > 0 for x in r.json())


def test_change_password(client, person):
    wrong = client.post("/api/cabinet/password", headers=H, json={"old_password": "nope-nope-1", "new_password": "Novyj-2026-x"})
    assert wrong.status_code == 403
    short = client.post("/api/cabinet/password", headers=H, json={"old_password": "Proverka-2026", "new_password": "short"})
    assert short.status_code == 422
    ok = client.post("/api/cabinet/password", headers=H, json={"old_password": "Proverka-2026", "new_password": "Novyj-2026-x"})
    assert ok.status_code == 200
    client.post("/api/logout", headers=H)
    assert client.post("/api/login", headers=H, json={"login": person, "password": "Proverka-2026"}).status_code == 401
    assert client.post("/api/login", headers=H, json={"login": person, "password": "Novyj-2026-x"}).status_code == 200


def test_password_requires_login_and_csrf(client):
    client.post("/api/logout", headers=H)
    body = {"old_password": "x", "new_password": "Novyj-2026-x"}
    assert client.post("/api/cabinet/password", headers=H, json=body).status_code == 401
    assert client.post("/api/cabinet/password", json=body).status_code == 403   # без X-ASVT


@needs_front
def test_site_pages_served(client):
    for path in ("/", "/login", "/internet", "/cabinet", "/services", "/payments", "/payment", "/requests",
                 "/notifications", "/settings", "/speed", "/tariff", "/pay"):
        assert client.get(path).status_code == 200, path
    assert client.get("/admin").status_code == 200


@needs_front
def test_no_inline_scripts_or_handlers():
    """Заголовок безопасности запрещает встроенные скрипты (script-src 'self'): их в страницах быть не должно."""
    for page in FRONT.glob("*.html"):
        text = page.read_text(encoding="utf-8")
        assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>\s*\S", text), f"встроенный скрипт в {page.name}"
        assert not re.search(r"\son(click|change|submit|input|load)=", text), f"inline-обработчик в {page.name}"


@needs_front
def test_site_has_no_leftover_demo_accounts():
    """Тестовые аккаунты из макета (логины в браузере) убраны: вход только через сервер."""
    for f in [*FRONT.glob("*.js"), *(FRONT / "js").glob("*.js"), *(FRONT / "js" / "cab").glob("*.js")]:
        text = f.read_text(encoding="utf-8")
        assert "Asvt-2026" not in text and "Network-77" not in text, f.name
        assert "asvt_user" not in text, f.name


@needs_front
def test_cabinet_pages_have_no_mock_data():
    """В страницах кабинета нет «зашитых» людей и сумм из макета: всё приходит с сервера после входа."""
    for name in ("cabinet", "services", "payments", "payment", "requests", "notifications", "settings", "speed", "tariff"):
        text = (FRONT / f"{name}.html").read_text(encoding="utf-8")
        assert "Соколова" not in text and "40-17254" not in text, name
        assert 'data-area="cabinet"' in text and "js/cab/" in text, name


@needs_front
def test_cabinet_scripts_never_use_inner_html_for_data():
    """Данные с сервера вставляются только как текст. innerHTML в кабинете разрешён в двух местах dom.js / shell.js,
    где разбирается наша собственная постоянная строка (значки и фильтр стекла)."""
    allowed = {"dom.js": 1, "shell.js": 1, "apploader.js": 1}   # apploader.js: разметка экрана загрузки — наша постоянная строка
    for f in (FRONT / "js" / "cab").glob("*.js"):
        count = len(re.findall(r"\.innerHTML\s*=", f.read_text(encoding="utf-8")))
        assert count <= allowed.get(f.name, 0), f"{f.name}: innerHTML встречается {count} раз"


def test_session_state_never_401(client):
    client.post("/api/logout", headers=H)
    r = client.get("/api/session")
    assert r.status_code == 200 and r.json() == {"role": None}


def test_metrics_closed_from_outside(client):
    assert client.get("/api/metrics", headers={"X-Real-IP": "8.8.8.8"}).status_code == 403
    assert client.get("/api/metrics", headers={"X-Real-IP": "172.18.0.5"}).status_code == 200


@needs_front
def test_front_scripts_have_valid_syntax():
    """Опечатка в JS молча «убивает» страницу (белый экран) — ловим её здесь. Нужен Node.js; без него тест пропускается."""
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js не установлен")
    files = [*FRONT.glob("*.js"), *(FRONT / "js").glob("*.js"), *(FRONT / "js" / "cab").glob("*.js"),
             *(FRONT / "connect").glob("*.js")]
    for f in files:
        if f.name.endswith(".min.js") or f.name == "three.min.js":
            continue
        r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
        assert r.returncode == 0, f"{f.name}: {r.stderr[:300]}"


@needs_front
def test_fonts_are_local():
    """Страницы не ходят к чужим серверам за шрифтами (иначе пришлось бы ослаблять защитный заголовок CSP)."""
    for page in FRONT.glob("*.html"):
        assert "fonts.googleapis" not in page.read_text(encoding="utf-8"), page.name
    css = (FRONT / "geologica.css").read_text(encoding="utf-8")
    for name in re.findall(r"url\((fonts/[^)]+)\)", css):
        assert (FRONT / name).stat().st_size > 5000, name


@needs_front
def test_guest_pages_open_with_content_not_banners():
    """По замечанию хозяина (17.11): на странице «Интернет» сразу тарифы, без шаблонной шапки; вкладки «Бизнес» нет."""
    for page in FRONT.glob("*.html"):
        assert 'class="phero"' not in page.read_text(encoding="utf-8"), f"шаблонная шапка вернулась в {page.name}"
    assert not (FRONT / "business.html").exists()
    layout = (FRONT / "js" / "layout.js").read_text(encoding="utf-8")
    assert "business" not in layout
    first = (FRONT / "internet.html").read_text(encoding="utf-8").split('<main id="main">')[1]
    assert 'id="tariffs"' in first.split("</section>")[0]


@needs_front
def test_login_error_does_not_shake_or_rescale_the_page():
    """Раньше при неверном пароле страница дёргалась (shake) и форма меняла масштаб (fit). Этого быть не должно."""
    js = (FRONT / "js" / "login.js").read_text(encoding="utf-8")
    css = (FRONT / "css" / "login.css").read_text(encoding="utf-8")
    assert "lg-shake" not in js and "lg-shake" not in css
    assert "scale(" not in js


# ---------- приложение (/app), PWA и «одна база» ----------
@needs_front
def test_app_page_served_and_is_plain_cabinet_entry(client):
    """Приложение — это вход в кабинет без главной страницы сайта: /app отдаёт заставку, вход и регистрацию."""
    r = client.get("/app")
    assert r.status_code == 200
    html = r.text
    assert 'id="splash"' in html and 'ld-spin' in html and 'id="form-in"' in html and 'id="form-up"' in html
    assert 'id="sp-icon"' not in html, "заставка играет сама: на значок нажимать не нужно"
    assert 'rel="manifest"' in html
    assert 'href="index.html"' not in html and "layout.js" not in html, "в приложении не должно быть шапки и ссылок на сайт для гостей"
    assert client.get("/app.html").status_code == 200


@needs_front
def test_app_manifest_and_icons_are_installable():
    import json
    m = json.loads((FRONT / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert m["start_url"] == "/app" and m["display"] == "standalone" and m["scope"] == "/"
    sizes = {i["sizes"] for i in m["icons"]}
    assert {"192x192", "512x512"} <= sizes, "для установки нужны значки 192 и 512 px"
    for icon in m["icons"]:
        f = FRONT / icon["src"].lstrip("/")
        assert f.exists() and f.stat().st_size > 500, icon["src"]
        if icon["src"].endswith(".png"):
            assert f.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n", icon["src"]


@needs_front
def test_service_worker_never_touches_api(client):
    """Служебный скрипт не должен кэшировать личные данные: адреса /api он пропускает мимо себя."""
    r = client.get("/sw.js")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]
    assert 'startsWith("/api/")' in r.text and "return;" in r.text.split('startsWith("/api/")')[1][:80]


@needs_front
def test_cabinet_in_app_mode_returns_to_app_not_to_site():
    """Выход и конец сессии в приложении ведут на экран входа приложения, а не на гостевой сайт."""
    shell = (FRONT / "js" / "cab" / "shell.js").read_text(encoding="utf-8")
    assert "app.html?from=exit" in shell and "app.html?from=session" in shell and "display-mode: standalone" in shell


def test_one_database_only():
    """Данные — только в одной базе PostgreSQL. Второй базы (SQLite и т. п.) в сервере нет."""
    back = pathlib.Path(__file__).resolve().parents[1]
    for f in [*(back / "app").rglob("*.py"), *(back / "db").rglob("*.py"), *(back / "scripts").rglob("*.py")]:
        text = f.read_text(encoding="utf-8").lower()
        assert "sqlite" not in text and "mysql" not in text and "mongo" not in text, f.name


@needs_front
def test_app_has_no_second_animation_after_login():
    """Раньше после входа анимация «откатывалась» заново (кабинет запускал свой экран загрузки с анимацией).
    Теперь кабинет получает готовый статичный экран из js/app-mode.js, а анимацию играет только app.js."""
    for name in ("cabinet", "services", "payments", "payment", "requests", "notifications", "settings", "speed", "tariff"):
        text = (FRONT / f"{name}.html").read_text(encoding="utf-8")
        assert text.index("js/app-mode.js") < text.index("css/cabinet.css"), f"{name}: app-mode.js должен идти в <head> до стилей"
    shell = (FRONT / "js" / "cab" / "shell.js").read_text(encoding="utf-8")
    assert "showLoader()" in shell and "animate" not in shell
    mode = (FRONT / "js" / "app-mode.js").read_text(encoding="utf-8")
    assert "ld-spin" in mode and "glass-logo" not in mode
