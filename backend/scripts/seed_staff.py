# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL]
"""Штат вымышленной компании: Глава, администраторы и отделы (колл-центр, биллинг, продажи, техподдержка, разработка).

Три прежних сотрудника (admin, operator1, operator2) остаются с теми же паролями — им только проставляются должности.
Остальным выдаются случайные пароли; они пишутся в ЛОГИНЫ-ДЕМО.md (в базе лежат только хэши).
Повторный запуск безопасен: существующие логины пропускаются.

Запуск: python -m scripts.seed_staff
"""
import os
import pathlib
import secrets

from argon2 import PasswordHasher

from scripts.common import owner_connect

WORDS = ["kot", "les", "more", "dom", "luna", "zima", "leto", "reka", "gora", "sova", "lis", "yozh", "klen", "dub", "veter", "sad"]

# (логин, ФИО, роль, должность). ФИО выдуманы.
STAFF = [
    ("owner",     "Соколов Виктор Андреевич",     "owner",    "Глава компании"),
    ("admin2",    "Белова Анна Сергеевна",        "admin",    "Директор по клиентскому сервису"),
    ("admin3",    "Громов Павел Игоревич",        "admin",    "Директор по технике"),
    ("dev1",      "Лазарев Кирилл Олегович",      "dev",      "Ведущий разработчик"),
    ("dev2",      "Ершова Татьяна Николаевна",    "dev",      "Разработчик backend"),
    ("dev3",      "Мартынов Никита Валерьевич",   "dev",      "DevOps-инженер"),
    ("billing1",  "Фролова Ольга Дмитриевна",     "billing",  "Главный специалист биллинга"),
    ("billing2",  "Рябов Станислав Юрьевич",      "billing",  "Специалист биллинга"),
    ("billing3",  "Комарова Людмила Петровна",    "billing",  "Специалист биллинга"),
    ("operator3", "Зимина Ирина Александровна",   "operator", "Старший оператор"),
    ("operator4", "Носов Андрей Борисович",       "operator", "Оператор колл-центра"),
    ("operator5", "Миронова Ксения Викторовна",   "operator", "Оператор колл-центра"),
    ("operator6", "Лисин Павел Артёмович",        "operator", "Оператор колл-центра"),
    ("operator7", "Сафонова Юлия Романовна",      "operator", "Оператор колл-центра"),
    ("operator8", "Блинов Олег Станиславович",    "operator", "Оператор колл-центра"),
    ("operator9", "Нестерова Полина Егоровна",    "operator", "Оператор колл-центра"),
    ("operator10", "Смолин Егор Кириллович",      "operator", "Оператор колл-центра"),
    ("sales1",    "Тихонова Елена Максимовна",    "sales",    "Руководитель отдела продаж"),
    ("sales2",    "Орлов Дмитрий Анатольевич",    "sales",    "Менеджер по продажам"),
    ("sales3",    "Козлова Анна Васильевна",      "sales",    "Менеджер по продажам"),
    ("sales4",    "Волков Сергей Геннадьевич",    "sales",    "Менеджер по продажам"),
    ("tech1",     "Цветков Алексей Павлович",     "tech",     "Старший инженер техподдержки"),
    ("tech2",     "Баженов Игорь Леонидович",     "tech",     "Инженер техподдержки"),
    ("tech3",     "Крылова Мария Сергеевна",      "tech",     "Инженер техподдержки"),
    ("tech4",     "Гусев Владимир Ильич",         "tech",     "Монтажник-мастер"),
    ("tech5",     "Шилова Алёна Игоревна",        "tech",     "Монтажник-мастер"),
    ("tech6",     "Пестова Дарья Андреевна",      "tech",     "Диспетчер выездов"),
]
OLD_TITLES = {"admin": "Администратор системы", "operator1": "Оператор колл-центра", "operator2": "Оператор колл-центра"}
MARK = "<!-- staff-seed -->"


def main() -> None:
    hasher = PasswordHasher()
    created = []
    with owner_connect() as conn, conn.cursor() as cur:
        for login, title in OLD_TITLES.items():
            cur.execute("UPDATE staff SET title = %s WHERE login = %s AND title IS NULL", (title, login))
        cur.execute("SELECT login FROM staff")
        have = {r["login"] for r in cur.fetchall()}
        cur.execute("SELECT id FROM staff WHERE login = 'admin'")
        boss = cur.fetchone()
        for login, name, role, title in STAFF:
            if login in have:
                continue
            pw = f"{secrets.choice(WORDS)}-{secrets.randbelow(9000) + 1000}"
            dep = {"owner": "management", "admin": "management", "dev": "dev", "billing": "billing",
                   "operator": "callcenter", "sales": "sales", "tech": "support"}[role]
            cur.execute("""INSERT INTO staff (login, full_name, role, title, pass_hash, created_by, department)
                           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                        (login, name, role, title, hasher.hash(pw), boss["id"] if boss else None, dep))
            created.append((login, pw, name, role, title))
        # рабочие телефоны (выдуманные): мастер и операторы должны быть доступны абоненту по номеру
        cur.execute("UPDATE staff SET phone = '+7999000' || lpad(id::text, 4, '0') WHERE phone IS NULL")
        conn.commit()
        cur.execute("SELECT role, count(*) AS n FROM staff GROUP BY role")
        total = {r["role"]: r["n"] for r in cur.fetchall()}
    print(f"  сотрудников добавлено: {len(created)}; по ролям: {total}")

    dirs = {pathlib.Path(os.environ.get("LOGINS_DIR", "/srv/data"))}
    dirs.add(pathlib.Path(__file__).resolve().parents[2] / "data")
    for d in dirs:
        path = d / "ЛОГИНЫ-ДЕМО.md"
        if not path.exists() or not created:
            continue
        text = path.read_text(encoding="utf-8")
        if MARK in text:
            text = text[:text.index(MARK)].rstrip() + "\n"
        rows = "\n".join(f"| `{lg}` | `{pw}` | {nm} | {rl} | {tt} |" for lg, pw, nm, rl, tt in created)
        text += (f"\n{MARK}\n## Сотрудники по ролям (страница /admin)\n\n"
                 "Прежние `admin`, `operator1`, `operator2` работают как раньше. Права каждой роли — в админке, раздел «Роли и права».\n\n"
                 "| Логин | Пароль | ФИО | Роль | Должность |\n|---|---|---|---|---|\n" + rows + "\n")
        path.write_text(text, encoding="utf-8")
        print(f"  логины записаны в {path}")


if __name__ == "__main__":
    main()
