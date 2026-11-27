# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL]
"""Заполняет базу ВЫМЫШЛЕННЫМИ данными: абоненты, паспорта, договоры, история денег, заявки, вопросы-ответы.

Всё выдумано, и это видно сразу:
  паспорт серии 00xx, код подразделения 000-xxx, телефон +7 000…, почта @example.com, город «Примерск».

Деньги не «рисуются», а моделируются месяц за месяцем, как в настоящем биллинге:
  1-го числа списывается абонплата, абонент платит по своей привычке (аккуратный, «раз в полгода»,
  хаотичный, должник). Поэтому баланс всегда = сумма операций, и уравнение сходится до копейки.

Запуск:
  docker compose run --rm tools python -m scripts.seed_fake --count 100 --reset
  --seed 42  — то же число = те же люди (удобно для тестов и повторов)
"""
import argparse
import os
import calendar
import pathlib
import random
import secrets
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from argon2 import PasswordHasher

from scripts.common import owner_connect
from scripts.seed_extra import fill_extras
from scripts.seed_more import fill_more

TZ = ZoneInfo("Europe/Moscow")
OUT_DIR = pathlib.Path(os.environ.get("LOGINS_DIR", "/srv/data"))   # на ноутбуке: local/ (см. ops/local_env.py)
CITY = "г. Примерск"

# ── Справочники ───────────────────────────────────────────────────────────
TARIFFS = [  # код, название, Мбит/с, цена ₽, активен, доля абонентов
    ("INET100",  "Старт 100",   100,  550, True,  25),
    ("INET300",  "Дом 300",     300,  750, True,  35),
    ("INET500",  "Быстрый 500", 500,  950, True,  25),
    ("INET1000", "Гига 1000",  1000, 1290, True,  10),
    ("INET50",   "Архивный 50",  50,  450, False,  5),
]
SERVICES = [  # код, название, описание, цена ₽, вероятность подключения
    ("TV_BASE",   "ТВ «Базовый»",          "Пакет телеканалов",                 299, 0.30),
    ("TVBOX",     "ТВ-приставка",          "Аренда приставки",                  150, 0.25),
    ("ROUTER",    "Wi-Fi роутер",          "Аренда роутера",                    120, 0.30),
    ("ANTIVIRUS", "Антивирус",             "Защита для 3 устройств",             99, 0.15),
    ("STATIC_IP", "Внешний IP-адрес",      "Постоянный адрес в интернете",      200, 0.08),
]
STAFF = [  # логин, ФИО, роль
    ("admin",     "Администратор Ирина Смирнова", "admin"),
    ("operator1", "Оператор Алексей Петров",            "operator"),
    ("operator2", "Оператор Мария Орлова",              "operator"),
]

MALE = ["Александр", "Алексей", "Андрей", "Антон", "Артём", "Борис", "Вадим", "Василий", "Виктор",
        "Владимир", "Вячеслав", "Геннадий", "Георгий", "Григорий", "Денис", "Дмитрий", "Евгений",
        "Егор", "Иван", "Игорь", "Илья", "Кирилл", "Константин", "Максим", "Михаил", "Никита",
        "Николай", "Олег", "Павел", "Роман", "Сергей", "Станислав", "Степан", "Тимур", "Фёдор", "Юрий"]
FEMALE = ["Алёна", "Алина", "Анастасия", "Анна", "Валентина", "Валерия", "Вера", "Виктория", "Галина",
          "Дарья", "Евгения", "Екатерина", "Елена", "Елизавета", "Жанна", "Зоя", "Ирина", "Карина",
          "Ксения", "Лариса", "Людмила", "Любовь", "Маргарита", "Марина", "Мария", "Надежда",
          "Наталья", "Нина", "Оксана", "Ольга", "Полина", "Светлана", "София", "Татьяна", "Юлия"]
