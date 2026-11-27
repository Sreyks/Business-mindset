# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: пул соединений для сайта]
"""Пул соединений с базой для всего сайта.

Сами функции подключения лежат в папке db/ (файл db/functions.py): «такая-то база, такой-то логин, такой-то пароль».
Здесь мы просто вызываем их один раз и отдаём готовый пул остальным файлам.

Пример (из main.py):
    from .db import pool
    with pool.connection() as conn:                       # взяли соединение из пула
        rows = conn.execute("SELECT …", (значение,)).fetchall()
"""
from db.functions import conninfo, make_dsn, make_pool   # noqa: F401  (conninfo нужен скриптам и тестам)

# Сайт ходит в базу ТОЛЬКО под ролью asvt_app (минимум прав), не под владельцем.
# Роль создаётся в scripts/migrate.py, права ей раздаёт db/grants.sql.
pool = make_pool("APP_USER", "APP_PASSWORD")
