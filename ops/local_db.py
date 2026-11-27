"""Первая настройка своего PostgreSQL на ноутбуке (порт 5433): роль-владелец и база asvt.
Запуск из папки ASVT:  .venv/Scripts/python ops/local_db.py
Дальше:  python -m scripts.migrate  и  python -m scripts.seed_fake --count 100 --reset  (см. ops/local_up.bat)."""
import pathlib
import sys

import psycopg
from psycopg import sql

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from local_env import ROOT, load  # noqa: E402

env = load()
su_pass = (ROOT / "local" / "pg.pw").read_text().strip()
with psycopg.connect(host="127.0.0.1", port=5433, user="postgres", password=su_pass,
                     dbname="postgres", autocommit=True) as conn:
    owner, db = env["OWNER_USER"], env["POSTGRES_DB"]
    if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (owner,)).fetchone():
        conn.execute(sql.SQL("CREATE ROLE {} LOGIN CREATEROLE").format(sql.Identifier(owner)))
    conn.execute(sql.SQL("ALTER ROLE {} CREATEROLE").format(sql.Identifier(owner)))
    conn.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(sql.Identifier(owner), sql.Literal(env["OWNER_PASSWORD"])))
    if not conn.execute("SELECT 1 FROM pg_database WHERE datname=%s", (db,)).fetchone():
        conn.execute(sql.SQL("CREATE DATABASE {} OWNER {}").format(sql.Identifier(db), sql.Identifier(owner)))
    print(f"Готово: роль {owner} и база {db} на 127.0.0.1:5433")
