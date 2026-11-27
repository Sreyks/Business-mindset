# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL]
"""Тесты приёма CSV и статистики. Чистые проверки не трогают базу; тест API создаёт запись и убирает её за собой."""
import pytest

from app import csv_stats, security

H = {"X-ASVT": "1"}
KNOWN = {"030984", "111111"}


def test_stats_basic():
    raw = "contract;date;amount_rub\n030984;2026-11-02;500\n030984;2026-11-09;1 250,50\n111111;2026-12-01;100\n".encode()
    s = csv_stats.analyze(raw, KNOWN)
    assert (s["rows_total"], s["rows_ok"], s["rows_bad"]) == (3, 3, 0)
    assert s["total_kop"] == 50000 + 125050 + 10000          # деньги — целые копейки
    assert s["max_kop"] == 125050 and s["min_kop"] == 10000
    assert s["median_kop"] == 50000 and s["mean_kop"] == round(185050 / 3)
    assert s["top_contracts"][0] == {"contract": "030984", "total_kop": 175050}
    assert [m["month"] for m in s["by_month"]] == ["2026-11", "2026-12"]


def test_bad_rows_are_counted_not_fatal():
    raw = ("contract,date,amount_rub\n"
           "030984,2026-11-02,500\n"
           "999999,2026-11-02,500\n"        # такого договора нет
           "030984,02.11.2026,500\n"        # не тот формат даты
           "030984,2026-11-02,-5\n"         # минус
           "030984,2026-11-02,abc\n").encode()   # не число
    s = csv_stats.analyze(raw, KNOWN)
    assert (s["rows_ok"], s["rows_bad"]) == (1, 4)
    assert [e["line"] for e in s["errors"]] == [3, 4, 5, 6]   # номера строк как в Excel


def test_whole_file_rejected():
    with pytest.raises(csv_stats.CsvError):
        csv_stats.analyze(b"a;b;c\n1;2;3\n", KNOWN)           # не тот заголовок
    with pytest.raises(csv_stats.CsvError):
        csv_stats.analyze(b"", KNOWN)
    with pytest.raises(csv_stats.CsvError):
        csv_stats.analyze(b"x" * (csv_stats.MAX_BYTES + 1), KNOWN)


def test_excel_bom_ok():
    raw = "﻿contract;date;amount_rub\n030984;2026-11-02;10\n".encode("utf-8")
    assert csv_stats.analyze(raw, KNOWN)["rows_ok"] == 1


@pytest.fixture
def staff_headers():
    from app.db import pool
    with pool.connection() as conn:
        staff = conn.execute("SELECT id FROM staff WHERE active ORDER BY id LIMIT 1").fetchone()
    token = security.create_session({"contract_id": None, "staff_id": staff["id"], "role": "operator", "name": "T"})
    yield {"Authorization": f"Bearer {token}", **H}
    security.drop_session(token)


def test_api_requires_staff(client):
    assert client.post("/api/admin/csv", content=b"x", headers=H).status_code in (401, 403)


def test_api_saves_result_to_db(client, staff_headers):
    from app.db import pool
    with pool.connection() as conn:
        number = conn.execute("SELECT number FROM contracts ORDER BY id LIMIT 1").fetchone()["number"]
    raw = f"contract;date;amount_rub\n{number};2026-11-02;500\n{number};2026-11-03;300\n000000;2026-11-03;1\n".encode()
    r = client.post("/api/admin/csv?filename=test-payments.csv", content=raw,
                    headers={**staff_headers, "Content-Type": "text/csv"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["rows_ok"], body["rows_bad"], body["total_kop"]) == (2, 1, 80000)
    try:
        one = client.get(f"/api/admin/csv/{body['id']}", headers=staff_headers).json()
        assert one["total_kop"] == 80000 and one["errors"][0]["line"] == 4
        assert any(i["id"] == body["id"] for i in client.get("/api/admin/csv", headers=staff_headers).json())
    finally:
        from scripts.common import owner_connect
        with owner_connect(autocommit=True) as conn:           # убираем за собой (удалять может только владелец)
            conn.execute("DELETE FROM csv_imports WHERE id = %s", (body["id"],))


def test_api_bad_header_is_422(client, staff_headers):
    r = client.post("/api/admin/csv", content=b"a;b\n1;2\n", headers={**staff_headers, "Content-Type": "text/csv"})
    assert r.status_code == 422
