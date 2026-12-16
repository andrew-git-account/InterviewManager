"""SP-020: an interviewer conducts an interview and closes it (it becomes done).

Clock fixed at 2026-12-14 10:30 UTC. Ann's interview (Jan) ran from 09:00Z to 10:00Z; a second
one (Ewa) starts at 12:00Z. Since SP-022 an interview can be conducted before it has started.
"""

import re
import threading
from datetime import UTC, datetime

import pytest

NOW = datetime(2026, 12, 14, 10, 30, tzinfo=UTC)
SENIOR = 1
JAN = ("Jan Kowalski", "2026-12-14T09:00:00Z", "2026-12-14T10:00:00Z")
EWA = ("Ewa Nowak", "2026-12-14T12:00:00Z", "2026-12-14T13:00:00Z")
CLOSED = "Interview closed: Jan Kowalski."


@pytest.fixture(autouse=True)
def fixed_clock(app):
    app.config["NOW"] = lambda: NOW


@pytest.fixture
def java(sql):
    sql("INSERT INTO areas (name_en, name_pl) VALUES ('Java development', 'Programowanie w Javie')")
    return 1


@pytest.fixture
def hr_id(make_user):
    return make_user("Hanna", "hr")


@pytest.fixture
def ann(sign_in, java):
    return sign_in("interviewer")


@pytest.fixture
def add(sql, java, hr_id):
    """Insert an interview record for an interviewer and return its id."""

    def _add(interviewer, who=JAN, status="planned"):
        name, start, end = who
        sql(
            "INSERT INTO interviews (candidate_name, area_id, seniority_id, status, created_by_id,"
            " created_at, interviewer_id, booked_by_id, start_utc, end_utc)"
            " VALUES (?, ?, ?, ?, ?, '2026-12-01T08:00:00Z', ?, ?, ?, ?)",
            (name, java, SENIOR, status, hr_id, interviewer, hr_id, start, end),
        )
        return sql("SELECT MAX(id) FROM interviews")[0][0]

    return _add


def url(interview_id):
    return f"/interviewer/interviews/{interview_id}/conduct"


def lang(client, code):
    client.set_cookie("lang", code)


def answers(sql, interview_id):
    return sql(
        "SELECT entry_id, rating, comment FROM interview_answers WHERE interview_id = ?"
        " ORDER BY entry_id",
        (interview_id,),
    )


def status(sql, interview_id):
    return sql("SELECT status FROM interviews WHERE id = ?", (interview_id,))[0][0]


def card_rows(html, card="to-conduct"):
    body = html.split(f'id="{card}"')[1].split("</section>")[0]
    rows = (
        re.findall(r"<tr>(.*?)</tr>", body.split("<tbody>")[1], re.S) if "<tbody>" in body else []
    )
    return [
        [
            re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", cell.replace("&ndash;", "–"))).strip()
            for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        ]
        for row in rows
    ]


# --- the list on the main page ------------------------------------------------------------------


def test_the_card_lists_own_planned_interviews_by_start(client, ann, add, make_user):
    add(ann, EWA)
    add(ann, JAN)
    add(make_user("Bob", "interviewer"), ("Not Mine", *JAN[1:]))
    lang(client, "en")
    rows = card_rows(client.get("/interviewer").get_data(as_text=True))
    assert rows == [
        [
            "Jan Kowalski",
            "Java development",
            "Senior",
            "Dec 14, 2026",
            "10:00 AM – 11:00 AM",
            "Conduct",
        ],
        ["Ewa Nowak", "Java development", "Senior", "Dec 14, 2026", "1:00 PM – 2:00 PM", "Conduct"],
    ]


def test_a_done_interview_is_not_listed_as_to_conduct(client, ann, add):
    add(ann, JAN, status="done")
    lang(client, "en")
    html = client.get("/interviewer").get_data(as_text=True)
    assert card_rows(html) == []
    assert "There are no interviews to conduct." in html


def test_every_row_has_a_conduct_button_even_before_the_start(client, ann, add):
    started = add(ann, JAN)
    later = add(ann, EWA)
    lang(client, "en")
    html = client.get("/interviewer").get_data(as_text=True)
    assert f'href="{url(started)}"' in html and f'href="{url(later)}"' in html
    assert html.count(">Conduct</a>") == 2


