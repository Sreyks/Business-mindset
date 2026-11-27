# [(1) ЭТАП 1 Foundation — Python, FastAPI, PostgreSQL: сотрудники, роли, права]
"""Кто работает в системе и что ему можно.

Правило иерархии: сотрудник управляет (создаёт, меняет, блокирует, сбрасывает пароль) только теми, чей ранг роли
НИЖЕ его собственного. Администратор не сделает второго администратора и не тронет Главу; Глава всех, кроме себя
(от самоблокировки защита). Права ролей (кто что может) меняет только Глава.
Пароли сотрудникам никто не придумывает: при создании и сбросе система выдаёт временный пароль — один раз."""
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import security
from ..db import pool
from ..security import rank_of, require_perm, require_staff
from ..shared import audit
from .manage import temp_password

router = APIRouter()


@router.get("/api/admin/me")
def admin_me(user: dict = Depends(require_staff)):
    """Кто я и что мне можно — по этому ответу админка прячет лишние разделы и кнопки."""
    with pool.connection() as conn:
        row = conn.execute("""SELECT s.id, s.login, s.full_name, s.title, r.code AS role, r.name AS role_name, r.rank
                              FROM staff s JOIN roles r ON r.code = s.role WHERE s.id = %s""", (user["staff_id"],)).fetchone()
    return {**row, "permissions": sorted(security.perms_for(user))}


@router.get("/api/admin/roles")
def admin_roles(user: dict = Depends(require_perm("staff.view"))):
    with pool.connection() as conn:
        roles = conn.execute(
            """SELECT r.code, r.name, r.description, r.rank,
                      COALESCE((SELECT array_agg(rp.perm_code ORDER BY rp.perm_code) FROM role_permissions rp WHERE rp.role_code = r.code), '{}') AS permissions,
                      (SELECT count(*) FROM staff s WHERE s.role = r.code AND s.active) AS staff_count
               FROM roles r ORDER BY r.rank DESC""").fetchall()
        perms = conn.execute("SELECT code, grp, description FROM permissions ORDER BY grp, code").fetchall()
    return {"roles": roles, "permissions": perms}


class RolePermsIn(BaseModel):
    permissions: list[str] = Field(max_length=50)


LOCKED_PERMS = frozenset({"operations.add", "operations.refund"})      # баланс меняет только root


@router.post("/api/admin/roles/{code}/permissions")
def set_role_permissions(code: str, body: RolePermsIn, user: dict = Depends(require_perm("staff.manage"))):
    """«Раздать права»: Глава и Разработчик системы. Права Главы и Разработчика урезать нельзя — иначе можно отрезать себе доступ."""
    if user["role"] not in ("owner", "root"):
        raise HTTPException(403, "Права ролей меняет только Глава компании или Разработчик системы")
    if code in ("owner", "root"):
        raise HTTPException(409, "Права Главы и Разработчика не меняются")
    with pool.connection() as conn:
        if conn.execute("SELECT 1 FROM roles WHERE code = %s", (code,)).fetchone() is None:
            raise HTTPException(404, "Роль не найдена")
        known = {r["code"] for r in conn.execute("SELECT code FROM permissions").fetchall()}
        wanted = set(body.permissions)
        if wanted & LOCKED_PERMS and code != "root":
            raise HTTPException(403, "Права на изменение баланса принадлежат только Разработчику системы и никому не выдаются")
        if not wanted <= known:
            raise HTTPException(422, "Неизвестное право: " + ", ".join(sorted(wanted - known)))
        conn.execute("DELETE FROM role_permissions WHERE role_code = %s", (code,))
        for p in sorted(wanted):
            conn.execute("INSERT INTO role_permissions (role_code, perm_code) VALUES (%s, %s)", (code, p))
        audit(conn, user, None, "role_perms", f"{code}: {len(wanted)} прав")
    security.forget_perms()
    return {"ok": True, "count": len(wanted)}


@router.get("/api/admin/staff")
def admin_staff(user: dict = Depends(require_perm("staff.view"))):
    with pool.connection() as conn:
        return conn.execute(
            """SELECT s.id, s.login, s.full_name, s.title, s.role, r.name AS role_name, r.rank, s.active,
                      s.department, d.name AS department_name,
                      (SELECT count(*) FROM staff_permissions sp WHERE sp.staff_id = s.id) AS overrides,
                      (s.locked_until > now()) AS locked, s.created_at,
                      (SELECT max(a.at) FROM audit_log a WHERE a.staff_id = s.id) AS last_action
               FROM staff s JOIN roles r ON r.code = s.role LEFT JOIN departments d ON d.code = s.department
               ORDER BY r.rank DESC, s.full_name""").fetchall()


