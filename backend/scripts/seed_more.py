# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL]
"""Третья очередь вымышленных данных: обращения гостей (таблица inquiries) и много заявок абонентов.

Что добавляет:
  • ~90 обращений гостей: подключение, проверка адреса, вопросы, «перезвоните»; разные статусы и даты;
  • ~200 заявок абонентов (requests) с разными видами, статусами и ответами операторов.

Пароли и людей НЕ трогает — только дописывает. Вызывается из seed_fake.py и отдельно:
  python -m scripts.seed_more            # добавить, если обращений меньше 90
  python -m scripts.seed_more --force    # добавить ещё раз
Телефоны вымышленные: +7 000 …, почта @example.com.
"""
import argparse
import random
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from scripts.common import owner_connect

TZ = ZoneInfo("Europe/Moscow")

NAMES = ["Анна Козлова", "Дмитрий Орлов", "Елена Тихонова", "Сергей Волков", "Ольга Фролова", "Максим Белов",
         "Наталья Куликова", "Артём Громов", "Ирина Зимина", "Павел Лисин", "Татьяна Ершова", "Никита Мартынов",
         "Юлия Сафонова", "Роман Дьячков", "Виктория Рогова", "Алексей Цветков", "Светлана Ильина", "Игорь Баженов",
         "Мария Крылова", "Владимир Гусев", "Полина Нестерова", "Егор Смолин", "Алёна Шилова", "Кирилл Лазарев",
         "Дарья Пестова", "Андрей Носов", "Ксения Миронова", "Олег Блинов", "Людмила Комарова", "Станислав Рябов"]
STREETS = ["ул. Вымышленная", "ул. Тестовая", "пр. Лесной", "ул. Примерная", "ул. Сосновая", "ул. Речная",
           "ул. Солнечная", "ул. Садовая", "ул. Школьная", "ул. Полевая", "пр. Строителей", "ул. Северная"]
TARIFF_NAMES = ["Старт 100", "Дом 300", "Быстрый 500", "Гига 1000"]

# (вид, шаблон текста, итог оператора для обработанных)
KINDS = [
    ("connect", "Хочу подключить тариф «{t}». Адрес: г. Примерск, {s}, {n}.",
     ["Перезвонили, договорились о визите мастера.", "Подключение запланировано, клиент подтвердил время.", "Клиент передумал, оставили в архиве."]),
    ("address", "Проверка адреса: г. Примерск, {s}, {n}.",
     ["Адрес в зоне покрытия, клиенту сообщили условия.", "Технической возможности пока нет, поставили в очередь на расширение сети.", "Подключение возможно по кабелю, отправили предложение."]),
    ("contact", "{q}", ["Ответили по телефону.", "Отправили ответ на почту.", "Вопрос решён, клиент доволен."]),
    ("callback", "Перезвоните, пожалуйста, нужна консультация по тарифам.",
     ["Перезвонили, консультация проведена.", "Не дозвонились дважды, написали в мессенджер."]),
]
QUESTIONS = ["Есть ли у вас безлимитный интернет для дачи?", "Можно ли подключить интернет в офис на 10 компьютеров?",
             "Сколько стоит переезд подключения на новый адрес?", "Как работает аренда роутера и что при поломке?",
             "Можно ли оплатить за год вперёд со скидкой?", "Подскажите, как подключить ТВ-приставку к моему тарифу.",
             "Работаете ли вы по выходным?", "Нужен ли паспорт для заключения договора?",
             "Можно ли оформить договор на родителя, если я живу в другом городе?"]

REQ_SAMPLES = [
    ("question", "Почему в этом месяце списали больше обычного?", "Подключилась услуга, её плата добавилась к тарифу. Разбивка — в истории операций."),
    ("question", "Как отключить антивирус?", "Антивирус отключён, плата перестанет списываться со следующего месяца."),
    ("question", "Не приходит чек об оплате на почту.", "Проверили настройки уведомлений, чек отправлен повторно."),
    ("question", "Можно ли подключить ТВ без приставки?", "Да, пакет можно смотреть в приложении на телевизоре со Smart TV."),
    ("question", "Как узнать пароль от Wi-Fi?", "Пароль указан на наклейке снизу роутера; при сбросе кнопкой Reset вернутся заводские настройки."),
    ("tariff_change", "Хочу перейти на тариф быстрее.", "Переход оформлен с 1-го числа следующего месяца."),
    ("tariff_change", "Хочу перейти на тариф дешевле, скорость не нужна.", "Тариф изменён с 1-го числа следующего месяца."),
    ("tariff_change", "Перейти на «Гига 1000», купил новый роутер.", "Подключено, перезагрузите роутер для новой скорости."),
    ("pause", "Уезжаю на месяц, можно приостановить договор?", "Приостановка оформлена на 30 дней."),
    ("pause", "Приостановите договор на время ремонта.", "Договор приостановлен, плата на время паузы не списывается."),
    ("master", "Интернет пропадает по вечерам, нужен мастер.", "Мастер назначен, с вами свяжутся для выбора времени."),
    ("master", "Перестал работать роутер, горит красная лампочка.", "Роутер заменён на исправный, акт подписан."),
    ("master", "Нужно перенести розетку интернета в другую комнату.", "Работы выполнены, кабель проложен в кабель-канале."),
    ("master", "Медленный интернет по Wi-Fi в дальней комнате.", "Рекомендовали усилитель сигнала, настроили роутер."),
]