def test_the_card_is_translated_and_escapes_names(client, ann, add):
    add(ann, ("<b>x</b>", *JAN[1:]))
    lang(client, "pl")
    html = client.get("/interviewer").get_data(as_text=True)
    assert "Rozmowy do przeprowadzenia" in html and ">Przeprowadź<" in html
    assert "&lt;b&gt;x&lt;/b&gt;" in html and "<b>x</b>" not in html


def test_an_empty_card_says_so(client, ann):
    lang(client, "en")
    assert "There are no interviews to conduct." in client.get("/interviewer").get_data(
        as_text=True
    )


# --- the form -----------------------------------------------------------------------------------


def test_the_form_shows_the_candidate_and_the_entries_in_order(client, ann, add):
    lang(client, "en")
    html = client.get(url(add(ann))).get_data(as_text=True)
    summary = re.sub(
        r"\s+",
        " ",
        re.sub(r"<[^>]+>", " ", html.split("<dl")[1].split("</dl>")[0].replace("&ndash;", "–")),
    )
    for text in (
        "Jan Kowalski",
        "Java development",
        "Senior",
        "Dec 14, 2026",
        "10:00 AM – 11:00 AM",
    ):
        assert text in summary
    legends = re.findall(r"<legend>(.*?)</legend>", html)
    assert legends == [
        "Requirements description",
        "Prioritisation",
        "Process definition",
        "Process description",
    ]
    assert html.count('type="radio"') == 4 * 6 and html.count("<textarea") == 4
    assert re.findall(r'name="rating-1" value="(\d?)"', html) == ["", "1", "2", "3", "4", "5"]
    assert 'name="rating-1" value="" checked' in html
    assert ">Close interview</button>" in html
    assert 'class="btn btn-outline" href="/interviewer">Back</a>' in html
    assert "Cancel" not in html


def test_the_form_is_in_polish(client, ann, add):
    lang(client, "pl")
    html = client.get(url(add(ann))).get_data(as_text=True)
    assert "Opis wymagań" in html and "Priorytetyzacja" in html
    assert "Zamknij rozmowę" in html and "Bez oceny" in html and "Wróć" in html


# --- closing ------------------------------------------------------------------------------------


def post(client, interview_id, **fields):
    return client.post(url(interview_id), data=fields)


def test_closing_stores_an_answer_per_entry_and_marks_it_done(client, ann, add, sql):
    interview = add(ann)
    response = post(
        client,
        interview,
        **{
            "rating-1": "5",
            "comment-1": "  Very good \n second line ",
            "rating-2": "1",
            "comment-3": "Only a comment",
        },
    )
    assert response.status_code == 302 and response.headers["Location"] == "/interviewer"
    assert status(sql, interview) == "done"
    assert answers(sql, interview) == [
        (1, 5, "Very good \n second line"),
        (2, 1, None),
        (3, None, "Only a comment"),
        (4, None, None),
    ]


def test_everything_may_be_left_empty(client, ann, add, sql):
    interview = add(ann)
    assert post(client, interview).status_code == 302
    assert status(sql, interview) == "done"
    assert answers(sql, interview) == [
        (1, None, None),
        (2, None, None),
        (3, None, None),
        (4, None, None),
    ]


def test_a_blank_comment_and_the_no_rating_choice_become_null(client, ann, add, sql):
    interview = add(ann)
    post(client, interview, **{"rating-1": "", "comment-1": "   ", "rating-2": "3"})
    assert answers(sql, interview)[:2] == [(1, None, None), (2, 3, None)]


@pytest.mark.parametrize(
    ("code", "message"),
    [("en", CLOSED), ("pl", "Zamknięto rozmowę: Jan Kowalski.")],
)
def test_the_confirmation_is_shown_and_translated(client, ann, add, code, message):
    lang(client, code)
    response = client.post(url(add(ann)), data={}, follow_redirects=True)
    html = response.get_data(as_text=True)
    assert message in html and 'class="flash flash-success"' in html


