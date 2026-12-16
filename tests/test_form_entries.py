"""SP-019: the interview form entries and the answers to them (data only)."""

import sqlite3

import pytest

from app import create_app, interview_form

SENIOR = 1


@pytest.fixture
def interview(sql, make_user):
    sql("INSERT INTO areas (name_en, name_pl) VALUES ('Java development', 'Programowanie w Javie')")
    hr = make_user("Hanna", "hr")
    ann = make_user("Ann", "interviewer")
    sql(
        "INSERT INTO interviews (candidate_name, area_id, seniority_id, status, created_by_id,"
        " created_at, interviewer_id, booked_by_id, start_utc, end_utc)"
        " VALUES ('Jan', 1, ?, 'planned', ?, '2026-12-01T08:00:00Z', ?, ?,"
        " '2026-12-14T09:00:00Z', '2026-12-14T10:00:00Z')",
        (SENIOR, hr, ann, hr),
    )
    return sql("SELECT id FROM interviews")[0][0]


def answer(sql, interview_id, entry_id=1, rating=None, comment=None):
    return sql(
        "INSERT INTO interview_answers (interview_id, entry_id, rating, comment)"
        " VALUES (?, ?, ?, ?)",
        (interview_id, entry_id, rating, comment),
    )


# --- the seed -----------------------------------------------------------------------------------


def test_the_four_entries_are_seeded_in_order(sql):
    assert sql(
        "SELECT description_pl, description_en, sort_order FROM form_entries ORDER BY sort_order"
    ) == [
        ("Opis wymagań", "Requirements description", 1),
        ("Priorytetyzacja", "Prioritisation", 2),
        ("Definicja procesu", "Process definition", 3),
        ("Opis procesu", "Process description", 4),
    ]


def test_the_seed_runs_once_so_deleted_entries_do_not_return(app, sql):
    sql("DELETE FROM form_entries WHERE id = 2")
    create_app({"TESTING": True, "SECRET_KEY": "test", "DATABASE": app.config["DATABASE"]})
    assert [row[0] for row in sql("SELECT id FROM form_entries ORDER BY id")] == [1, 3, 4]


def test_starting_twice_changes_nothing(app, sql):
    before = sql("SELECT * FROM form_entries ORDER BY id")
    for _ in range(2):
        create_app({"TESTING": True, "SECRET_KEY": "test", "DATABASE": app.config["DATABASE"]})
    assert sql("SELECT * FROM form_entries ORDER BY id") == before


def test_existing_data_survives_a_restart(app, sql, interview):
    answer(sql, interview, rating=4, comment="Good")
    create_app({"TESTING": True, "SECRET_KEY": "test", "DATABASE": app.config["DATABASE"]})
    assert sql("SELECT candidate_name FROM interviews") == [("Jan",)]
    assert sql("SELECT rating, comment FROM interview_answers") == [(4, "Good")]


def test_tables_are_added_to_a_database_that_had_none(tmp_path):
    path = str(tmp_path / "old.sqlite")
    app = create_app({"TESTING": True, "SECRET_KEY": "test", "DATABASE": path})
    con = sqlite3.connect(path)
    con.execute("DROP TABLE interview_answers")
    con.execute("DROP TABLE form_entries")
    con.commit()
    con.close()
    create_app({"TESTING": True, "SECRET_KEY": "test", "DATABASE": app.config["DATABASE"]})
    con = sqlite3.connect(path)
    try:
        assert con.execute("SELECT COUNT(*) FROM form_entries").fetchone() == (4,)
        assert con.execute("SELECT COUNT(*) FROM interview_answers").fetchone() == (0,)
    finally:
        con.close()


# --- the entries --------------------------------------------------------------------------------


@pytest.mark.parametrize(("en", "pl"), [("", "x"), ("x", ""), ("  ", "x"), ("x", "  ")])
def test_an_entry_needs_a_description_in_both_languages(sql, en, pl):
    with pytest.raises(sqlite3.IntegrityError):
        sql(
            "INSERT INTO form_entries (description_en, description_pl, sort_order)"
            " VALUES (?, ?, 9)",
            (en, pl),
        )


def test_the_description_follows_the_language(app):
    row = {"description_en": "Prioritisation", "description_pl": "Priorytetyzacja"}
    with app.test_request_context("/login", headers={}):
        assert interview_form.localized_description(row) == "Priorytetyzacja"  # default is Polish
    with app.test_request_context("/login", headers={"Cookie": "lang=en"}):
        assert interview_form.localized_description(row) == "Prioritisation"


def test_list_entries_returns_them_in_sort_order(app, sql):
    sql("UPDATE form_entries SET sort_order = 0 WHERE id = 4")
    with app.test_request_context("/login", headers={"Cookie": "lang=en"}):
        from app.db import get_db

        entries = interview_form.list_entries(get_db())
    assert [e["description"] for e in entries] == [
        "Process description",
        "Requirements description",
        "Prioritisation",
        "Process definition",
    ]
    assert set(entries[0]) == {"id", "description"}


# --- the answers --------------------------------------------------------------------------------


@pytest.mark.parametrize("rating", [1, 2, 3, 4, 5, None])
def test_valid_ratings_are_accepted(sql, interview, rating):
    answer(sql, interview, rating=rating)
    assert sql("SELECT rating FROM interview_answers") == [(rating,)]


@pytest.mark.parametrize("rating", [0, 6, -1, 2.5, "abc", ""])
def test_invalid_ratings_are_refused(sql, interview, rating):
    with pytest.raises(sqlite3.IntegrityError):
        answer(sql, interview, rating=rating)


def test_a_numeric_text_is_stored_as_the_integer(sql, interview):
    # the INTEGER column converts "3" on insert, so it passes as the number 3
    answer(sql, interview, rating="3")
    assert sql("SELECT rating, typeof(rating) FROM interview_answers") == [(3, "integer")]


def test_an_answer_may_be_completely_empty(sql, interview):
    answer(sql, interview)
    assert sql("SELECT rating, comment FROM interview_answers") == [(None, None)]


def test_one_answer_per_entry_and_interview(sql, interview):
    answer(sql, interview, entry_id=1)
    answer(sql, interview, entry_id=2)  # another entry is fine
    with pytest.raises(sqlite3.IntegrityError):
        answer(sql, interview, entry_id=1)


def test_an_answer_needs_an_existing_interview_and_entry(sql, interview):
    with pytest.raises(sqlite3.IntegrityError):
        answer(sql, 999)
    with pytest.raises(sqlite3.IntegrityError):
        answer(sql, interview, entry_id=999)


def test_an_entry_with_answers_cannot_be_deleted(sql, interview):
    answer(sql, interview, entry_id=1)
    with pytest.raises(sqlite3.IntegrityError):
        sql("DELETE FROM form_entries WHERE id = 1")
    sql("DELETE FROM form_entries WHERE id = 2")  # an unused one can go


def test_an_interview_with_answers_cannot_be_deleted(sql, interview):
    answer(sql, interview)
    with pytest.raises(sqlite3.IntegrityError):
        sql("DELETE FROM interviews WHERE id = ?", (interview,))