class StaffIn(BaseModel):
    login: str = Field(pattern=r"^[a-z][a-z0-9_.-]{2,30}$")
    full_name: str = Field(min_length=3, max_length=120)
    role: str = Field(min_length=3, max_length=20)
    title: str = Field(default="", max_length=80)
    department: str | None = Field(default=None, max_length=20)


def _need_lower(actor: dict, role_code: str) -> None:
    if rank_of(role_code) >= rank_of(actor["role"]):
        raise HTTPException(403, "Можно управлять только сотрудниками ниже вас по должности")


@router.post("/api/admin/staff")
def create_staff(body: StaffIn, user: dict = Depends(require_perm("staff.manage"))):
    with pool.connection() as conn:
        if conn.execute("SELECT 1 FROM roles WHERE code = %s", (body.role,)).fetchone() is None:
            raise HTTPException(422, "Такой роли нет")
        _need_lower(user, body.role)
        if conn.execute("SELECT 1 FROM staff WHERE login = %s", (body.login,)).fetchone():
            raise HTTPException(409, "Такой логин уже занят")
        pw = temp_password()
        row = conn.execute(
            """INSERT INTO staff (login, full_name, role, title, pass_hash, created_by, department)
               VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (body.login, body.full_name.strip(), body.role, body.title.strip() or None, security.hasher.hash(pw), user["staff_id"],
             body.department or None)).fetchone()
        audit(conn, user, None, "staff_create", f"{body.login} ({body.role})")
    return {"id": row["id"], "login": body.login, "temp_password": pw}


class StaffPatch(BaseModel):
    full_name: str | None = Field(default=None, min_length=3, max_length=120)
    title: str | None = Field(default=None, max_length=80)
    role: str | None = Field(default=None, min_length=3, max_length=20)
    active: bool | None = None
    department: str | None = Field(default=None, max_length=20)


@router.post("/api/admin/staff/{staff_id}")
def update_staff(staff_id: int, body: StaffPatch, user: dict = Depends(require_perm("staff.manage"))):
    with pool.connection() as conn:
        t = conn.execute("SELECT id, role, login FROM staff WHERE id = %s", (staff_id,)).fetchone()
        if t is None:
            raise HTTPException(404, "Сотрудник не найден")
        if t["id"] == user["staff_id"]:
            raise HTTPException(409, "Свою учётную запись менять здесь нельзя")
        _need_lower(user, t["role"])                       # трогаем только тех, кто ниже нас
        if body.role is not None:
            if conn.execute("SELECT 1 FROM roles WHERE code = %s", (body.role,)).fetchone() is None:
                raise HTTPException(422, "Такой роли нет")
            _need_lower(user, body.role)                   # и назначаем только роли ниже нашей
        sets, vals = [], []
        for col, v in (("full_name", body.full_name), ("title", body.title), ("role", body.role), ("active", body.active),
                         ("department", body.department)):
            if v is not None:
                sets.append(f"{col} = %s")
                vals.append(v.strip() if isinstance(v, str) else v)
        if not sets:
            raise HTTPException(422, "Нечего менять")
        conn.execute(f"UPDATE staff SET {', '.join(sets)} WHERE id = %s", (*vals, staff_id))
        audit(conn, user, None, "staff_update", f"{t['login']}: " + ", ".join(k for k in body.model_fields_set))
    if body.active is False or body.role is not None:
        security.drop_staff_sessions(staff_id)       # заблокированного или переназначенного выкидываем сразу: пусть войдёт заново с новыми правами
    return {"ok": True}


@router.get("/api/admin/departments")
def admin_departments(user: dict = Depends(require_perm("staff.view"))):
    with pool.connection() as conn:
        return conn.execute("SELECT code, name FROM departments ORDER BY name").fetchall()


@router.get("/api/admin/staff/{staff_id}/permissions")
def staff_permissions(staff_id: int, user: dict = Depends(require_perm("staff.view"))):
    """Права человека: что даёт роль, что добавлено лично и что отнято лично."""
    with pool.connection() as conn:
        t = conn.execute("SELECT id, role FROM staff WHERE id = %s", (staff_id,)).fetchone()
        if t is None:
            raise HTTPException(404, "Сотрудник не найден")
        rows = conn.execute("SELECT perm_code, allow FROM staff_permissions WHERE staff_id = %s", (staff_id,)).fetchall()
    return {"role_permissions": sorted(security.perms_of(t["role"])),
            "allow": sorted(r["perm_code"] for r in rows if r["allow"]),
            "deny": sorted(r["perm_code"] for r in rows if not r["allow"])}


class PersonPermsIn(BaseModel):
    allow: list[str] = Field(default=[], max_length=50)     # добавить сверх роли
    deny: list[str] = Field(default=[], max_length=50)      # отнять у человека, хотя роль это даёт


@router.post("/api/admin/staff/{staff_id}/permissions")
def set_staff_permissions(staff_id: int, body: PersonPermsIn, user: dict = Depends(require_perm("staff.manage"))):
    """Личные исключения. Правила безопасности: только тем, кто ниже по рангу; выдать можно лишь то, что есть у самого;
    право управлять сотрудниками личной добавкой не выдаётся (только через роль)."""
    with pool.connection() as conn:
        t = conn.execute("SELECT id, role, login FROM staff WHERE id = %s", (staff_id,)).fetchone()
        if t is None:
            raise HTTPException(404, "Сотрудник не найден")
        if t["id"] == user["staff_id"]:
            raise HTTPException(409, "Свои права менять нельзя")
        _need_lower(user, t["role"])
        known = {r["code"] for r in conn.execute("SELECT code FROM permissions").fetchall()}
        allow, deny = set(body.allow), set(body.deny)
        if not (allow | deny) <= known:
            raise HTTPException(422, "Неизвестное право")
        if allow & deny:
            raise HTTPException(422, "Право нельзя и добавить, и отнять")
        base = security.perms_of(t["role"])
        allow -= base                                    # то, что и так есть в роли, не записываем
        deny &= base                                     # отнимать можно только то, что роль даёт
        if allow & LOCKED_PERMS:
            raise HTTPException(403, "Права на изменение баланса принадлежат только Разработчику системы и никому не выдаются")
        if "staff.manage" in allow:
            raise HTTPException(403, "Право управлять сотрудниками выдаётся только ролью")
        if not allow <= security.perms_for(user):
            raise HTTPException(403, "Нельзя выдать право, которого нет у вас самих")
        conn.execute("DELETE FROM staff_permissions WHERE staff_id = %s", (staff_id,))
        for code, flag in [(c, True) for c in sorted(allow)] + [(c, False) for c in sorted(deny)]:
            conn.execute("INSERT INTO staff_permissions (staff_id, perm_code, allow, set_by) VALUES (%s, %s, %s, %s)",
                         (staff_id, code, flag, user["staff_id"]))
        audit(conn, user, None, "staff_perms", f"{t['login']}: +{len(allow)} / −{len(deny)}")
    security.forget_perms()
    return {"ok": True, "allow": sorted(allow), "deny": sorted(deny)}


@router.post("/api/admin/staff/{staff_id}/reset-password")
def reset_staff_password(staff_id: int, user: dict = Depends(require_perm("staff.manage"))):
    with pool.connection() as conn:
        t = conn.execute("SELECT id, role, login FROM staff WHERE id = %s", (staff_id,)).fetchone()
        if t is None:
            raise HTTPException(404, "Сотрудник не найден")
        if t["id"] == user["staff_id"]:
            raise HTTPException(409, "Свой пароль меняйте в настройках профиля")
        _need_lower(user, t["role"])
        pw = temp_password()
        conn.execute("UPDATE staff SET pass_hash = %s, failed_attempts = 0, locked_until = NULL WHERE id = %s",
                     (security.hasher.hash(pw), staff_id))
        audit(conn, user, None, "staff_password_reset", t["login"])
    security.drop_staff_sessions(staff_id)
    return {"temp_password": pw}


class MyPassword(BaseModel):
    old_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=8, max_length=200)


@router.post("/api/admin/me/password")
def change_my_password(body: MyPassword, user: dict = Depends(require_staff)):
    with pool.connection() as conn:
        row = conn.execute("SELECT pass_hash FROM staff WHERE id = %s", (user["staff_id"],)).fetchone()
        if not security._password_ok(row["pass_hash"], body.old_password):
            raise HTTPException(403, "Текущий пароль указан неверно")
        if not re.search(r"\d", body.new_password) or not re.search(r"[A-Za-zА-Яа-я]", body.new_password):
            raise HTTPException(422, "Пароль должен содержать и буквы, и цифры")
        conn.execute("UPDATE staff SET pass_hash = %s WHERE id = %s", (security.hasher.hash(body.new_password), user["staff_id"]))
        audit(conn, user, None, "staff_password_change", "")
    return {"ok": True}