def test_the_closed_interview_moves_from_the_to_conduct_card_to_conducted(client, ann, add):
    interview = add(ann)
    post(client, interview)
    html = client.get("/interviewer").get_data(as_text=True)
    assert card_rows(html) == []
    assert [row[0] for row in card_rows(html, "conducted")] == ["Jan Kowalski"]


def test_a_comment_of_2000_characters_is_accepted(client, ann, add, sql):
    interview = add(ann)
    assert post(client, interview, **{"comment-1": "x" * 2000}).status_code == 302
    assert len(answers(sql, interview)[0][2]) == 2000


# --- validation ---------------------------------------------------------------------------------


@pytest.mark.parametrize("rating", ["0", "6", "-1", "x", "1.5", "55"])
def test_an_invalid_rating_is_refused_inline_and_nothing_changes(client, ann, add, sql, rating):
    interview = add(ann)
    lang(client, "en")
    response = post(client, interview, **{"rating-2": rating, "comment-2": "Typed text"})
    html = response.get_data(as_text=True)
    assert response.status_code == 400
    assert html.count("Select a rating from 1 to 5.") == 1 and 'class="field-error"' in html
    assert ">Typed text</textarea>" in html  # the typed values are kept
    assert status(sql, interview) == "planned" and answers(sql, interview) == []


def test_a_comment_over_2000_characters_is_refused(client, ann, add, sql):
    interview = add(ann)
    lang(client, "en")
    response = post(client, interview, **{"comment-1": "x" * 2001})
    assert response.status_code == 400
    assert "Comment must be at most 2000 characters." in response.get_data(as_text=True)
    assert status(sql, interview) == "planned" and answers(sql, interview) == []


def test_a_chosen_rating_is_kept_when_the_form_is_refused(client, ann, add):
    interview = add(ann)
    html = post(client, interview, **{"rating-1": "4", "rating-2": "9"}).get_data(as_text=True)
    assert 'name="rating-1" value="4" checked' in html
    assert 'name="rating-1" value="" checked' not in html


@pytest.mark.parametrize("field", ["rating-99", "comment-99"])
def test_an_unknown_entry_is_refused(client, ann, add, sql, field):
    interview = add(ann)
    lang(client, "en")
    response = post(client, interview, **{field: "1"})
    assert response.status_code == 400
    assert "The form contains an unknown entry." in response.get_data(as_text=True)
    assert status(sql, interview) == "planned"


def test_the_refusals_are_translated(client, ann, add):
    interview = add(ann)
    lang(client, "pl")
    html = post(client, interview, **{"rating-1": "9"}).get_data(as_text=True)
    assert "Wybierz ocenę od 1 do 5." in html


# --- not started, not planned, not mine ---------------------------------------------------------


def test_an_interview_that_has_not_started_can_be_opened_and_closed(client, ann, add, sql):
    later = add(ann, EWA)
    assert client.get(url(later)).status_code == 200
    response = post(client, later, **{"rating-1": "5", "comment-2": "Early"})
    assert response.status_code == 302 and response.headers["Location"] == "/interviewer"
    assert status(sql, later) == "done"
    assert answers(sql, later) == [
        (1, 5, None),
        (2, None, "Early"),
        (3, None, None),
        (4, None, None),
    ]


def test_an_interview_far_in_the_future_can_be_closed_and_read_back(client, ann, add, sql):
    far = add(ann, ("Far Away", "2027-03-01T09:00:00Z", "2027-03-01T10:00:00Z"))
    post(client, far, **{"rating-3": "2"})
    assert status(sql, far) == "done"
    assert client.get(f"/interviewer/interviews/{far}/form").status_code == 200


def test_the_not_started_message_no_longer_exists(client, ann, add):
    lang(client, "en")
    html = client.get(url(add(ann, EWA)), follow_redirects=True).get_data(as_text=True)
    assert "has not started yet" not in html and "Conduct interview" in html


def test_a_done_interview_cannot_be_conducted_again(client, ann, add, sql):
    interview = add(ann)
    post(client, interview, **{"rating-1": "5"})
    before = answers(sql, interview)
    lang(client, "en")
    for response in (client.get(url(interview)), post(client, interview, **{"rating-1": "1"})):
        assert response.status_code == 302 and response.headers["Location"] == "/interviewer"
    assert "Only a planned interview can be conducted." in client.get("/interviewer").get_data(
        as_text=True
    )
    assert answers(sql, interview) == before  # a double submit stores the answers once


