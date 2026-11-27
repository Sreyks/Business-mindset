# functions.py — связь Python с PostgreSQL: три функции.
#   make_dsn  — собрать «строку подключения» (хост, порт, база, логин, пароль)
#   conninfo  — то же, но логин и пароль берёт из .env по названиям переменных
#   make_pool — пул соединений (несколько заранее открытых линий к базе)
# app/db.py вызывает make_pool и отдаёт пул остальному проекту.

import os

from psycopg.conninfo import make_conninfo   # собирает строку подключения
from psycopg.rows import dict_row            # строки из базы — словарями
from psycopg_pool import ConnectionPool      # пул соединений


def make_dsn(dbname: str, user: str, password: str, host: str | None = None, port: str | None = None) -> str:
    """Строка подключения к PostgreSQL."""
    return make_conninfo(
        host=host or os.environ.get("DB_HOST", "db"),      # в Docker — «db», на ноутбуке 127.0.0.1
        port=port or os.environ.get("DB_PORT", "5432"),    # на ноутбуке 5433
        dbname=dbname,
        user=user,
        password=password,
        application_name="asvt",   # имя соединения в логах PostgreSQL
    )


def conninfo(user_var: str, password_var: str) -> str:
    """Строка подключения из .env. user_var и password_var — НАЗВАНИЯ переменных, не значения."""
    return make_dsn(os.environ["POSTGRES_DB"], os.environ[user_var], os.environ[password_var])   # нет переменной — сразу ошибка


def make_pool(user_var: str = "APP_USER", password_var: str = "APP_PASSWORD",
              min_size: int = 1, max_size: int = 8) -> ConnectionPool:
    """Пул соединений под ролью сайта (APP_USER), не владельца."""
    return ConnectionPool(
        conninfo=conninfo(user_var, password_var) if password_var in os.environ else "",   # без пароля — пусто (тесты без базы)
        kwargs={"row_factory": dict_row},   # row["balance_kop"]
        min_size=min_size,                  # минимум готовых соединений
        max_size=max_size,                  # максимум одновременно
        open=False,                         # откроет main.py при старте
    )
