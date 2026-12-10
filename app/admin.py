import sqlite3
from dataclasses import dataclass

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from flask_babel import get_locale
from flask_babel import lazy_gettext as _

from .db import get_db

MAX_NAME_LENGTH = 100

bp = Blueprint("admin", __name__, url_prefix="/admin")


@dataclass(frozen=True)
class Kind:
    """One admin-managed list of bilingual names (areas, seniority levels)."""

    slug: str
    table: str  # taken from KINDS only, never from user input
    ordered: bool  # True when the table has a sort_order column that defines the display order
    title: object
    add_title: object
    edit_title: object
    empty: object
    created: object
    updated: object
    deleted: object
    in_use: object


KINDS = {
    "areas": Kind(
        slug="areas",
        table="areas",
        ordered=False,
        title=_("Areas"),
        add_title=_("Add area"),
        edit_title=_("Edit area"),
        empty=_("No areas defined yet."),
        created=_("Area added."),
        updated=_("Area saved."),
        deleted=_("Area deleted."),
        in_use=_("This area is in use and cannot be deleted."),
    ),
    "seniority-levels": Kind(
        slug="seniority-levels",
        table="seniority_levels",
        ordered=True,
        title=_("Seniority levels"),
        add_title=_("Add seniority level"),
        edit_title=_("Edit seniority level"),
        empty=_("No seniority levels defined yet."),
        created=_("Seniority level added."),
        updated=_("Seniority level saved."),
        deleted=_("Seniority level deleted."),
        in_use=_("This seniority level is in use and cannot be deleted."),
    ),
}


def localized_name(row):
    """The name in the active UI language."""
    return row["name_pl"] if str(get_locale()) == "pl" else row["name_en"]


def _get_kind(slug):
    kind = KINDS.get(slug)
    if kind is None:
        abort(404)
    return kind


def _get_item(db, kind, item_id):
    item = db.execute(f"SELECT * FROM {kind.table} WHERE id = ?", (item_id,)).fetchone()
    if item is None:
        abort(404)
    return item


def _validate(db, kind, name_en, name_pl, exclude_id=None):
    """Return a dict of field -> translated error message (empty when valid)."""
    errors = {}
    if not name_en:
        errors["name_en"] = _("English name is required.")
    if not name_pl:
        errors["name_pl"] = _("Polish name is required.")
    for field, value in (("name_en", name_en), ("name_pl", name_pl)):
        if value and len(value) > MAX_NAME_LENGTH:
            errors[field] = _("Name must be at most %(max)d characters.", max=MAX_NAME_LENGTH)
    others = db.execute(
        f"SELECT name_en, name_pl FROM {kind.table} WHERE id IS NOT ?", (exclude_id,)
    ).fetchall()
    if name_en and "name_en" not in errors:
        if any(row["name_en"].casefold() == name_en.casefold() for row in others):
            errors["name_en"] = _("This English name already exists.")
    if name_pl and "name_pl" not in errors:
        if any(row["name_pl"].casefold() == name_pl.casefold() for row in others):
            errors["name_pl"] = _("This Polish name already exists.")
    return {field: str(message) for field, message in errors.items()}


def _list_items(db, kind):
    rows = db.execute(f"SELECT * FROM {kind.table}").fetchall()
    if kind.ordered:
        return sorted(rows, key=lambda row: row["sort_order"])
    return sorted(rows, key=lambda row: localized_name(row).casefold())


def _read_form():
    return request.form.get("name_en", "").strip(), request.form.get("name_pl", "").strip()


@bp.before_request
def require_admin():
    # App-level hooks have already redirected signed-out visitors to the login page.
    if g.user is None or g.user["role"] != "admin":
        abort(403)


@bp.route("/<slug>", methods=["GET", "POST"])
def list_items(slug):
    kind = _get_kind(slug)
    db = get_db()
    errors, values = {}, {"name_en": "", "name_pl": ""}
    if request.method == "POST":
        name_en, name_pl = _read_form()
        values = {"name_en": name_en, "name_pl": name_pl}
        errors = _validate(db, kind, name_en, name_pl)
        if not errors:
            if kind.ordered:
                db.execute(
                    f"INSERT INTO {kind.table} (name_en, name_pl, sort_order) VALUES "
                    f"(?, ?, (SELECT COALESCE(MAX(sort_order), 0) + 1 FROM {kind.table}))",
                    (name_en, name_pl),
                )
            else:
                db.execute(
                    f"INSERT INTO {kind.table} (name_en, name_pl) VALUES (?, ?)",
                    (name_en, name_pl),
                )
            db.commit()
            flash(str(kind.created), "success")
            return redirect(url_for("admin.list_items", slug=slug))
    status = 400 if errors else 200
    page = render_template(
        "admin_catalog_list.html",
        kind=kind,
        items=_list_items(db, kind),
        errors=errors,
        values=values,
    )
    return page, status


@bp.route("/<slug>/<int:item_id>/edit", methods=["GET", "POST"])
def edit_item(slug, item_id):
    kind = _get_kind(slug)
    db = get_db()
    item = _get_item(db, kind, item_id)
    errors, values = {}, {"name_en": item["name_en"], "name_pl": item["name_pl"]}
    if request.method == "POST":
        name_en, name_pl = _read_form()
        values = {"name_en": name_en, "name_pl": name_pl}
        errors = _validate(db, kind, name_en, name_pl, exclude_id=item_id)
        if not errors:
            db.execute(
                f"UPDATE {kind.table} SET name_en = ?, name_pl = ? WHERE id = ?",
                (name_en, name_pl, item_id),
            )
            db.commit()
            flash(str(kind.updated), "success")
            return redirect(url_for("admin.list_items", slug=slug))
    status = 400 if errors else 200
    page = render_template(
        "admin_catalog_form.html", kind=kind, item=item, errors=errors, values=values
    )
    return page, status


@bp.route("/<slug>/<int:item_id>/delete", methods=["POST"])
def delete_item(slug, item_id):
    kind = _get_kind(slug)
    db = get_db()
    _get_item(db, kind, item_id)
    try:
        db.execute(f"DELETE FROM {kind.table} WHERE id = ?", (item_id,))
        db.commit()
    except sqlite3.IntegrityError:
        # A foreign key from another table (qualification, interview) still points at the item.
        db.rollback()
        flash(str(kind.in_use), "error")
    else:
        flash(str(kind.deleted), "success")
    return redirect(url_for("admin.list_items", slug=slug))


def init_app(app):
    app.register_blueprint(bp)
    app.jinja_env.filters["localized_name"] = localized_name
