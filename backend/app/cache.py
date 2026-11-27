# [(2) ЭТАП 2 Advanced — Web UI, Redis, worker, Docker: кэш и лимиты (Redis)]
import json
import os
import threading
import time
from typing import Any, Callable

import redis

_client: redis.Redis | None = None


def r() -> redis.Redis:
    global _client
    if _client is None:
        if not os.environ.get("REDIS_URL"):
            raise redis.ConnectionError("REDIS_URL не задан")
        _client = redis.Redis.from_url(os.environ["REDIS_URL"], decode_responses=True,
                                       socket_timeout=2, socket_connect_timeout=2)
    return _client


def cached(key: str, ttl: int, compute: Callable[[], Any]) -> Any:
    try:
        hit = r().get(f"cache:{key}")
        if hit is not None:
            return json.loads(hit)
    except redis.RedisError:
        return compute()
    value = compute()
    try:
        r().set(f"cache:{key}", json.dumps(value, default=str, ensure_ascii=False), ex=ttl)
    except redis.RedisError:
        pass
    return value


def forget(*keys: str) -> None:
    try:
        r().delete(*[f"cache:{k}" for k in keys])
    except redis.RedisError:
        pass


def allow(key: str, limit: int, window_sec: int) -> bool:
    """Лимит попыток: не больше `limit` раз за `window_sec` секунд на один ключ (например «login:<адрес>»).
    Счётчик живёт в Redis — он общий для всех копий API. Если Redis недоступен (запуск на ноутбуке без Docker),
    считаем в памяти этого процесса: защита слабее (у каждой копии свой счёт), но не исчезает совсем."""
    try:
        n = r().incr(f"rl:{key}")
        if n == 1:
            r().expire(f"rl:{key}", window_sec)
        return n <= limit
    except redis.RedisError:
        return _allow_local(key, limit, window_sec)


# ── Запасной счётчик лимитов в памяти процесса (когда нет Redis) ────────────────
_local: dict[str, tuple[int, float]] = {}   # ключ → (сколько раз, до какого момента действует окно)
_local_lock = threading.Lock()              # API отвечает в нескольких потоках — словарь трогаем по очереди


def _allow_local(key: str, limit: int, window_sec: int) -> bool:
    now = time.monotonic()
    with _local_lock:
        count, until = _local.get(key, (0, 0.0))
        if until <= now:                    # окно закончилось — начинаем счёт заново
            count, until = 0, now + window_sec
        count += 1
        _local[key] = (count, until)
        if len(_local) > 5000:              # не даём словарю расти бесконечно: выбрасываем устаревшие записи
            for old in [k for k, (_, u) in _local.items() if u <= now]:
                del _local[old]
        return count <= limit


def reset_local() -> None:
    """Обнулить счётчики в памяти (нужно тестам: все они приходят «с одного адреса»)."""
    with _local_lock:
        _local.clear()


def count_request(method: str, status: int, seconds: float) -> None:
    try:
        p = r().pipeline()
        p.hincrby("metrics:http", f"{method}|{status}", 1)
        p.hincrbyfloat("metrics:http", "duration_sum", seconds)
        p.execute()
    except redis.RedisError:
        pass


def metrics_text() -> str:
    lines = ["# HELP asvt_http_requests_total Запросов к API", "# TYPE asvt_http_requests_total counter"]
    duration = 0.0
    try:
        for k, v in sorted(r().hgetall("metrics:http").items()):
            if k == "duration_sum":
                duration = float(v)
                continue
            method, status = k.split("|")
            lines.append(f'asvt_http_requests_total{{method="{method}",status="{status}"}} {v}')
    except redis.RedisError:
        pass
    lines += ["# TYPE asvt_http_duration_seconds_sum counter", f"asvt_http_duration_seconds_sum {duration:.4f}"]
    return "\n".join(lines) + "\n"
