# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL]
"""Миграции: применяет db/migrations/NNN_*.sql по порядку, каждую ровно один раз.

Какие уже применены — записано в таблице schema_migrations. Так база на любом сервере
доходит до одной и той же версии: не «я что-то руками добавил», а «применены 001…005».

Запуск (делает docker compose сам при каждом старте):  python -m scripts.migrate
"""
import os
import pathlib

from psycopg import sql

from scripts.common import owner_connect

DB_DIR = pathlib.Path(os.environ.get("DB_DIR", "/db"))


def ensure_role(cur, name: str, password: str) -> None:
    """Создаёт роль, если её нет, и выставляет пароль из .env (так смена пароля в .env тоже работает)."""
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (name,))
    if cur.fetchone() is None:
        cur.execute(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(name)))
        print(f"  роль {name} создана")
    # ALTER ROLE не принимает параметры %s, поэтому значение экранируем через sql.Literal
    cur.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(sql.Identifier(name), sql.Literal(password)))


def main() -> None:
    with owner_connect(autocommit=True) as conn, conn.cursor() as cur:
        print("Роли:")
        ensure_role(cur, os.environ["APP_USER"], os.environ["APP_PASSWORD"])
        ensure_role(cur, os.environ["REPORT_USER"], os.environ["REPORT_PASSWORD"])

        cur.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (
                         version    text PRIMARY KEY,
                         applied_at timestamptz NOT NULL DEFAULT now())""")
        cur.execute("SELECT version FROM schema_migrations")
        done = {r["version"] for r in cur.fetchall()}

        print("Миграции:")
        # В Docker файлы лежат в db/migrations/, в Kubernetes их кладёт ConfigMap плоским списком — понимаем оба
        mig_dir = DB_DIR / "migrations" if (DB_DIR / "migrations").is_dir() else DB_DIR
        for path in sorted(mig_dir.glob("[0-9]*.sql")):
            version = path.stem
            if version in done:
                print(f"  {version} — уже применена")
                continue
            # Вся миграция — одна транзакция: либо целиком, либо никак
            with conn.transaction():
                cur.execute(path.read_text(encoding="utf-8"))
                cur.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (version,))
            print(f"  {version} — применена")

        cur.execute((DB_DIR / "grants.sql").read_text(encoding="utf-8"))
        print("Права ролей обновлены (db/grants.sql). Готово.")


if __name__ == "__main__":
    main()
