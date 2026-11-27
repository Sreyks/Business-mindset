# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: показ приёма CSV]
"""Показ приёма CSV: входит оператором, отправляет файл в API, печатает статистику.

  python ops/csv_demo.py ЛОГИН ПАРОЛЬ [файл.csv]

Логины вымышленных сотрудников — в data/ЛОГИНЫ-ДЕМО.md. По умолчанию файл data/payments-sample.csv
(в нём 3 плохие строки нарочно: чужой договор, неверная дата, минус).
Сайт должен работать: http://localhost:8093 (ops/local_up.bat).
"""
import http.cookiejar
import json
import pathlib
import sys
import urllib.request

BASE = "http://localhost:8093"
ROOT = pathlib.Path(__file__).resolve().parent.parent


def rub(kop: int) -> str:
    return f"{kop / 100:,.2f} ₽".replace(",", " ")


def main() -> None:
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    login, password = sys.argv[1], sys.argv[2]
    path = pathlib.Path(sys.argv[3]) if len(sys.argv) > 3 else ROOT / "data" / "payments-sample.csv"

    jar = http.cookiejar.CookieJar()                     # cookie сессии хранится тут, как в браузере
    web = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    headers = {"X-ASVT": "1"}                            # без этого заголовка сайт отклонит POST

    req = urllib.request.Request(f"{BASE}/api/login", headers={**headers, "Content-Type": "application/json"},
                                 data=json.dumps({"login": login, "password": password}).encode())
    print("Вход:", json.load(web.open(req)))

    req = urllib.request.Request(f"{BASE}/api/admin/csv?filename={path.name}", data=path.read_bytes(),
                                 headers={**headers, "Content-Type": "text/csv"})
    s = json.load(web.open(req))
    print(f"\nЗагрузка № {s['id']}: принято {s['rows_ok']} из {s['rows_total']}, отклонено {s['rows_bad']}")
    print(f"Сумма {rub(s['total_kop'])} · среднее {rub(s['mean_kop'])} · медиана {rub(s['median_kop'])}")
    print(f"Минимум {rub(s['min_kop'])} · максимум {rub(s['max_kop'])} · договоров {s['contracts']}")
    print("По месяцам:", ", ".join(f"{m['month']} {rub(m['total_kop'])}" for m in s["by_month"]))
    print("Топ договоров:", ", ".join(f"{t['contract']} {rub(t['total_kop'])}" for t in s["top_contracts"]))
    for e in s["errors"]:
        print(f"  строка {e['line']}: {e['reason']}")
    print(f"\nРезультат сохранён в таблицу csv_imports. Посмотреть: {BASE}/api/admin/csv/{s['id']}")


if __name__ == "__main__":
    main()
