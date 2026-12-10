import sqlite3

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from flask_babel import get_locale
from flask_babel import lazy_gettext as _

from .admin import KINDS, list_catalog_items
from .auth import ROLES, require_admin
from .db import get_db

MAX_NAME_LENGTH = 100
QUALIFICATIONS_TABLE = "interviewer_qualifications"

bp = Blueprint("users", __name__, url_prefix="/admin/users")
bp.before_request(require_admin)


# --- queries and rules --------------------------------------------------------------------


def _get_user(db, user_id):
    user = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None:
        abort(404)
    return user


def _admin_count(db):
    return db.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'").fetchone()[0]


def _qualification_count(db, user_id):
    sql = f"SELECT COUNT(*) FROM {QUALIFICATIONS_TABLE} WHERE user_id = ?"
    return db.execute(sql, (user_id,)).fetchone()[0]


def _foreign_keys_to_users(db):
    """(table, column) pairs of foreign keys that point at users, except the qualifications.

    Found by inspecting the schema, so availability windows (SP-004) and interviews (SP-005)
    are covered as soon as they declare a foreign key to users(id). The names come from the
    database schema itself, never from user input.
    """
    tables = db.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    pairs = []
    for (table,) in tables:
        if table == QUALIFICATIONS_TABLE:
            continue
        for fk in db.execute(f'PRAGMA foreign_key_list("{table}")').fetchall():
            if fk["table"] == "users":
                pairs.append((table, fk["from"]))
    return pairs


def _has_windows_or_interviews(db, user_id):
    return any(
        db.execute(f'SELECT 1 FROM "{table}" WHERE "{column}" = ? LIMIT 1', (user_id,)).fetchone()
        for table, column in _foreign_keys_to_users(db)
    )


def _validate(db, user, name, role):
    """Return field -> translated error for the add (user is None) or edit form."""
    errors = {}
    if not name:
        errors["name"] = _("Name is required.")
    elif len(name) > MAX_NAME_LENGTH:
        errors["name"] = _("Name must be at most %(max)d characters.", max=MAX_NAME_LENGTH)
    else:
        others = db.execute(
            "SELECT name FROM users WHERE id IS NOT ?", (user["id"] if user else None,)
        ).fetchall()
        if any(row["name"].casefold() == name.casefold() for row in others):
            errors["name"] = _("A user with this name already exists.")

    if role not in ROLES:
        errors["role"] = _("Select a valid role.")
    elif user is not None and role != user["role"]:
        if user["role"] == "admin" and _admin_count(db) <= 1:
            errors["role"] = _("The last administrator cannot be given another role.")
        elif user["role"] == "interviewer" and (
            _qualification_count(db, user["id"]) or _has_windows_or_interviews(db, user["id"])
        ):
            errors["role"] = _(
                "This user has qualifications, availability windows or interviews, "
                "so the role cannot be changed from interviewer."
            )
    return {field: str(message) for field, message in errors.items()}


def _grouped_qualifications(db, user_id=None):
    """Qualifications grouped per area: {user_id: [{area_id, label, level_ids}, ...]}.

    The label is "Area (Level, Level)" in the active language: areas sorted by name, levels in
    the order of the seniority list. The database keeps one row per (area, seniority) pair.
    """
    sql = f"""
        SELECT q.user_id, a.id AS area_id, a.name_en AS area_en, a.name_pl AS area_pl,
               s.id AS level_id, s.name_en AS level_en, s.name_pl AS level_pl, s.sort_order
        FROM {QUALIFICATIONS_TABLE} q
        JOIN areas a ON a.id = q.area_id
        JOIN seniority_levels s ON s.id = q.seniority_id
    """
    params = ()
    if user_id is not None:
        sql += " WHERE q.user_id = ?"
        params = (user_id,)
    pl = str(get_locale()) == "pl"
    area_key, level_key = ("area_pl", "level_pl") if pl else ("area_en", "level_en")

    areas = {}  # (user_id, area_id) -> {"name": ..., "levels": [(sort_order, id, name)]}
    for row in db.execute(sql, params).fetchall():
        entry = areas.setdefault(
            (row["user_id"], row["area_id"]), {"name": row[area_key], "levels": []}
        )
        entry["levels"].append((row["sort_order"], row["level_id"], row[level_key]))

    grouped = {}
    for (uid, area_id), entry in sorted(areas.items(), key=lambda item: item[1]["name"].casefold()):
        levels = sorted(entry["levels"])
        grouped.setdefault(uid, []).append(
            {
                "area_id": area_id,
                "label": f"{entry['name']} ({', '.join(name for _o, _i, name in levels)})",
                "level_ids": {level_id for _o, level_id, _n in levels},
            }
        )
    return grouped


def _read_user_form():
    return request.form.get("name", "").strip(), request.form.get("role", "")


# --- users --------------------------------------------------------------------------------


@bp.route("", methods=["GET", "POST"])
def list_users():
    db = get_db()
    errors, values = {}, {"name": "", "role": "hr"}
    if request.method == "POST":
        name, role = _read_user_form()
        values = {"name": name, "role": role}
        errors = _validate(db, None, name, role)
        if not errors:
            db.execute("INSERT INTO users (name, role) VALUES (?, ?)", (name, role))
            db.commit()
            flash(str(_("User added.")), "success")
            return redirect(url_for("users.list_users"))

    users = db.execute("SELECT * FROM users").fetchall()
    users.sort(key=lambda user: user["name"].casefold())
    by_user = _grouped_qualifications(db)
    page = render_template(
        "admin_users.html",
        users=users,
        qualifications=by_user,
        roles=ROLES,
        errors=errors,
        values=values,
    )
    return page, 400 if errors else 200


