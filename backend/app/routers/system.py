# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: health / ready / metrics]
"""Служебные адреса: проверки живости и готовности, метрики."""
import ipaddress

import redis
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from .. import cache, security
from ..db import pool

router = APIRouter()


@router.get("/api/health")
def health():
    """Liveness: процесс жив. Kubernetes/Docker перезапустят контейнер, если не отвечает."""
    return {"ok": True}


@router.get("/api/ready")
def ready():
    """Readiness: можно ли слать сюда людей — база отвечает, Redis отвечает, worker жив."""
    checks = {}
    try:
        with pool.connection() as conn:
            conn.execute("SELECT 1")
        checks["db"] = True
    except Exception:
        checks["db"] = False
    try:
        cache.r().ping()
        checks["redis"] = True
        checks["worker"] = cache.r().get("asvt:worker:heartbeat") is not None
    except redis.RedisError:
        checks["redis"] = checks["worker"] = False
    # worker не критичен для показа кабинета, поэтому «не готов» только при падении базы
    return JSONResponse({"ok": checks["db"], **checks}, status_code=200 if checks["db"] else 503)


@router.get("/api/metrics", response_class=PlainTextResponse)
def metrics(request: Request):
    """Счётчики для Prometheus. Снаружи закрыто в nginx; вторая линия защиты — здесь: адрес клиента (nginx
    передаёт его в X-Real-IP) должен быть из внутренней сети или своим компьютером, иначе 403."""
    ip = security.client_ip(request)   # адрес посетителя; заголовку X-Real-IP верим только от своего nginx
    try:
        inner = ipaddress.ip_address(ip)
        allowed = inner.is_loopback or inner.is_private
    except ValueError:
        allowed = False
    if not allowed:
        raise HTTPException(403, "Метрики доступны только из внутренней сети")
    return cache.metrics_text()


# Страницы сайта (frontend/) — отдаются как обычные файлы. Подключаем последними,
