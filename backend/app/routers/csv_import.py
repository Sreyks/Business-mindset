# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: приём CSV]
"""Приём CSV и статистика (уровень Foundation)."""
from fastapi import APIRouter, Depends, HTTPException, Request
from psycopg.types.json import Jsonb

from .. import csv_stats
from ..db import pool
from ..security import require_perm
from ..shared import audit

router = APIRouter()


# ── Приём CSV и статистика (уровень Foundation) ───────────────────────────
@router.post("/api/admin/csv")
async def admin_csv_upload(request: Request, filename: str = "payments.csv",
                           user: dict = Depends(require_perm("csv.import"))):
    """Принимает тело запроса = содержимое CSV (Content-Type: text/csv), считает статистику,
    сохраняет РЕЗУЛЬТАТ в таблицу csv_imports. Балансы абонентов не меняются.
    Пример: curl -X POST --data-binary @payments.csv -H "X-ASVT: 1" -b cookie.txt http://localhost:8093/api/admin/csv"""
    # ПУТЬ ЭТОГО АДРЕСА (твоя часть для показа: «API принимает CSV, считает статистику, хранит результат в БД»):
    #   1) await request.body() — читаем «сырое» содержимое файла, которое прислал браузер/скрипт;
    #   2) из базы берём список настоящих номеров договоров — чтобы проверить строки файла;
    #   3) csv_stats.analyze(...) — ЧИСТЫЙ Python считает статистику (файл csv_stats.py), базы там нет;
    #   4) INSERT в таблицу csv_imports — сохраняем ИТОГ (не сам файл) в PostgreSQL;
    #   5) audit() — пишем запись «кто и когда загрузил» в журнал; 6) возвращаем статистику как JSON.
    # `async def` + `await` — «асинхронная» функция: пока ждём файл, сервер может отвечать другим людям.
    raw = await request.body()
    with pool.connection() as conn:
        # {… for … in …} — «множество»: собираем номера договоров в набор для быстрой проверки «есть ли такой».
        known = {r["number"] for r in conn.execute("SELECT number FROM contracts").fetchall()}
        try:
            stats = csv_stats.analyze(raw, known)
        except csv_stats.CsvError as exc:
            # Файл целиком плохой (не тот заголовок, пустой) → ошибка 422 с понятным текстом.
            raise HTTPException(422, str(exc))
        # RETURNING id, created_at — база сразу возвращает номер новой записи и время создания.
        row = conn.execute(
            """INSERT INTO csv_imports (staff_id, filename, rows_total, rows_ok, rows_bad, total_kop, stats)
               VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id, created_at""",
            (user["staff_id"], filename[:200], stats["rows_total"], stats["rows_ok"], stats["rows_bad"],
             stats["total_kop"], Jsonb(stats))).fetchone()
        audit(conn, user, None, "csv_import", f"{filename[:80]}: принято {stats['rows_ok']} из {stats['rows_total']}")
    return {"id": row["id"], "created_at": row["created_at"], "filename": filename, **stats}


@router.get("/api/admin/csv")
def admin_csv_list(user: dict = Depends(require_perm("csv.import"))):
    with pool.connection() as conn:
        return conn.execute(
            """SELECT i.id, i.filename, i.rows_total, i.rows_ok, i.rows_bad, i.total_kop, i.created_at, st.login
               FROM csv_imports i LEFT JOIN staff st ON st.id = i.staff_id
               ORDER BY i.id DESC LIMIT 50""").fetchall()


@router.get("/api/admin/csv/{import_id}")
def admin_csv_one(import_id: int, user: dict = Depends(require_perm("csv.import"))):
    with pool.connection() as conn:
        row = conn.execute("SELECT id, filename, created_at, stats FROM csv_imports WHERE id = %s",
                           (import_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Такой загрузки нет")
    return {"id": row["id"], "filename": row["filename"], "created_at": row["created_at"], **row["stats"]}