@bp.route("/<int:user_id>/edit", methods=["GET", "POST"])
def edit_user(user_id):
    db = get_db()
    user = _get_user(db, user_id)
    errors, values = {}, {"name": user["name"], "role": user["role"]}
    if request.method == "POST":
        name, role = _read_user_form()
        values = {"name": name, "role": role}
        errors = _validate(db, user, name, role)
        if not errors:
            db.execute("UPDATE users SET name = ?, role = ? WHERE id = ?", (name, role, user_id))
            db.commit()
            flash(str(_("User saved.")), "success")
            return redirect(url_for("users.list_users"))
    return _render_edit(db, user, errors, values), 400 if errors else 200


def _render_edit(db, user, errors, values):
    areas = list_catalog_items(db, KINDS["areas"])
    levels = list_catalog_items(db, KINDS["seniority-levels"])
    groups = _grouped_qualifications(db, user["id"]).get(user["id"], [])
    assigned = {group["area_id"]: group for group in groups}

    # The form shows the area asked for with ?area= (the Edit button), else the first area;
    # an unknown value is ignored. Its current levels are ticked.
    area_ids = {area["id"] for area in areas}
    requested = request.args.get("area", type=int)
    selected_area_id = requested if requested in area_ids else (areas[0]["id"] if areas else None)
    selected = assigned.get(selected_area_id)
    return render_template(
        "admin_user_form.html",
        user=user,
        roles=ROLES,
        errors=errors,
        values=values,
        groups=groups,
        areas=areas,
        levels=levels,
        selected_area_id=selected_area_id,
        ticked_level_ids=selected["level_ids"] if selected else set(),
        editing_area=selected is not None,
    )


@bp.route("/<int:user_id>/delete", methods=["POST"])
def delete_user(user_id):
    db = get_db()
    _get_user(db, user_id)
    # Only an admin can get here and an admin cannot delete themselves, so at least one admin
    # always remains: this one rule also protects the last administrator.
    if user_id == g.user["id"]:
        flash(str(_("You cannot delete your own account.")), "error")
    else:
        try:
            # Qualifications go with the user (ON DELETE CASCADE); a foreign key from availability
            # windows or interviews makes the whole statement fail and nothing is deleted.
            db.execute("DELETE FROM users WHERE id = ?", (user_id,))
            db.commit()
        except sqlite3.IntegrityError:
            db.rollback()
            flash(
                str(_("This user has availability windows or interviews and cannot be deleted.")),
                "error",
            )
        else:
            flash(str(_("User deleted.")), "success")
    return redirect(url_for("users.list_users"))


# --- qualifications -----------------------------------------------------------------------


def _exists(db, table, row_id):
    """Whether a row with this id exists; the table name is a constant of this module."""
    if row_id is None:
        return False
    return db.execute(f"SELECT 1 FROM {table} WHERE id = ?", (row_id,)).fetchone() is not None


def _get_interviewer(db, user_id):
    user = _get_user(db, user_id)
    if user["role"] != "interviewer":
        abort(404)
    return user


def _edit_url(user_id, area_id=None):
    return url_for("users.edit_user", user_id=user_id, area=area_id, _anchor="qualification-form")


def _parse_ids(raw_values):
    """Integers from form values, or None when any value is not a whole number."""
    try:
        return {int(value) for value in raw_values}
    except ValueError:
        return None


@bp.route("/<int:user_id>/qualifications", methods=["POST"])
def save_qualifications(user_id):
    """Set the interviewer's levels for one area to exactly the ticked ones."""
    db = get_db()
    _get_interviewer(db, user_id)
    area_id = request.form.get("area_id", type=int)
    level_ids = _parse_ids(request.form.getlist("seniority_id"))
    all_levels = {row[0] for row in db.execute("SELECT id FROM seniority_levels").fetchall()}
    if not (_exists(db, "areas", area_id) and level_ids and level_ids <= all_levels):
        flash(str(_("Select an area and at least one seniority level.")), "error")
        return redirect(_edit_url(user_id, area_id))

    current = {
        row[0]
        for row in db.execute(
            f"SELECT seniority_id FROM {QUALIFICATIONS_TABLE} WHERE user_id = ? AND area_id = ?",
            (user_id, area_id),
        ).fetchall()
    }
    db.executemany(
        f"DELETE FROM {QUALIFICATIONS_TABLE} "
        "WHERE user_id = ? AND area_id = ? AND seniority_id = ?",
        [(user_id, area_id, level_id) for level_id in current - level_ids],
    )
    db.executemany(
        f"INSERT INTO {QUALIFICATIONS_TABLE} (user_id, area_id, seniority_id) VALUES (?, ?, ?)",
        [(user_id, area_id, level_id) for level_id in level_ids - current],
    )
    db.commit()
    flash(str(_("Qualifications saved.")), "success")
    return redirect(_edit_url(user_id, area_id))


@bp.route("/<int:user_id>/qualifications/<int:area_id>/delete", methods=["POST"])
def remove_area_qualifications(user_id, area_id):
    """Remove all of this interviewer's levels for one area."""
    db = get_db()
    _get_interviewer(db, user_id)
    cursor = db.execute(
        f"DELETE FROM {QUALIFICATIONS_TABLE} WHERE user_id = ? AND area_id = ?",
        (user_id, area_id),
    )
    db.commit()
    if cursor.rowcount == 0:
        abort(404)
    flash(str(_("Qualifications removed.")), "success")
    return redirect(url_for("users.edit_user", user_id=user_id, _anchor="qualifications"))
