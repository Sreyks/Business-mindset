# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL]
"""Вторая очередь вымышленных данных: описания тарифов, трафик по дням, старые уведомления.
Вызывается из seed_fake.py после основной части (в той же транзакции)."""
from datetime import timedelta

TARIFF_TEXT = {
    "INET50":   "Для почты и видео в хорошем качестве. Тариф снят с продажи.",
    "INET100":  "Для одного-двух человек: видео, учёба, звонки.",
    "INET300":  "Семейный выбор: несколько экранов и онлайн-игры без задержек.",
    "INET500":  "Для больших файлов, стриминга и умного дома.",
    "INET1000": "Максимум скорости: работа с облаком, 4K и всё сразу.",
}

NEWS = [
    ("news", "Плановые работы на сети", "В ночь на пятницу с 02:00 до 04:00 возможны короткие перерывы связи."),
    ("news", "Новый способ оплаты", "Теперь пополнять счёт можно по QR-коду из любого банковского приложения."),
    ("news", "Спасибо, что с нами", "Мы обновили личный кабинет: он стал проще и быстрее. Расскажите, как вам."),
    ("news", "Бонус для постоянных абонентов", "Каждый шестой месяц без пропусков — скидка 10% на абонентскую плату."),
]


def fill_extras(cur, rng, now) -> None:
    for code, text in TARIFF_TEXT.items():
        cur.execute("UPDATE tariffs SET description = %s WHERE code = %s", (text, code))

    cur.execute("SELECT c.id, t.speed_mbps, c.status FROM contracts c JOIN tariffs t ON t.id = c.tariff_id")
    contracts = cur.fetchall()
    today = now.date()

    usage, notes = [], []
    for c in contracts:
        # Аппетит абонента: от 0.6 до 2.2 «нормы», растёт со скоростью тарифа
        appetite = rng.uniform(0.6, 2.2) * (0.7 + c["speed_mbps"] / 600)
        for back in range(45, 0, -1):
            day = today - timedelta(days=back)
            weekend = 1.45 if day.weekday() >= 5 else 1.0
            spike = rng.choice([1, 1, 1, 1, 2.4]) if rng.random() < 0.08 else 1
            down = max(0.2, rng.gauss(6.5, 2.2)) * appetite * weekend * spike
            up = down * rng.uniform(0.05, 0.18)
            if c["status"] == "paused":
                down, up = 0.0, 0.0
            usage.append((c["id"], day, round(down, 2), round(up, 2)))

        for kind, title, body in rng.sample(NEWS, rng.randint(1, 3)):
            when = now - timedelta(days=rng.randint(1, 25), hours=rng.randint(0, 12))
            read = when + timedelta(hours=rng.randint(1, 40)) if rng.random() < 0.7 else None
            notes.append((c["id"], kind, title, body, when, read))

    cur.executemany("INSERT INTO usage_daily VALUES (%s, %s, %s, %s)", usage)
    cur.executemany(
        """INSERT INTO notifications (contract_id, kind, title, body, created_at, read_at)
           VALUES (%s, %s, %s, %s, %s, %s)""", notes)
    print(f"  трафик: {len(usage)} строк, уведомления: {len(notes)}")
