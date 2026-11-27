# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: приём CSV и статистика]
"""Статистика по CSV с платежами — чистая функция без базы и без FastAPI (поэтому её легко тестировать).

Формат файла (первая строка — заголовок, разделитель «;» или «,»):
    contract;date;amount_rub
    030984;2026-11-02;500
    030984;2026-11-09;1 250,50

Правила: договор — ровно 6 цифр и существует; дата — ГГГГ-ММ-ДД; сумма — больше нуля и не больше 1 000 000 ₽.
Плохие строки не ломают загрузку: они считаются и показываются с номером строки.
Деньги считаем в копейках целыми числами (Decimal → int), как и в базе: никакого float.
"""
# ══ КАК ЧИТАТЬ ЭТОТ ФАЙЛ ═══════════════════════════════════════════════════════
# Задача: на вход — байты CSV-файла, на выход — словарь со статистикой. Больше ничего: ни базы, ни сайта.
# Так специально: «чистую» функцию легко проверить тестом (tests/test_csv.py) и легко объяснить.
# Алгоритм: 1) проверить файл целиком → 2) пройти по строкам → 3) плохие строки считать, хорошие копить → 4) посчитать итоги.

import csv                          # встроенный разбор CSV (учитывает кавычки и разделители)
import io                           # io.StringIO — превращает текст в «файлоподобный» объект для csv
import statistics                   # встроенная статистика: нам нужна медиана
from collections import Counter, defaultdict
#   Counter     — словарь-счётчик: сколько раз встретилась каждая причина ошибки
#   defaultdict — словарь, у которого отсутствующий ключ сразу равен 0 (удобно копить суммы по договорам)
from datetime import date           # проверка и разбор даты
from decimal import Decimal, InvalidOperation   # точные числа для денег (float для денег нельзя: 0.1+0.2 ≠ 0.3)

MAX_BYTES = 2_000_000          # больше 2 МБ не принимаем
MAX_ERRORS_SHOWN = 20          # в ответ кладём не больше 20 примеров ошибок
MAX_KOP = 1_000_000 * 100
HEADER = ("contract", "date", "amount_rub")


class CsvError(ValueError):
    """Файл целиком непригоден (не тот заголовок, пустой, слишком большой)."""


def _to_kop(text: str) -> int:
    clean = text.replace(" ", "").replace(" ", "").replace(",", ".")
    try:
        value = Decimal(clean)
    except InvalidOperation:
        raise ValueError("сумма не число")
    kop = int((value * 100).to_integral_value())
    if kop <= 0:
        raise ValueError("сумма должна быть больше нуля")
    if kop > MAX_KOP:
        raise ValueError("сумма больше 1 000 000 ₽")
    return kop


def analyze(raw: bytes, known_contracts: set[str]) -> dict:
    """Читает CSV и возвращает статистику (словарь, который уйдёт в JSON и в колонку stats)."""
    # ШАГ 1. Проверки файла ЦЕЛИКОМ. Любая из них останавливает всё (raise = «бросить ошибку»).
    # API потом превратит CsvError в ответ 422 с этим текстом.
    if len(raw) > MAX_BYTES:
        raise CsvError("Файл больше 2 МБ")
    try:
        text = raw.decode("utf-8-sig")             # utf-8-sig убирает «метку» BOM, которую ставит Excel
    except UnicodeDecodeError:
        raise CsvError("Файл не в кодировке UTF-8")
    if not text.strip():
        raise CsvError("Файл пустой")

    delimiter = ";" if text.splitlines()[0].count(";") >= text.splitlines()[0].count(",") else ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    first = next(reader)
    if tuple(c.strip().lower() for c in first) != HEADER:
        raise CsvError(f"Первая строка должна быть: {';'.join(HEADER)}")

    # ШАГ 2. Заготовки для накопления. Все суммы — в КОПЕЙКАХ (целые числа).
    amounts: list[int] = []         # сумма каждой хорошей строки — по ним считаем среднее, медиану, мин и макс
    per_contract: dict[str, int] = defaultdict(int)
    per_month: dict[str, int] = defaultdict(int)
    errors: list[dict] = []
    bad_reasons: Counter = Counter()
    total_rows = 0

    # ШАГ 3. Идём по строкам файла. enumerate(..., start=2) даёт номер строки как в Excel (у заголовка номер 1).
    # Внутри try: любая плохая строка бросает ValueError, мы его ловим в except, считаем и идём к СЛЕДУЮЩЕЙ строке
    # (continue). Поэтому одна плохая строка не ломает загрузку всего файла.
    for line_no, row in enumerate(reader, start=2):     # у заголовка номер 1, данные с 2
        if not any(cell.strip() for cell in row):
            continue                                    # пустые строки пропускаем молча
        total_rows += 1
        try:
            if len(row) != 3:
                raise ValueError("ожидалось три столбца")
            number, day, amount = (c.strip() for c in row)
            if len(number) != 6 or not number.isdigit():
                raise ValueError("договор — ровно 6 цифр")
            if number not in known_contracts:
                raise ValueError("такого договора нет")
            try:
                parsed_day = date.fromisoformat(day)
            except ValueError:
                raise ValueError("дата должна быть ГГГГ-ММ-ДД")
            kop = _to_kop(amount)
        except ValueError as exc:
            bad_reasons[str(exc)] += 1
            if len(errors) < MAX_ERRORS_SHOWN:
                errors.append({"line": line_no, "reason": str(exc)})
            continue
        amounts.append(kop)
        per_contract[number] += kop
        per_month[parsed_day.strftime("%Y-%m")] += kop

    # ШАГ 4. Итоги. ok — сколько строк приняли. Среднее = сумма / количество. Медиана — «серединное» значение:
    # если выстроить суммы по порядку, медиана стоит посередине (она не боится одного огромного платежа, в отличие от среднего).
    # `X if ok else 0` защищает от деления на ноль, если ни одной хорошей строки не было.
    ok = len(amounts)
    top = sorted(per_contract.items(), key=lambda kv: kv[1], reverse=True)[:5]
    return {
        "rows_total": total_rows,
        "rows_ok": ok,
        "rows_bad": total_rows - ok,
        "total_kop": sum(amounts),
        "mean_kop": round(sum(amounts) / ok) if ok else 0,
        "median_kop": round(statistics.median(amounts)) if ok else 0,
        "min_kop": min(amounts) if ok else 0,
        "max_kop": max(amounts) if ok else 0,
        "contracts": len(per_contract),
        "top_contracts": [{"contract": n, "total_kop": s} for n, s in top],
        "by_month": [{"month": m, "total_kop": s} for m, s in sorted(per_month.items())],
        "bad_reasons": dict(bad_reasons),
        "errors": errors,
    }