def test_the_not_planned_message_is_translated(client, ann, add):
    interview = add(ann)
    post(client, interview)
    lang(client, "pl")
    html = client.get(url(interview), follow_redirects=True).get_data(as_text=True)
    assert "Przeprowadzić można tylko zaplanowaną rozmowę." in html


def test_an_unknown_interview_is_404(client, ann):
    assert client.get(url(999)).status_code == 404
    assert post(client, 999).status_code == 404


def test_another_interviewers_interview_is_404(client, ann, add, make_user, sql):
    other = add(make_user("Bob", "interviewer"))
    assert client.get(url(other)).status_code == 404
    assert post(client, other).status_code == 404
    assert status(sql, other) == "planned" and answers(sql, other) == []


def test_a_new_candidate_without_an_interview_is_404(client, ann, sql, java, hr_id):
    sql(
        "INSERT INTO interviews (candidate_name, area_id, seniority_id, status, created_by_id,"
        " created_at) VALUES ('New', ?, 1, 'new', ?, '2026-12-01T08:00:00Z')",
        (java, hr_id),
    )
    assert client.get(url(1)).status_code == 404


# --- a race -------------------------------------------------------------------------------------


def test_two_simultaneous_closes_store_the_answers_once(app, ann, add, sql):
    interview = add(ann)
    barrier = threading.Barrier(2)
    results = []

    def attempt():
        client = app.test_client()
        client.post("/login", data={"user_id": ann})
        barrier.wait()
        try:
            results.append(client.post(url(interview), data={"rating-1": "5"}).status_code)
        except Exception as error:  # a crash (for example a unique violation) must fail the test
            results.append(error)

    threads = [threading.Thread(target=attempt) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results == [302, 302]  # the loser is sent back with a message, not an error
    assert status(sql, interview) == "done"
    assert len(answers(sql, interview)) == 4


# --- access -------------------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["hr", "admin"])
def test_other_roles_get_403(client, sign_in, ann, add, sql, role):
    interview = add(ann)
    client.post("/logout")
    sign_in(role)
    assert client.get(url(interview)).status_code == 403
    assert post(client, interview).status_code == 403
    assert status(sql, interview) == "planned"


def test_signed_out_visitors_are_sent_to_login(client, ann, add, sql):
    interview = add(ann)
    client.post("/logout")
    for response in (client.get(url(interview)), post(client, interview)):
        assert response.status_code == 302 and response.headers["Location"] == "/login"
    assert status(sql, interview) == "planned"


# --- a done interview still counts --------------------------------------------------------------


def test_a_done_interview_still_takes_up_its_time_and_shows_as_done_for_hr(
    app, client, ann, add, sql, java, sign_in
):
    from app.db import init_db  # noqa: F401
    from app.slots import find_slots

    sql(
        "INSERT INTO interviewer_qualifications (user_id, area_id, seniority_id) VALUES (?, ?, 1)",
        (ann, java),
    )
    sql(
        "INSERT INTO availability_windows (user_id, start_utc, end_utc) VALUES (?, ?, ?)",
        (ann, "2026-12-15T09:00:00Z", "2026-12-15T11:00:00Z"),
    )
    interview = add(ann, ("Jan Kowalski", "2026-12-15T09:00:00Z", "2026-12-15T10:00:00Z"))
    app.config["NOW"] = lambda: datetime(2026, 12, 15, 9, 30, tzinfo=UTC)
    post(client, interview)
    assert status(sql, interview) == "done"
    with app.app_context():
        from app.db import get_db

        starts = [s.start.strftime("%H:%M") for s in find_slots(get_db(), java, 1, 60)]
    assert starts == ["10:00"]  # 09:00-10:00 is still taken by the done interview
    client.post("/logout")
    sign_in("hr")
    lang(client, "en")
    html = client.get("/hr?status=done").get_data(as_text=True)
    assert "Jan Kowalski" in html and "Done" in html
    assert "Jan Kowalski" in client.get("/interviews").get_data(as_text=True)
