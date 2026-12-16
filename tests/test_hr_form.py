"""SP-024: HR opens the filled interview form of a done interview, read-only."""

import re

import pytest

START, END = "2026-12-14T09:00:00Z", "2026-12-14T10:00:00Z"


@pytest.fixture
def hr(sign_in, sql):
    sql("INSERT INTO areas (name_en, name_pl) VALUES ('Java development', 'Programowanie w Javie')")
    return sign_in("hr")


@pytest.fixture
def ann(make_user, hr):
    return make_user("Ann", "interviewer")


@pytest.fixture
def add(sql, hr, ann):
    def _add(status, name="Jan Kowalski", interviewer=None):
        slot = status != "new"
        sql(
            "INSERT INTO interviews (candidate_name, area_id, seniority_id, status, created_by_id,"
            " created_at, interviewer_id, booked_by_id, start_utc, end_utc)"
            " VALUES (?, 1, 1, ?, ?, '2026-12-01T08:00:00Z', ?, ?, ?, ?)",
            (
                name,
                status,
                hr,
                (interviewer or ann) if slot else None,
                hr if slot else None,
                START if slot else None,
                END if slot else None,
            ),
        )
        return sql("SELECT MAX(id) FROM interviews")[0][0]

    return _add


def fill(sql, record, rows):
    for entry, (rating, comment) in rows.items():
        sql(
            "INSERT INTO interview_answers (interview_id, entry_id, rating, comment)"
            " VALUES (?, ?, ?, ?)",
            (record, entry, rating, comment),
        )


def url(record):
    return f"/hr/candidates/{record}/form"


def lang(client, code):
    client.set_cookie("lang", code)


def text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.replace("&ndash;", "–"))).strip()


def blocks(html):
    return [text(b) for b in re.findall(r'<div class="entry answer">(.*?)</div>', html, re.S)]


# --- the action ---------------------------------------------------------------------------------


def test_only_done_rows_have_a_view_form_action(client, hr, add):
    done = add("done", name="D")
    for state in ("new", "planned", "cancelled"):
        add(state, name=state.upper())
    lang(client, "en")
    html = client.get("/hr").get_data(as_text=True)
    assert re.findall(r'href="(/hr/candidates/\d+/form)"[^>]*>([^<]*)<', html) == [
        (url(done), "View form")
    ]


def test_the_action_is_translated(client, hr, add):
    add("done")
    lang(client, "pl")
    assert ">Zobacz formularz</a>" in client.get("/hr").get_data(as_text=True)


# --- the page -----------------------------------------------------------------------------------


def test_the_page_shows_the_interview_and_every_answer_in_order(client, hr, add, sql):
    record = add("done")
    fill(
        sql,
        record,
        {3: (2, "Weak"), 1: (5, "Clear"), 2: (None, None), 4: (None, "Only a comment")},
    )
    lang(client, "en")
    html = client.get(url(record)).get_data(as_text=True)
    assert "<h1>Interview form</h1>" in html
    summary = text(html.split("<dl")[1].split("</dl>")[0])
    for label, value in (
        ("Candidate", "Jan Kowalski"),
        ("Area", "Java development"),
        ("Seniority level", "Senior"),
        ("Interviewer", "Ann"),
        ("Date", "Dec 14, 2026"),
    ):
        assert f"{label} {value}" in summary
    assert "10:00 AM – 11:00 AM" in summary
    assert blocks(html) == [
        "Requirements description Rating: 5 Comment: Clear",
        "Prioritisation Rating: No rating Comment: No comment",
        "Process definition Rating: 2 Comment: Weak",
        "Process description Rating: No rating Comment: Only a comment",
    ]
    assert 'class="back-link" href="/hr">Back to the HR area</a>' in html


def test_the_page_is_in_polish(client, hr, add, sql):
    record = add("done")
    fill(sql, record, {1: (None, None)})
    lang(client, "pl")
    html = client.get(url(record)).get_data(as_text=True)
    assert "Formularz rozmowy" in html and "Opis wymagań" in html
    assert "Prowadzący rozmowę Ann" in text(html.split("<dl")[1].split("</dl>")[0])
    assert "Bez oceny" in html and "Brak komentarza" in html and "Wróć do obszaru HR" in html


def test_comments_are_escaped_and_keep_their_line_breaks(client, hr, add, sql):
    record = add("done")
    fill(sql, record, {1: (None, "<script>alert(1)</script>\nsecond")})
    html = client.get(url(record)).get_data(as_text=True)
    assert "<script>alert(1)" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;\nsecond" in html


def test_the_interviewer_name_is_escaped(client, hr, add, make_user):
    record = add("done", interviewer=make_user("<i>Eve</i>", "interviewer"))
    html = client.get(url(record)).get_data(as_text=True)
    assert "&lt;i&gt;Eve&lt;/i&gt;" in html and "<i>Eve</i>" not in html


def test_the_page_is_read_only(client, hr, add, sql):
    record = add("done")
    fill(sql, record, {1: (3, "x")})
    body = client.get(url(record)).get_data(as_text=True).split('id="filled-form"')[1]
    assert "<form" not in body and "<input" not in body and "<textarea" not in body
    assert "<button" not in body
    for method in (client.post, client.put, client.delete):
        assert method(url(record)).status_code == 405
    assert sql("SELECT rating FROM interview_answers") == [(3,)]


def test_a_done_interview_without_answers_shows_the_summary_only(client, hr, add):
    record = add("done")
    html = client.get(url(record)).get_data(as_text=True)
    assert client.get(url(record)).status_code == 200 and blocks(html) == []


# --- the 404 cases ------------------------------------------------------------------------------


def test_an_unknown_record_is_404(client, hr):
    assert client.get(url(999)).status_code == 404


@pytest.mark.parametrize("state", ["new", "planned", "cancelled"])
def test_a_record_that_is_not_done_is_404(client, hr, add, sql, state):
    record = add(state)
    if state == "cancelled":
        fill(sql, record, {1: (4, "kept but hidden")})
    assert client.get(url(record)).status_code == 404


# --- access -------------------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["interviewer", "admin"])
def test_other_roles_get_403(client, sign_in, add, role):
    record = add("done")
    client.post("/logout")
    sign_in(role)
    assert client.get(url(record)).status_code == 403


def test_signed_out_visitors_are_sent_to_login(client, add):
    record = add("done")
    client.post("/logout")
    response = client.get(url(record))
    assert response.status_code == 302 and response.headers["Location"] == "/login"


def test_the_interviewers_own_page_is_unchanged(client, add, sql, ann):
    record = add("done")
    fill(sql, record, {1: (4, "ok")})
    client.post("/logout")
    client.post("/login", data={"user_id": ann})
    lang(client, "en")
    html = client.get(f"/interviewer/interviews/{record}/form").get_data(as_text=True)
    assert 'href="/interviewer">Back to the interviewer area</a>' in html
    assert "Interviewer" not in html.split("<dl")[1].split("</dl>")[0]
    assert blocks(html)[0] == "Requirements description Rating: 4 Comment: ok"