# имя отца → отчество (м, ж). Явный список: правила русских отчеств с исключениями.
FATHERS = [("Александр", "Александрович", "Александровна"), ("Алексей", "Алексеевич", "Алексеевна"),
           ("Андрей", "Андреевич", "Андреевна"), ("Борис", "Борисович", "Борисовна"),
           ("Василий", "Васильевич", "Васильевна"), ("Виктор", "Викторович", "Викторовна"),
           ("Владимир", "Владимирович", "Владимировна"), ("Геннадий", "Геннадьевич", "Геннадьевна"),
           ("Григорий", "Григорьевич", "Григорьевна"), ("Дмитрий", "Дмитриевич", "Дмитриевна"),
           ("Евгений", "Евгеньевич", "Евгеньевна"), ("Иван", "Иванович", "Ивановна"),
           ("Игорь", "Игоревич", "Игоревна"), ("Илья", "Ильич", "Ильинична"),
           ("Константин", "Константинович", "Константиновна"), ("Михаил", "Михайлович", "Михайловна"),
           ("Николай", "Николаевич", "Николаевна"), ("Олег", "Олегович", "Олеговна"),
           ("Павел", "Павлович", "Павловна"), ("Пётр", "Петрович", "Петровна"),
           ("Сергей", "Сергеевич", "Сергеевна"), ("Юрий", "Юрьевич", "Юрьевна"),
           ("Фёдор", "Фёдорович", "Фёдоровна"), ("Степан", "Степанович", "Степановна")]
SURNAMES = ["Иванов", "Смирнов", "Кузнецов", "Попов", "Васильев", "Петров", "Соколов", "Михайлов",
            "Новиков", "Фёдоров", "Морозов", "Волков", "Алексеев", "Лебедев", "Семёнов", "Егоров",
            "Павлов", "Козлов", "Степанов", "Николаев", "Орлов", "Андреев", "Макаров", "Никитин",
            "Захаров", "Зайцев", "Соловьёв", "Борисов", "Яковлев", "Григорьев", "Романов", "Воробьёв",
            "Сергеев", "Кузьмин", "Фролов", "Александров", "Дмитриев", "Королёв", "Гусев", "Киселёв",
            "Ильин", "Максимов", "Поляков", "Сорокин", "Виноградов", "Ковалёв", "Белов", "Медведев",
            "Антонов", "Тарасов", "Жуков", "Баранов", "Филиппов", "Комаров", "Давыдов", "Беляев",
            "Герасимов", "Богданов", "Осипов", "Сидоров", "Матвеев", "Титов", "Марков", "Миронов",
            "Крылов", "Куликов", "Карпов", "Власов", "Мельников", "Денисов", "Гаврилов", "Тихонов",
            "Покровский", "Вишневский", "Островский", "Ким", "Шевчук", "Бондаренко", "Ткаченко"]
STREETS = ["ул. Вымышленная", "ул. Тестовая", "пр. Лесной", "ул. Примерная", "ул. Сосновая",
           "ул. Речная", "ул. Солнечная", "пер. Тихий", "ул. Садовая", "ул. Лесная", "ул. Школьная",
           "ул. Полевая", "ул. Луговая", "пр. Строителей", "ул. Молодёжная", "ул. Северная"]
WORDS = ["kot", "les", "more", "dom", "luna", "zima", "leto", "reka", "gora", "sova", "lis",
         "yozh", "klen", "dub", "veter", "oblako", "zvezda", "pole", "most", "sad"]
PAY_TITLES = ["Оплата банковской картой", "Оплата через СБП", "Оплата в терминале",
              "Оплата в отделении банка", "Автоплатёж с карты"]
MONTHS = ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август",
          "сентябрь", "октябрь", "ноябрь", "декабрь"]

TRANSLIT = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
                    ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o",
                     "p", "r", "s", "t", "u", "f", "h", "ts", "ch", "sh", "sch", "", "y", "", "e", "yu", "ya"]))


def translit(s: str) -> str:
    return "".join(TRANSLIT.get(ch, ch) for ch in s.lower())


def female_surname(s: str) -> str:
    if s.endswith(("ов", "ев", "ёв", "ин", "ын")):
        return s + "а"
    if s.endswith("ский"):
        return s[:-4] + "ская"
    if s.endswith("цкий"):
        return s[:-4] + "цкая"
    return s   # Ким, Шевчук, Бондаренко — не склоняются по роду


def kop(rub: int) -> int:
    return rub * 100


