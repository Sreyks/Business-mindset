# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: адреса /api и логика]
"""API личного кабинета АСВТ (FastAPI).

Путь любой цифры на экране:
  таблица в PostgreSQL → SQL-запрос в функции ниже → словарь Python → JSON → JavaScript → элемент страницы.
Например, баланс: operations → VIEW v_balance → cabinet() → {"balance_kop": 17000} → cabinet.js → «170 ₽».

Соседи по docker-compose: nginx (вход), Redis (кэш/очередь/лимиты), worker (уведомления), PostgreSQL.
Документация API: http://<сервер>:8093/api/docs
"""
# ══ КАК ЧИТАТЬ ЭТОТ ФАЙЛ (для новичка) ═══════════════════════════════════════
# main.py — «вход в сервер»: собирает приложение и подключает файлы из routers/ (там «меню сайта». Каждая функция с декоратором @app.get(...) или @app.post(...) — одна строка меню:
#     @app.get("/api/cabinet")   ← АДРЕС и МЕТОД (GET = «дай», POST = «сделай/сохрани»)
#     def cabinet(...):          ← ФУНКЦИЯ, которая запускается, когда браузер зашёл по этому адресу
#         ... SQL к базе ...     ← она спрашивает у PostgreSQL данные
#         return {...}           ← то, что вернула функция, FastAPI сам превращает в JSON и отправляет браузеру
# Адреса разложены по файлам routers/: auth (вход), cabinet (кабинет), admin (оператор), csv_import, system.
# Самые важные для тебя места: cabinet(), cabinet_topup(), tariffs() и блок «Приём CSV» ближе к концу.

import asyncio
import os
import pathlib
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles   # раздача готовых страниц (папка frontend)
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import cache, changes
from .db import pool           # ← ТОТ САМЫЙ пул соединений из db.py
from .routers import admin, auth, cabinet, csv_import, guestpay, inquiries, live, manage, onboarding, chat, tasks, speedtest, staff, system
import time

FRONTEND_DIR = pathlib.Path(os.environ.get("FRONTEND_DIR", "/frontend"))   # где лежат страницы сайта
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "0") == "1"                # 1 — сайт открыт по HTTPS
API_DOCS = os.environ.get("API_DOCS", "1") == "1"                          # 0 — спрятать страницу /api/docs (на боевом сервере)



@asynccontextmanager
async def lifespan(app: FastAPI):
    # Эта функция выполняется ОДИН раз при старте сайта и один раз при остановке.
    pool.open(wait=True, timeout=30)   # открываем «линии» к базе при старте…
    worker = asyncio.create_task(changes.loop())   # …и запускаем фоновую задачу: применять созревшие изменения договоров
    yield                              # ← здесь сайт работает и отвечает на запросы
    worker.cancel()
    pool.close()                       # …и закрываем при остановке


# Создаём приложение. title — название в документации. lifespan — функция старта/остановки выше.
# docs_url="/api/docs" — по этому адресу FastAPI САМ рисует страницу со всеми адресами (удобно показывать преподавателю).
app = FastAPI(title="АСВТ — API", lifespan=lifespan,
              docs_url="/api/docs" if API_DOCS else None,
              openapi_url="/api/openapi.json" if API_DOCS else None, redoc_url=None)


@app.exception_handler(psycopg.errors.IntegrityError)
async def db_rejected(request: Request, exc: psycopg.errors.IntegrityError):
    # База сама не пустила плохие данные (CHECK, UNIQUE, FOREIGN KEY) — это ошибка ввода, а не сбой сервера
    constraint = exc.diag.constraint_name or ""
    text = {"operations_check": "Платёж должен быть со знаком плюс",
            "operations_check1": "Списание должно быть со знаком минус",
            "operations_check2": "Возврат должен быть со знаком минус",
            "operations_contract_id_fkey": "Такого договора нет"}.get(constraint)
    return JSONResponse({"detail": text or f"База отклонила данные: {exc.diag.message_primary}"}, status_code=422)


@app.middleware("http")
async def guard(request: Request, call_next):
    # Защита от CSRF: чужой сайт не может прислать наш заголовок X-ASVT из браузера жертвы.
    if (request.method not in ("GET", "HEAD", "OPTIONS") and request.url.path.startswith("/api/")
            and request.headers.get("x-asvt") != "1"):
        return JSONResponse({"detail": "Запрос без заголовка X-ASVT отклонён"}, status_code=403)
    started = time.perf_counter()
    response = await call_next(request)
    if request.url.path.startswith("/api/") and not request.url.path.startswith("/api/metrics"):
        cache.count_request(request.method, response.status_code, time.perf_counter() - started)
    # ── Заголовки безопасности: инструкции браузеру, что этой странице можно, а что нельзя ──
    response.headers["X-Content-Type-Options"] = "nosniff"            # не угадывать тип файла (картинка не станет скриптом)
    response.headers["X-Frame-Options"] = "DENY"                      # сайт нельзя вставить в чужую страницу (защита от «кликджекинга»)
    response.headers["Referrer-Policy"] = "same-origin"               # не сообщать чужим сайтам, с какой страницы пришёл человек
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"    # чужое окно не получит ссылку на наше
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"   # сайту не нужны камера, микрофон и место
    if COOKIE_SECURE:                                                 # сайт открыт по HTTPS — велим браузеру год ходить только так
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if not request.url.path.startswith("/api/docs"):
        # CSP — главный из них: скрипты, стили, шрифты и запросы только со своего адреса. Чужой код не выполнится,
        # даже если его как-то вставят в страницу. Единственное исключение для запросов — speed.cloudflare.com: туда страница
        # «Скорость» ходит за тестовыми байтами (ничего о человеке и сайте не отправляется, кроме случайного мусора).
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; font-src 'self'; script-src 'self'; "
            "connect-src 'self' https://speed.cloudflare.com; manifest-src 'self'; worker-src 'self'; object-src 'none'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"                # ответы API с личными данными нигде не сохранять
    elif "cache-control" not in response.headers:
        # Страницы, стили и скрипты: браузер каждый раз спрашивает «файл изменился?» (по метке ETag) и качает заново,
        # только если да. Так правки видны сразу — без приписок ?v= и без «у меня открывается старая версия».
        response.headers["Cache-Control"] = "no-cache"
    return response



# Подключаем файлы с адресами. Порядок не важен, у каждого свои пути /api/...
for module in (auth, cabinet, guestpay, speedtest, admin, csv_import, inquiries, live, manage, onboarding, chat, tasks, staff, system):
    app.include_router(module.router)


# чтобы адреса /api/... выше имели приоритет.
class Site(StaticFiles):
    """Как `try_files $uri $uri.html` в nginx: адрес /app отдаёт app.html. Нужно, когда сайт запущен без nginx (на ноутбуке)."""

    async def get_response(self, path: str, scope):
        try:
            resp = await super().get_response(path, scope)
        except StarletteHTTPException:
            resp = None
        if (resp is None or resp.status_code == 404) and path and "." not in path.rsplit("/", 1)[-1]:
            try:
                alt = await super().get_response(path.rstrip("/") + ".html", scope)
                # 200 — отдали файл; 304 — «у тебя уже свежая копия» (браузер переспросил по метке ETag). Оба ответа верные.
                if alt.status_code in (200, 304):
                    return alt
            except StarletteHTTPException:
                pass
        if resp is None:
            raise StarletteHTTPException(404)
        return resp


if FRONTEND_DIR.is_dir():
    app.mount("/", Site(directory=FRONTEND_DIR, html=True), name="frontend")
