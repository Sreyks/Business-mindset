# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: общие запросы кабинета и админки]
"""Функции, которыми пользуются сразу несколько файлов в routers/: карточка договора, история денег, заявки, журнал."""
from fastapi import HTTPException


# ── Общие запросы (ими пользуются и кабинет, и админка) ────────────────────
def contract_card(conn, contract_id: int) -> dict:
    """Карточка договора: человек, тариф, услуги, баланс и «уравнение» текущего месяца."""
    info = conn.execute(
        """SELECT c.id AS contract_id, c.number, c.status, c.signed_at, c.service_address,
                  s.id AS subscriber_id, s.surname, s.first_name, s.patronymic, s.birth_date,
                  s.phone, s.email, s.reg_address,
                  t.code AS tariff_code, t.name AS tariff_name, t.speed_mbps,
                  t.price_kop AS tariff_price_kop,
                  b.balance_kop,
                  s.email_verified_at, s.identity_verified_at, s.identity_method,
                  passport_mask(s.id) AS passport_mask
           FROM contracts c
           JOIN subscribers s ON s.id = c.subscriber_id
           LEFT JOIN tariffs t ON t.id = c.tariff_id
           JOIN v_balance b   ON b.contract_id = c.id
           WHERE c.id = %s""", (contract_id,)).fetchone()
    if info is None:
        raise HTTPException(404, "Договор не найден")

    info["services"] = conn.execute(
        """SELECT sv.code, sv.name, sv.price_kop, cs.since
           FROM contract_services cs JOIN services sv ON sv.id = cs.service_id
           WHERE cs.contract_id = %s AND cs.status = 'active' ORDER BY sv.name""", (contract_id,)).fetchall()
    # услуги, которые ждут мастера: абонент видит имя и телефон мастера (плата начнётся после подтверждения)
    info["pending_services"] = conn.execute(
        """SELECT sv.code, sv.name, sv.price_kop, cs.requested_at, st.full_name AS master_name, st.phone AS master_phone
           FROM contract_services cs JOIN services sv ON sv.id = cs.service_id
           LEFT JOIN staff st ON st.id = cs.assigned_to
           WHERE cs.contract_id = %s AND cs.status = 'pending' ORDER BY cs.requested_at""", (contract_id,)).fetchall()
    info["monthly_fee_kop"] = (info["tariff_price_kop"] or 0) + sum(s["price_kop"] for s in info["services"])

    # Уравнение месяца: было на 1-е число + пришло − потрачено = сейчас
    info["month"] = conn.execute(
        """SELECT date_trunc('month', now())::date AS month_start,
                  COALESCE(sum(amount_kop) FILTER (WHERE happened_at <  date_trunc('month', now())), 0)::bigint AS start_kop,
                  COALESCE(sum(amount_kop) FILTER (WHERE happened_at >= date_trunc('month', now()) AND amount_kop > 0), 0)::bigint AS income_kop,
                  COALESCE(-sum(amount_kop) FILTER (WHERE happened_at >= date_trunc('month', now()) AND amount_kop < 0), 0)::bigint AS spent_kop
           FROM operations WHERE contract_id = %s""", (contract_id,)).fetchone()

    # 12 месяцев для графика; generate_series даёт и месяцы без операций (с нулями)
    info["monthly"] = conn.execute(
        """SELECT to_char(m, 'YYYY-MM') AS month,
                  COALESCE(v.income_kop, 0) AS income_kop,
                  COALESCE(v.spent_kop, 0)  AS spent_kop
           FROM generate_series(date_trunc('month', now()) - interval '11 months',
                                date_trunc('month', now()), interval '1 month') AS m
           LEFT JOIN v_monthly v ON v.month = m::date AND v.contract_id = %s
           ORDER BY m""", (contract_id,)).fetchall()
    return info


def ledger(conn, contract_id: int, limit: int = 1000) -> list[dict]:
    """Вся история денег с балансом после каждой операции (новые сверху)."""
    return conn.execute(
        """SELECT id, happened_at, kind, amount_kop, title, comment, balance_after_kop
           FROM v_ledger WHERE contract_id = %s
           ORDER BY happened_at DESC, id DESC LIMIT %s""", (contract_id, limit)).fetchall()


def requests_of(conn, contract_id: int, limit: int = 50) -> list[dict]:
    return conn.execute(
        """SELECT id, kind, body, status, answer, created_at, answered_at
           FROM requests WHERE contract_id = %s ORDER BY created_at DESC, id DESC LIMIT %s""",
        (contract_id, limit)).fetchall()



def _like(q: str) -> str:
    """Экранируем % и _ — иначе «%» в поиске нашёл бы всех подряд."""
    return "%" + q.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _like_variants(q: str) -> list[str]:
    """Поиск по ФИО без учёта регистра: база (локаль C) не приводит кириллицу к нижнему регистру,
    поэтому пробуем запрос как есть, с маленькой, Заглавной и БОЛЬШОЙ буквами."""
    def esc(t: str) -> str:
        return "%" + t.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"

    return list({esc(v) for v in (q, q.lower(), q.title(), q.upper(), q.capitalize())})


def audit(conn, user: dict, contract_id: int | None, action: str, details: str = "") -> None:
    conn.execute("INSERT INTO audit_log (staff_id, contract_id, action, details) VALUES (%s, %s, %s, %s)",
                 (user["staff_id"], contract_id, action, details))