def round_up(x_kop: int, step_rub: int) -> int:
    step = step_rub * 100
    return -(-x_kop // step) * step


def month_add(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, 1)


def at(d: date, rng: random.Random, h1: int = 8, h2: int = 23) -> datetime:
    return datetime(d.year, d.month, d.day, rng.randint(h1, h2 - 1), rng.randint(0, 59),
                    rng.randint(0, 59), tzinfo=TZ)


# ── Модель денег одного договора ──────────────────────────────────────────
@dataclass
class Sim:
    now: datetime
    ops: list = field(default_factory=list)   # (когда, вид, сумма_коп, заголовок, комментарий)
    bal: int = 0

    @property
    def last(self) -> datetime:
        return self.ops[-1][0] if self.ops else datetime(2000, 1, 1, tzinfo=TZ)

    def add(self, when: datetime, kind: str, amount: int, title: str, comment: str | None = None) -> bool:
        if when <= self.last or when > self.now:
            return False             # время только вперёд и не в будущем
        self.ops.append((when, kind, amount, title, comment))
        self.bal += amount
        return True


def simulate(rng: random.Random, now: datetime, signed: date, items: list, profile: str) -> tuple[list, str]:
    """items: [(название, цена_коп, с_какого_месяца)]. Возвращает операции и статус договора."""
    sim = Sim(now=now)
    pay_title = rng.choice(PAY_TITLES)          # у каждого свой привычный способ

    def fee(month: date) -> int:
        return sum(p for _, p, since in items if since <= month)

    def charge(month: date, when: datetime) -> None:
        for i, (name, price, since) in enumerate(items):
            if since <= month:
                sim.add(when + timedelta(seconds=i), "charge", -price,
                        f"{name} за {MONTHS[month.month - 1]} {month.year}")

    def pay(when: datetime, amount: int) -> None:
        if amount > 0 and sim.add(when, "payment", amount, pay_title):
            if rng.random() < 0.03:   # иногда банк проводит платёж дважды → потом возврат
                if sim.add(when + timedelta(minutes=1), "payment", amount, pay_title):
                    sim.add(when + timedelta(days=1, hours=2), "refund", -amount,
                            "Возврат ошибочного двойного платежа", "Банк провёл платёж дважды")

    # День подключения: первый платёж и абонплата за первый месяц
    first_month = date(signed.year, signed.month, 1)
    start = at(signed, rng, 10, 19)
    pay(start, round_up(fee(first_month), 100) + kop(rng.choice([0, 0, 100, 250, 500])))
    charge(first_month, start + timedelta(minutes=5))

    now_month = date(now.year, now.month, 1)
    stop_paying = month_add(now_month, -rng.choice([2, 3]))
    paused = False
    month = month_add(first_month, 1)
    while month <= now_month:
        prev = month_add(month, -1)
        need = fee(month)
        last_day_prev = calendar.monthrange(prev.year, prev.month)[1]
        before = at(date(prev.year, prev.month, rng.randint(20, min(28, last_day_prev))), rng)

        # 1) платёж «заранее», до 1-го числа
        if profile == "punctual" or (profile == "debtor" and month < stop_paying):
            if sim.bal < need:
                pay(before, round_up(need - sim.bal, 100) + kop(rng.choice([0, 0, 0, 100, 200])))
        elif profile == "bulk" and sim.bal < need:
            pay(before, round_up(need * rng.randint(3, 6), 500))

        # 2) 1-го числа — списание (должнику с долгом больше месяца — приостановка, без списаний)
        if profile == "debtor" and sim.bal < 0 and -sim.bal >= need:
            paused = True
        else:
            charge(month, datetime(month.year, month.month, 1, 0, 5, tzinfo=TZ))

        # 3) в течение месяца
        if profile == "chaotic" and rng.random() < 0.75:
            pay(at(date(month.year, month.month, rng.randint(2, 27)), rng),
                kop(rng.randrange(300, 1601, 50)))
        if rng.random() < 0.012:
            sim.add(at(date(month.year, month.month, rng.randint(3, 25)), rng), "correction",
                    round_up(need // rng.choice([5, 10]), 10), "Компенсация за перерыв связи",
                    "Авария на линии, связи не было 2 дня")
        month = month_add(month, 1)

    return sim.ops, ("paused" if paused else "active")


# ── Заполнение ────────────────────────────────────────────────────────────
def reset(cur) -> None:
    # Даже владельцу приходится ЯВНО снять защиту, чтобы стереть историю денег — так и задумано
    cur.execute("ALTER TABLE operations DISABLE TRIGGER operations_no_truncate")
    cur.execute("""TRUNCATE inquiries, notifications, usage_daily, audit_log, sessions, requests, operations, subscriber_accounts,
                            contract_services, passports, contracts, subscribers, staff, faq,
                            services, tariffs RESTART IDENTITY CASCADE""")
    cur.execute("ALTER TABLE operations ENABLE TRIGGER operations_no_truncate")


def password(rng: random.Random) -> str:
    return f"{rng.choice(WORDS)}-{rng.randint(1000, 9999)}"


def main() -> None:
    ap = argparse.ArgumentParser(description="Заполнение вымышленными данными")
    ap.add_argument("--count", type=int, default=100, help="сколько абонентов")
    ap.add_argument("--seed", type=int, default=None, help="зерно случайности (для повтора)")
    ap.add_argument("--reset", action="store_true", help="стереть всё и заполнить заново")
    args = ap.parse_args()

    key = os.environ.get("PASSPORT_KEY", "")
    if len(key) < 16:
        sys.exit("Нет PASSPORT_KEY в окружении (.env)")

    rng = random.Random(args.seed)
    # Пароли входа генерируются отдельно и по-настоящему случайно (не из --seed)
    prng = random.Random(secrets.randbits(64))
    hasher = PasswordHasher()
    now = datetime.now(TZ)
    today = now.date()

    with owner_connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) AS n FROM subscribers")
        if cur.fetchone()["n"] and not args.reset:
            sys.exit("В базе уже есть абоненты. Чтобы заполнить заново, добавьте --reset")
        if args.reset:
            reset(cur)
            print("База очищена")

        tariff_ids, weights = [], []
        for code, name, speed, price, active, share in TARIFFS:
            cur.execute("""INSERT INTO tariffs (code, name, speed_mbps, price_kop, active)
                           VALUES (%s, %s, %s, %s, %s) RETURNING id, code, name, price_kop""",
                        (code, name, speed, kop(price), active))
            tariff_ids.append(cur.fetchone())
            weights.append(share)
        services = []
        for code, name, descr, price, prob in SERVICES:
            cur.execute("""INSERT INTO services (code, name, description, price_kop)
                           VALUES (%s, %s, %s, %s) RETURNING id, name, price_kop""",
                        (code, name, descr, kop(price)))
            services.append((cur.fetchone(), prob))

        logins = []   # для файла ЛОГИНЫ-ДЕМО.md
        staff_ids = []
        for login, full_name, role in STAFF:
            pw = password(prng)
            cur.execute("""INSERT INTO staff (login, full_name, role, pass_hash)
                           VALUES (%s, %s, %s, %s) RETURNING id""",
                        (login, full_name, role, hasher.hash(pw)))
            staff_ids.append(cur.fetchone()["id"])
            logins.append(("staff", login, pw, full_name, role))

        numbers = set()
        profiles = ["punctual"] * 55 + ["bulk"] * 20 + ["chaotic"] * 15 + ["debtor"] * 10
        total_ops = 0
        contract_ids = []
        for i in range(args.count):
            sex = rng.choice("MF")
            surname = rng.choice(SURNAMES)
            father = rng.choice(FATHERS)
            if sex == "M":
                first, patr = rng.choice(MALE), father[1]
            else:
                first, surname, patr = rng.choice(FEMALE), female_surname(surname), father[2]
            birth = date(rng.randint(1950, 2005), rng.randint(1, 12), rng.randint(1, 28))
            phone = "+7000" + "".join(str(rng.randint(0, 9)) for _ in range(7))
            email = f"{translit(first)[:1]}.{translit(surname)}{rng.randint(1, 999)}@example.com"
            street = rng.choice(STREETS)
            address = f"{CITY}, {street}, д. {rng.randint(1, 120)}, кв. {rng.randint(1, 240)}"
            signed = today - timedelta(days=rng.randint(35, 730))

            cur.execute("""INSERT INTO subscribers (surname, first_name, patronymic, sex, birth_date,
                                                    phone, email, reg_address, created_at)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                        (surname, first, patr, sex, birth, phone, email, address, at(signed, rng, 9, 12)))
            sub_id = cur.fetchone()["id"]

            # Паспорт: выдан в 14, 20 или 45 лет — как по-настоящему меняют паспорт
            age = today.year - birth.year
            issued_age = 45 if age >= 46 else (20 if age >= 21 else 14)
            issued = date(birth.year + issued_age, birth.month, min(birth.day + rng.randint(0, 20), 28))
            cur.execute("SELECT passport_put(%s, %s, %s, %s, %s, %s, %s)",
                        (sub_id, f"00{rng.randint(10, 99)}", f"{rng.randint(0, 999999):06d}",
                         f"Отдел вымышленного МВД по Примерску № {rng.randint(1, 9)}", issued,
                         f"000-{rng.randint(100, 999)}", key))

            number = f"{rng.randint(100000, 999999)}"
            while number in numbers:
                number = f"{rng.randint(100000, 999999)}"
            numbers.add(number)
            tariff = rng.choices(tariff_ids, weights)[0]
            cur.execute("""INSERT INTO contracts (number, subscriber_id, service_address, tariff_id, signed_at)
                           VALUES (%s, %s, %s, %s, %s) RETURNING id""",
                        (number, sub_id, address, tariff["id"], signed))
            cid = cur.fetchone()["id"]
            contract_ids.append(cid)

            first_month = date(signed.year, signed.month, 1)
            items = [(f"Абонентская плата «{tariff['name']}»", tariff["price_kop"], first_month)]
            for svc, prob in services:
                if rng.random() < prob:
                    since = first_month if rng.random() < 0.8 else month_add(first_month, rng.randint(1, 6))
                    if since <= today:
                        items.append((svc["name"], svc["price_kop"], since))
                        cur.execute("INSERT INTO contract_services VALUES (%s, %s, %s)", (cid, svc["id"], since))

            ops, status = simulate(rng, now, signed, items, rng.choice(profiles))
            cur.executemany(
                """INSERT INTO operations (contract_id, happened_at, kind, amount_kop, title, comment, staff_id)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                [(cid, w, k, a, t, c, staff_ids[1] if k == "correction" else None) for w, k, a, t, c in ops])
            total_ops += len(ops)
            if status != "active":
                cur.execute("UPDATE contracts SET status = %s WHERE id = %s", (status, cid))

            pw = password(prng)
            cur.execute("INSERT INTO subscriber_accounts (contract_id, pass_hash) VALUES (%s, %s)",
                        (cid, hasher.hash(pw)))
            logins.append(("sub", number, pw, f"{surname} {first} {patr}", status))
            if (i + 1) % 20 == 0:
                print(f"  абонентов: {i + 1}")

        fill_requests(cur, rng, contract_ids, staff_ids, now)
        fill_faq(cur)
        fill_extras(cur, rng, now)
        fill_more(cur, rng, now)
        conn.commit()

        cur.execute("SELECT contract_id, balance_kop FROM v_balance")
        balances = {r["contract_id"]: r["balance_kop"] for r in cur.fetchall()}
        cur.execute("SELECT c.number, b.balance_kop FROM contracts c JOIN v_balance b ON b.contract_id = c.id")
        by_number = {r["number"]: r["balance_kop"] for r in cur.fetchall()}

    write_logins(logins, by_number)
    debt = sum(1 for b in balances.values() if b < 0)
    print(f"Готово: абонентов {args.count}, операций {total_ops}, должников {debt}.")
    # Штат (Глава, администраторы, отделы) и реалистичные долги — отдельными скриптами, чтобы одна команда давала всё
    from scripts import rebalance, seed_staff
    seed_staff.main()
    from scripts import make_developer
    make_developer.main()          # главный логин «Разработчик системы»
    rebalance.main()
    print("Логины и пароли входа: data/ЛОГИНЫ-ДЕМО.md")


def fill_requests(cur, rng, contract_ids, staff_ids, now) -> None:
    samples = [
        ("question", "Почему в этом месяце списали больше, чем обычно?",
         "Подключилась услуга, её плата добавилась к тарифу. Разбивка — в истории операций."),
        ("question", "Как узнать, до какого числа хватит денег?",
         "В кабинете под балансом написано, на сколько примерно дней хватит."),
        ("tariff_change", "Хочу перейти на тариф быстрее, с 1-го числа.",
         "Переход оформлен с 1-го числа следующего месяца."),
        ("pause", "Уезжаю на месяц, можно приостановить договор?",
         "Приостановка оформлена на 30 дней."),
        ("master", "Интернет пропадает по вечерам, нужен мастер.",
         "Мастер назначен, с вами свяжутся для выбора времени."),
        ("question", "Не приходит чек об оплате на почту.", None),
        ("master", "Перестал работать роутер, горит красная лампочка.", None),
        ("question", "Можно ли подключить ТВ без приставки?", None),
    ]
    for _ in range(max(10, len(contract_ids) // 3)):
        kind, body, answer = rng.choice(samples)
        created = now - timedelta(days=rng.randint(0, 120), hours=rng.randint(0, 23))
        if answer and rng.random() < 0.8:
            status = rng.choice(["done", "done", "done", "rejected"]) if created < now - timedelta(days=3) else "in_work"
            cur.execute("""INSERT INTO requests (contract_id, kind, body, status, answer, staff_id, created_at, answered_at)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                        (rng.choice(contract_ids), kind, body, status, answer, rng.choice(staff_ids[1:]),
                         created, created + timedelta(hours=rng.randint(1, 48)) if status != "in_work" else None))
        else:
            cur.execute("INSERT INTO requests (contract_id, kind, body, created_at) VALUES (%s, %s, %s, %s)",
                        (rng.choice(contract_ids), kind, body, created))


FAQ = [
    ("интернет", "Не работает интернет — что делать?",
     "1) Перезагрузите роутер: выключите из розетки на 30 секунд. 2) Проверьте баланс — при долге доступ приостанавливается. 3) Проверьте кабель. Не помогло — оставьте заявку «Вызов мастера».",
     "нет интернета пропал интернет не грузит"),
    ("интернет", "Медленный интернет — почему?",
     "Скорость тарифа — по кабелю. По Wi-Fi она ниже из-за стен и соседних сетей. Проверьте скорость по кабелю; если она сильно ниже тарифа — оставьте заявку.",
     "скорость тормозит медленно"),
    ("интернет", "Интернет пропадает по вечерам",
     "Вечером сеть загружена сильнее. Если связь именно обрывается — оставьте заявку «Вызов мастера» и укажите время.",
     "обрывы пропадает вечер"),
    ("интернет", "Как узнать пароль от Wi-Fi?",
     "Пароль обычно написан на наклейке снизу роутера. Если вы его меняли и забыли — сбросьте роутер кнопкой Reset.",
     "вайфай wifi пароль сети"),
    ("оплата", "Как пополнить баланс?",
     "Пополнить счёт можно в разделе «Оплата»: сумма сразу появляется в истории операций, а уведомление приходит в кабинет.",
     "оплатить пополнить заплатить деньги"),
    ("оплата", "Почему баланс отрицательный?",
     "Списание абонентской платы прошло 1-го числа, а платежа на нужную сумму ещё не было. Пополните баланс на сумму долга и платы за месяц.",
     "минус долг отрицательный"),
    ("оплата", "Откуда взялась цифра баланса?",
     "Баланс — это сумма всех операций: пополнения со знаком плюс, списания со знаком минус. Вся «формула» видна в блоке «Откуда этот баланс».",
     "уравнение формула почему такой баланс"),
    ("оплата", "Платёж прошёл два раза",
     "Лишний платёж вернётся отдельной строкой «Возврат». Если возврата нет больше 3 дней — оставьте заявку с датой платежа.",
     "двойной платеж дважды вернуть возврат"),
    ("оплата", "Когда списывается абонентская плата?",
     "1-го числа каждого месяца, за весь месяц вперёд. Тариф и каждая услуга — отдельными строками.",
     "списание абонплата число"),
    ("оплата", "На сколько дней хватит денег?",
     "Под балансом показано примерное число дней: баланс делим на месячную плату.",
     "хватит дней надолго"),
    ("тариф", "Как сменить тариф?",
     "Оставьте заявку «Смена тарифа». Новый тариф начнёт действовать с 1-го числа следующего месяца.",
     "сменить тариф поменять перейти"),
    ("тариф", "Что такое «Архивный» тариф?",
     "Тариф, который больше не подключают новым абонентам. Если он у вас — он продолжает работать, пока вы сами не смените.",
     "архивный старый тариф"),
    ("тариф", "Как отключить услугу?",
     "Оставьте заявку-вопрос с названием услуги. Плата перестанет списываться со следующего месяца.",
     "отключить услугу антивирус тв"),
    ("тариф", "Можно приостановить договор на время отъезда?",
     "Да, оставьте заявку «Приостановка». На время паузы абонентская плата не списывается.",
     "приостановить пауза уезжаю"),
    ("мастер", "Как вызвать мастера?",
     "Оставьте заявку «Вызов мастера» и опишите проблему. Оператор свяжется, чтобы выбрать время.",
     "мастер выезд специалист"),
    ("мастер", "Горит красная лампочка на роутере",
     "Обычно это значит, что нет сигнала по кабелю. Проверьте, что кабель плотно вставлен в порт WAN. Не помогло — вызовите мастера.",
     "красная лампочка роутер индикатор"),
    ("вход", "Какой у меня логин?",
     "Логин — номер договора, 6 цифр. Он написан в договоре и в шапке кабинета.",
     "логин номер договора войти"),
    ("вход", "Забыл пароль",
     "Если вы забыли пароль, обратитесь в поддержку — мы выдадим новый после проверки договора.",
     "забыл пароль восстановить"),
    ("вход", "Вход заблокирован после неверного пароля",
     "После 5 неверных попыток вход закрывается на 5 минут — это защита от подбора пароля. Подождите и попробуйте снова.",
     "заблокирован попытки не пускает"),
    ("договор", "Как поменять телефон или почту в договоре?",
     "Оставьте заявку-вопрос с новыми данными. Оператор проверит и внесёт изменения.",
     "телефон почта изменить данные"),
    ("договор", "Зачем оператору мой паспорт?",
     "Договор связи заключают по паспорту. Паспорт хранится зашифрованным, сотрудники видят его только при необходимости, и каждый просмотр записывается в журнал.",
     "паспорт данные зачем безопасность"),
    ("договор", "Как расторгнуть договор?",
     "Оставьте заявку-вопрос. Оператор подскажет, как вернуть арендованное оборудование и остаток денег.",
     "расторгнуть закрыть договор"),
]


def fill_faq(cur) -> None:
    cur.executemany("INSERT INTO faq (category, question, answer, keywords, sort) VALUES (%s, %s, %s, %s, %s)",
                    [(c, q, a, k, (i + 1) * 10) for i, (c, q, a, k) in enumerate(FAQ)])


def write_logins(logins: list, balances: dict) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    lines = ["# Логины входа АСВТ3", "",
             "Все люди и пароли **вымышленные**. Файл создан скриптом `seed_fake.py` и лежит только на сервере.",
             "При повторном заполнении (`--reset`) пароли меняются.", "",
             "## Сотрудники (страница /admin.html)", "", "| Логин | Пароль | Кто | Роль |", "|---|---|---|---|"]
    for kind, login, pw, name, role in logins:
        if kind == "staff":
            lines.append(f"| `{login}` | `{pw}` | {name} | {role} |")
    lines += ["", "## Абоненты (логин = номер договора)", "",
              "| Договор | Пароль | ФИО | Баланс, ₽ | Статус |", "|---|---|---|---|---|"]
    for kind, login, pw, name, status in logins:
        if kind == "sub":
            lines.append(f"| `{login}` | `{pw}` | {name} | {balances[login] / 100:.2f} | {status} |")
    path = OUT_DIR / "ЛОГИНЫ-ДЕМО.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass      # на папке Windows, подключённой в Docker, права не меняются — не страшно


if __name__ == "__main__":
    main()
