# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: сотрудники, роли, права]
"""Заводит главный логин «Разработчик системы» (роль root): всё разрешено, управляет всеми, включая Главу.

Логин — `developer`. Пароль выдаётся один раз и пишется в ЛОГИНЫ-ДЕМО.md (в базе лежит только хэш). Повторный запуск безопасен:
если разработчик уже есть, ничего не меняется. Забыли пароль — `python -m scripts.make_developer --reset`.

Запуск: python -m scripts.make_developer
"""
import os
import pathlib
import secrets
import sys

from argon2 import PasswordHasher

from scripts.common import owner_connect

LOGIN = "developer"
MARK = "<!-- developer-seed -->"


def main(reset: bool = False) -> str | None:
    pw = secrets.token_urlsafe(12)          # длинный случайный пароль (16 знаков): это главный ключ от всей системы
    with owner_connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM staff WHERE login = %s", (LOGIN,))
        row = cur.fetchone()
        if row and not reset:
            print(f"  разработчик `{LOGIN}` уже есть — пропускаю (пароль сменить: --reset)")
            return None
        h = PasswordHasher().hash(pw)
        if row:
            cur.execute("UPDATE staff SET pass_hash = %s, failed_attempts = 0, locked_until = NULL, active = true WHERE id = %s", (h, row["id"]))
        else:
            cur.execute("SELECT id FROM staff WHERE login = 'admin'")
            boss = cur.fetchone()
            cur.execute("""INSERT INTO staff (login, full_name, role, title, pass_hash, created_by, department)
                           VALUES (%s, 'Разработчик системы', 'root', 'Разработчик — полный доступ', %s, %s, 'dev')""",
                        (LOGIN, h, boss["id"] if boss else None))
        conn.commit()
    dirs = {pathlib.Path(os.environ.get("LOGINS_DIR", "/srv/data")), pathlib.Path(__file__).resolve().parents[2] / "data"}
    block = (f"{MARK}\n## Разработчик системы — главный логин (страница /admin)\n\n"
             "Роль `root`: ВСЕ права (и будущие тоже), управляет всеми сотрудниками, включая Главу, раздаёт права ролям.\n\n"
             f"| Логин | Пароль |\n|---|---|\n| `{LOGIN}` | `{pw}` |\n\n")
    for d in dirs:
        path = d / "ЛОГИНЫ-ДЕМО.md"
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        if MARK in text:                    # заменить свой прежний блок
            start = text.index(MARK)
            nxt = text.find("\n## ", start + len(MARK))
            text = text[:start] + (text[nxt + 1:] if nxt != -1 else "")
        staff_mark = "<!-- staff-seed -->"  # блок штата перезаписывается целиком — свой блок кладём ДО него, чтобы он не пропал
        text = text.replace(staff_mark, block + staff_mark, 1) if staff_mark in text else text.rstrip() + "\n\n" + block
        path.write_text(text, encoding="utf-8")
        print(f"  пароль разработчика записан в {path}")
    return pw


if __name__ == "__main__":
    main(reset="--reset" in sys.argv)
    sys.exit(0)
