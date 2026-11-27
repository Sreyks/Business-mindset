# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL]
"""Общее для служебных скриптов: подключение под владельцем базы (asvt_owner)."""
import time

import psycopg
from psycopg.rows import dict_row

from app.db import conninfo


def owner_connect(autocommit: bool = False, attempts: int = 30) -> psycopg.Connection:
    """Подключается владельцем. Ждёт, пока база проснётся (после старта контейнера ей нужно пару секунд)."""
    for i in range(attempts):
        try:
            return psycopg.connect(conninfo("OWNER_USER", "OWNER_PASSWORD"),
                                   autocommit=autocommit, row_factory=dict_row)
        except psycopg.OperationalError:
            if i == attempts - 1:
                raise
            time.sleep(1)
    raise RuntimeError("unreachable")