def phone(rng: random.Random) -> str:
    return "+7000" + "".join(str(rng.randint(0, 9)) for _ in range(7))


def fill_inquiries(cur, rng: random.Random, now: datetime, staff_ids: list[int], count: int = 90) -> int:
    for _ in range(count):
        kind, tpl, outcomes = rng.choice(KINDS)
        name = rng.choice(NAMES)
        text = tpl.format(t=rng.choice(TARIFF_NAMES), s=rng.choice(STREETS), n=rng.randint(1, 80), q=rng.choice(QUESTIONS))
        has_phone = kind != "contact" or rng.random() < 0.5
        tel = phone(rng) if has_phone else None
        mail = None if (has_phone and rng.random() < 0.8) else f"guest{rng.randint(100, 9999)}@example.com"
        if tel is None and mail is None:
            mail = f"guest{rng.randint(100, 9999)}@example.com"
        created = now - timedelta(days=rng.randint(0, 60), hours=rng.randint(0, 23), minutes=rng.randint(0, 59))
        age_days = (now - created).days
        roll = rng.random()
        if age_days < 2 and roll < 0.6:
            status, answer, who, done_at = "new", None, None, None
        elif age_days < 5 and roll < 0.5:
            status, answer, who, done_at = "in_work", "Взяли в работу, ждём клиента.", rng.choice(staff_ids), None
        else:
            status = "rejected" if rng.random() < 0.1 else "done"
            answer = "Дубль обращения, объединили с предыдущим." if status == "rejected" else rng.choice(outcomes)
            who, done_at = rng.choice(staff_ids), created + timedelta(hours=rng.randint(1, 30))
            if done_at > now:
                done_at = now
        cur.execute(
            """INSERT INTO inquiries (kind, name, phone, email, body, status, answer, staff_id, created_at, answered_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (kind, name, tel, mail, text, status, answer, who, created, done_at))
    return count


def fill_more_requests(cur, rng: random.Random, now: datetime, contract_ids: list[int], staff_ids: list[int], count: int = 200) -> int:
    for _ in range(count):
        kind, body, answer = rng.choice(REQ_SAMPLES)
        created = now - timedelta(days=rng.randint(0, 150), hours=rng.randint(0, 23))
        age = (now - created).days
        roll = rng.random()
        if age < 2 and roll < 0.7:
            status, ans, who, done_at = "new", None, None, None
        elif age < 6 and roll < 0.5:
            status, ans, who, done_at = "in_work", "Принято в работу.", rng.choice(staff_ids), None
        else:
            status = "rejected" if rng.random() < 0.08 else "done"
            ans = "Заявка отклонена: по этому договору действует ограничение, свяжитесь с оператором." if status == "rejected" else answer
            who, done_at = rng.choice(staff_ids), min(now, created + timedelta(hours=rng.randint(1, 72)))
        cur.execute(
            """INSERT INTO requests (contract_id, kind, body, status, answer, staff_id, created_at, answered_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (rng.choice(contract_ids), kind, body, status, ans, who, created, done_at))
    return count


def fill_more(cur, rng: random.Random, now: datetime) -> None:
    cur.execute("SELECT id FROM staff WHERE role = 'operator' ORDER BY id")
    staff_ids = [r["id"] for r in cur.fetchall()]
    cur.execute("SELECT id FROM contracts")
    contract_ids = [r["id"] for r in cur.fetchall()]
    a = fill_inquiries(cur, rng, now, staff_ids)
    b = fill_more_requests(cur, rng, now, contract_ids, staff_ids)
    print(f"  обращения гостей: {a}, дополнительные заявки: {b}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Дописать обращения гостей и заявки")
    ap.add_argument("--force", action="store_true", help="добавить, даже если обращения уже есть")
    ap.add_argument("--seed", type=int, default=None)
    args = ap.parse_args()
    with owner_connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) AS n FROM inquiries")
        if cur.fetchone()["n"] >= 90 and not args.force:
            sys.exit("Обращения уже есть. Для повторного добавления: --force")
        fill_more(cur, random.Random(args.seed), datetime.now(TZ))
        conn.commit()


if __name__ == "__main__":
    main()
