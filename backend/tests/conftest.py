# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL]
"""Общие заготовки тестов: один TestClient на весь прогон (пул соединений закрывается один раз)."""
import os

import pytest

os.environ.setdefault("CHANGE_DELAY_SECONDS", "0")      # в тестах изменения применяются сразу; задержку проверяет test_changes.py
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def client():
    from app.main import app
    with TestClient(app) as c:
        yield c


def pytest_collection_modifyitems(config, items):
    """Тесты с меткой @pytest.mark.redis нужны только когда Redis запущен; без него — «пропущено», а не «красное»."""
    try:
        from app import cache
        cache.r().ping()
        return
    except Exception:
        pass
    skip = pytest.mark.skip(reason="Redis не запущен (docker compose up -d redis)")
    for item in items:
        if "redis" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def reset_rate_limits():
    """Лимиты (5 регистраций в час, 10 входов в минуту) живут в Redis и копятся между прогонами тестов, а все тесты
    приходят «с одного адреса» (testclient). Перед каждым тестом обнуляем счётчики этого адреса — боевые не трогаем."""
    from app import cache
    cache.reset_local()                                        # запасные счётчики в памяти — на случай запуска без Redis
    try:
        for pattern in ("rl:*:testclient", "rl:pwreset*"):     # pwreset — лимит проверок паспорта (по договору и по сотруднику)
            for key in cache.r().scan_iter(pattern):
                cache.r().delete(key)
    except Exception:
        pass
    yield
