"""SP-021: the interviewer reads the filled form of an interview they conducted (read-only)."""

import re
from datetime import UTC, datetime

import pytest

NOW = datetime(2026, 12, 14, 10, 30, tzinfo=UTC)
JAN = ("Jan Kowalski", "2026-12-14T09:00:00Z", "2026-12-14T10:00:00Z")
OLDER = ("Older Candidate", "2026-12-10T09:00:00Z", "2026-12-10T10:00:00Z")


@pytest.fixture(autouse=True)
def fixed_clock(app):
    app.config["NOW"] = lambda: NOW


@pytest.fixture
def hr_id(make_user, sql):
    sql("INSERT INTO areas (name_en, name_pl) VALUES ('Java development', 'Programowanie w Javie')")
    return make_user("Hanna", "hr")


@pytest.fixture
def ann(sign_in, hr_id):
    return sign_in("interviewer")


@pytest.fixture
def add(sql, hr_id):
    def _add(interviewer, who=JAN, status="done"):
        name, start, end = who
        sql(
            "INSERT INTO interviews (candidate_name, area_id, seniority_id, status, created_by_id,"
            " created_at, interviewer_id, booked_by_id, start_utc, end_utc)"
            " VALUES (?, 1, 1, ?, ?, '2026-12-01T08:00:00Z', ?, ?, ?, ?)",
            (name, status, hr_id, interviewer, hr_id, start, end),
        )
        return sql("SELECT MAX(id) FROM interviews")[0][0]

    return _add


def fill(sql, interview, rows):
    """Store answers: ``rows`` maps entry id to (rating, comment)."""
    for entry, (rating, comment) in rows.items():
        sql(
            "INSERT INTO interview_answers (interview_id, entry_id, rating, comment)"
            " VALUES (?, ?, ?, ?)",
            (interview, entry, rating, comment),
        )


def url(interview_id):
    return f"/interviewer/interviews/{interview_id}/form"


def lang(client, code):
    client.set_cookie("lang", code)


def text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.replace("&ndash;", "–"))).strip()


# --- the list on the main page ------------------------------------------------------------------


def test_the_card_lists_own_done_interviews_newest_first_with_a_view_link(
    client, ann, add, make_user
):
    old, new = add(ann, OLDER), add(ann, JAN)
    add(make_user("Bob", "interviewer"), ("Not Mine", *JAN[1:]))
    add(ann, ("Still Planned", "2026-12-20T09:00:00Z", "2026-12-20T10:00:00Z"), status="planned")
    lang(client, "en")
    body = client.get("/interviewer").get_data(as_text=True).split('id="conducted"')[1]
    body = body.split("</section>")[0]
    names = re.findall(r"<tr>\s*<td>(.*?)</td>", body)
    assert names == ["Jan Kowalski", "Older Candidate"]
    assert re.findall(r'href="(/interviewer/interviews/\d+/form)"', body) == [url(new), url(old)]


def test_an_empty_card_says_so_and_is_translated(client, ann):
    lang(client, "en")
    assert "There are no conducted interviews yet." in client.get("/interviewer").get_data(
        as_text=True
    )
    lang(client, "pl")
    html = client.get("/interviewer").get_data(as_text=True)
    assert "Nie przeprowadzono jeszcze żadnych rozmów." in html and "Przeprowadzone rozmowy" in html


# --- the page -----------------------------------------------------------------------------------


def test_the_page_shows_the_candidate_and_every_answer_in_order(client, ann, add, sql):
    interview = add(ann)
    fill(
        sql,
        interview,
        {
            3: (2, "Weak on the process"),
            1: (5, "Clear"),
            2: (None, None),
            4: (None, "Only a comment"),
        },
    )
    lang(client, "en")
    html = client.get(url(interview)).get_data(as_text=True)
    assert "<h1>Interview form</h1>" in html
    summary = text(html.split("<dl")[1].split("</dl>")[0])
    for part in (
        "Jan Kowalski",
        "Java development",
        "Senior",
        "Dec 14, 2026",
        "10:00 AM – 11:00 AM",
    ):
        assert part in summary
    assert re.findall(r"<h2>(.*?)</h2>", html) == [
        "Requirements description",
        "Prioritisation",
        "Process definition",
        "Process description",
    ]
    blocks = [text(b) for b in re.findall(r'<div class="entry answer">(.*?)</div>', html, re.S)]
    assert blocks == [
        "Requirements description Rating: 5 Comment: Clear",
        "Prioritisation Rating: No rating Comment: No comment",
        "Process definition Rating: 2 Comment: Weak on the process",
        "Process description Rating: No rating Comment: Only a comment",
    ]


def test_the_page_is_in_polish(client, ann, add, sql):
    interview = add(ann)
    fill(sql, interview, {1: (None, None)})
    lang(client, "pl")
    html = client.get(url(interview)).get_data(as_text=True)
    assert "Formularz rozmowy" in html and "Opis wymagań" in html
    assert "Bez oceny" in html and "Brak komentarza" in html and "Ocena" in html


def test_comments_are_escaped_and_keep_their_line_breaks(client, ann, add, sql):
    interview = add(ann)
    fill(sql, interview, {1: (None, "<script>alert(1)</script>\nsecond line")})
    html = client.get(url(interview)).get_data(as_text=True)
    assert "<script>alert(1)" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;\nsecond line" in html
    assert 'class="comment-text"' in html  # styled with white-space: pre-wrap


def test_the_page_has_no_form_fields_or_buttons_that_change_data(client, ann, add, sql):
    interview = add(ann)
    fill(sql, interview, {1: (3, "x")})
    body = client.get(url(interview)).get_data(as_text=True).split('id="filled-form"')[1]
    assert "<form" not in body and "<input" not in body and "<textarea" not in body
    assert "<button" not in body
    for method in (client.post, client.put, client.delete):
        assert method(url(interview)).status_code == 405
    assert sql("SELECT rating FROM interview_answers") == [(3,)]


# --- who may read it ----------------------------------------------------------------------------


def test_an_unknown_interview_is_404(client, ann):
    assert client.get(url(999)).status_code == 404


def test_another_interviewers_interview_is_404(client, ann, add, make_user):
    assert client.get(url(add(make_user("Bob", "interviewer")))).status_code == 404


def test_an_interview_that_is_not_done_is_404(client, ann, add):
    assert client.get(url(add(ann, status="planned"))).status_code == 404


@pytest.mark.parametrize("role", ["hr", "admin"])
def test_other_roles_get_403(client, sign_in, ann, add, role):
    interview = add(ann)
    client.post("/logout")
    sign_in(role)
    assert client.get(url(interview)).status_code == 403


def test_signed_out_visitors_are_sent_to_login(client, ann, add):
    interview = add(ann)
    client.post("/logout")
    response = client.get(url(interview))
    assert response.status_code == 302 and response.headers["Location"] == "/login"


# --- the whole thing ----------------------------------------------------------------------------


def test_close_an_interview_then_read_it_back(client, ann, add):
    interview = add(ann, status="planned")
    client.post(
        f"/interviewer/interviews/{interview}/conduct",
        data={"rating-1": "4", "comment-1": "Solid", "comment-3": "Needs work"},
    )
    lang(client, "en")
    html = client.get(url(interview)).get_data(as_text=True)
    blocks = [text(b) for b in re.findall(r'<div class="entry answer">(.*?)</div>', html, re.S)]
    assert blocks == [
        "Requirements description Rating: 4 Comment: Solid",
        "Prioritisation Rating: No rating Comment: No comment",
        "Process definition Rating: No rating Comment: Needs work",
        "Process description Rating: No rating Comment: No comment",
    ]
