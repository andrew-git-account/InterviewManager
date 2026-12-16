"""SP-023: HR cancels an interview (from any status except cancelled).

Clock fixed at 2026-12-10 12:00 in Warsaw (11:00 UTC). Ann (Java development / Senior) is
available on 2026-12-14 from 09:00Z to 11:00Z; the planned and done records sit at 09:00Z-10:00Z.
"""

import re
import threading
from datetime import UTC, datetime

import pytest

from app.slots import find_slots

NOW = datetime(2026, 12, 10, 11, 0, tzinfo=UTC)
SENIOR = 1
START, END = "2026-12-14T09:00:00Z", "2026-12-14T10:00:00Z"
ALREADY = "This interview is already cancelled."


@pytest.fixture(autouse=True)
def fixed_clock(app):
    app.config["NOW"] = lambda: NOW


@pytest.fixture
def hr(sign_in, sql):
    sql("INSERT INTO areas (name_en, name_pl) VALUES ('Java development', 'Programowanie w Javie')")
    return sign_in("hr")


@pytest.fixture
def ann(sql, make_user, hr):
    user_id = make_user("Ann", "interviewer")
    sql(
        "INSERT INTO interviewer_qualifications (user_id, area_id, seniority_id) VALUES (?, 1, ?)",
        (user_id, SENIOR),
    )
    sql(
        "INSERT INTO availability_windows (user_id, start_utc, end_utc) VALUES (?, ?, ?)",
        (user_id, "2026-12-14T09:00:00Z", "2026-12-14T11:00:00Z"),
    )
    return user_id


@pytest.fixture
def add(sql, hr, ann):
    """Insert a record of the given status (planned, done and cancelled get Ann's slot)."""

    def _add(status, name="Jan Kowalski"):
        slot = status != "new"
        sql(
            "INSERT INTO interviews (candidate_name, area_id, seniority_id, status, created_by_id,"
            " created_at, interviewer_id, booked_by_id, start_utc, end_utc)"
            " VALUES (?, 1, ?, ?, ?, '2026-12-01T08:00:00Z', ?, ?, ?, ?)",
            (
                name,
                SENIOR,
                status,
                hr,
                ann if slot else None,
                hr if slot else None,
                START if slot else None,
                END if slot else None,
            ),
        )
        record = sql("SELECT MAX(id) FROM interviews")[0][0]
        if status == "done":
            sql(
                "INSERT INTO interview_answers (interview_id, entry_id, rating, comment)"
                " VALUES (?, 1, 5, 'Good')",
                (record,),
            )
        return record

    return _add


def url(record):
    return f"/hr/candidates/{record}/cancel"


def row(sql, record):
    return sql("SELECT * FROM interviews WHERE id = ?", (record,))[0]


def status(sql, record):
    return sql("SELECT status FROM interviews WHERE id = ?", (record,))[0][0]


def lang(client, code):
    client.set_cookie("lang", code)


def actions(html, record_name):
    """The action cell of the row of this candidate on the HR list."""
    for tr in re.findall(r"<tr>(.*?)</tr>", html.split("<tbody>")[1], re.S):
        if f"<td>{record_name}</td>" in tr:
            return tr.split('<td class="actions">')[1]
    raise AssertionError(record_name)


# --- the action on the list ---------------------------------------------------------------------


@pytest.mark.parametrize("state", ["new", "planned", "done"])
def test_every_status_but_cancelled_has_a_cancel_action(client, hr, add, state):
    record = add(state, name="Candidate")
    lang(client, "en")
    cell = actions(client.get("/hr").get_data(as_text=True), "Candidate")
    assert f'href="{url(record)}">Cancel</a>' in cell


def test_a_cancelled_candidate_has_no_actions(client, hr, add):
    add("cancelled", name="Candidate")
    cell = actions(client.get("/hr").get_data(as_text=True), "Candidate")
    assert "<a " not in cell and "<button" not in cell


def test_the_cancel_action_is_translated(client, hr, add):
    add("planned", name="Candidate")
    lang(client, "pl")
    assert ">Anuluj</a>" in actions(client.get("/hr").get_data(as_text=True), "Candidate")


# --- the confirmation page ----------------------------------------------------------------------


def test_the_confirmation_page_shows_the_record_and_a_warning(client, hr, add):
    lang(client, "en")
    html = client.get(url(add("planned"))).get_data(as_text=True)
    summary = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.split("<dl")[1].split("</dl>")[0]))
    summary = summary.replace("&ndash;", "–")
    for part in ("Jan Kowalski", "Java development", "Senior", "Planned", "Ann", "Dec 14, 2026"):
        assert part in summary
    assert "10:00 AM – 11:00 AM" in summary
    assert "Cancelling cannot be undone." in html
    assert ">Cancel interview</button>" in html and 'href="/hr">Back</a>' in html
    assert f'method="post" action="{url(1)}"' in html


def test_the_confirmation_page_of_a_new_candidate_has_no_slot(client, hr, add):
    lang(client, "en")
    html = client.get(url(add("new"))).get_data(as_text=True)
    assert "New" in html and "Interviewer" not in html.split("<dl")[1].split("</dl>")[0]


def test_the_confirmation_page_is_in_polish(client, hr, add):
    lang(client, "pl")
    html = client.get(url(add("planned"))).get_data(as_text=True)
    assert "Anuluj rozmowę" in html and "Anulowania nie można cofnąć." in html and "Wróć" in html


def test_looking_at_the_page_changes_nothing(client, hr, add, sql):
    record = add("planned")
    before = row(sql, record)
    client.get(url(record))
    assert row(sql, record) == before


def test_an_unknown_record_is_404(client, hr):
    assert client.get(url(999)).status_code == 404
    assert client.post(url(999)).status_code == 404


def test_a_cancelled_record_redirects_with_a_message(client, hr, add, sql):
    record = add("cancelled")
    before = row(sql, record)
    lang(client, "en")
    for response in (client.get(url(record)), client.post(url(record))):
        assert response.status_code == 302 and response.headers["Location"] == "/hr"
    assert ALREADY in client.get("/hr").get_data(as_text=True)
    assert row(sql, record) == before


def test_the_already_cancelled_message_is_translated(client, hr, add):
    record = add("cancelled")
    lang(client, "pl")
    html = client.post(url(record), follow_redirects=True).get_data(as_text=True)
    assert "Ta rozmowa jest już anulowana." in html


# --- cancelling ---------------------------------------------------------------------------------


@pytest.mark.parametrize("state", ["new", "planned", "done"])
def test_cancelling_keeps_everything_but_the_status(client, hr, add, sql, state):
    record = add(state)
    before = row(sql, record)
    response = client.post(url(record))
    assert response.status_code == 302 and response.headers["Location"] == "/hr?status=cancelled"
    after = row(sql, record)
    assert after[4] == "cancelled"  # the status column
    assert after[:4] + after[5:] == before[:4] + before[5:]
    if state == "done":
        assert sql("SELECT rating, comment FROM interview_answers") == [(5, "Good")]


@pytest.mark.parametrize(
    ("code", "message"),
    [("en", "Interview cancelled: Jan Kowalski."), ("pl", "Anulowano rozmowę: Jan Kowalski.")],
)
def test_the_confirmation_is_shown_and_translated(client, hr, add, code, message):
    lang(client, code)
    html = client.post(url(add("planned")), follow_redirects=True).get_data(as_text=True)
    assert message in html and 'class="flash flash-success"' in html


def test_the_record_moves_to_the_cancelled_tab_and_the_counts_follow(client, hr, add):
    add("planned")
    lang(client, "en")
    client.post(url(add("new", name="Other")))
    html = client.get("/hr?status=cancelled").get_data(as_text=True)
    assert re.findall(r"<tr>\s*<td>(.*?)</td>", html.split("<tbody>")[1]) == ["Other"]
    assert re.findall(r'<a href="[^"]*"[^>]*>(\w+) <span class="count">(\d+)</span>', html) == [
        ("All", "2"),
        ("New", "0"),
        ("Planned", "1"),
        ("Done", "0"),
        ("Cancelled", "1"),
    ]


def test_cancelling_needs_a_post(client, hr, add, sql):
    record = add("planned")
    assert client.put(url(record)).status_code == 405
    assert client.delete(url(record)).status_code == 405
    assert status(sql, record) == "planned"


# --- what a cancelled record no longer does -----------------------------------------------------


def starts(app, area=1):
    with app.app_context():
        from app.db import get_db

        return [s.start.strftime("%H:%M") for s in find_slots(get_db(), area, SENIOR, 60)]


@pytest.mark.parametrize("state", ["planned", "done"])
def test_the_time_is_free_again(app, client, hr, add, state):
    record = add(state)
    assert starts(app) == ["10:00"]  # 09:00Z-10:00Z is taken: only the 10:00Z start is left
    client.post(url(record))
    assert starts(app) == ["09:00", "09:30", "10:00"]


def test_the_window_can_be_changed_over_a_cancelled_interview(client, hr, add, sql, ann, sign_in):
    record = add("planned")
    window = sql("SELECT id FROM availability_windows")[0][0]
    interviewer = client.application.test_client()
    interviewer.post("/login", data={"user_id": ann})
    assert interviewer.delete(f"/interviewer/availability/{window}").status_code == 400
    client.post(url(record))
    assert interviewer.delete(f"/interviewer/availability/{window}").status_code == 204


def test_a_cancelled_planned_interview_leaves_the_interviewer_pages(app, client, hr, add, ann):
    record = add("planned")
    client.post(url(record))
    interviewer = app.test_client()
    interviewer.post("/login", data={"user_id": ann})
    interviewer.set_cookie("lang", "en")
    html = interviewer.get("/interviewer").get_data(as_text=True)
    assert "Jan Kowalski" not in html
    assert "There are no interviews to conduct." in html
    found = interviewer.get(
        "/interviewer/availability/interviews",
        query_string={"start": "2026-12-10T00:00:00", "end": "2026-12-25T00:00:00"},
    ).get_json()
    assert found == []
    assert interviewer.get(f"/interviewer/interviews/{record}/conduct").status_code == 302


def test_a_cancelled_done_interview_leaves_the_conducted_card_and_its_form(
    app, client, hr, add, ann
):
    record = add("done")
    interviewer = app.test_client()
    interviewer.post("/login", data={"user_id": ann})
    assert interviewer.get(f"/interviewer/interviews/{record}/form").status_code == 200
    client.post(url(record))
    interviewer.set_cookie("lang", "en")
    assert "There are no conducted interviews yet." in interviewer.get("/interviewer").get_data(
        as_text=True
    )
    assert interviewer.get(f"/interviewer/interviews/{record}/form").status_code == 404


def test_a_cancelled_interview_is_not_on_the_scheduled_list(client, hr, add):
    record = add("planned")
    assert "Jan Kowalski" in client.get("/interviews").get_data(as_text=True)
    client.post(url(record), follow_redirects=True)  # also shows the confirmation message
    assert "Jan Kowalski" not in client.get("/interviews").get_data(as_text=True)


def test_a_cancelled_record_cannot_be_arranged_booked_or_conducted(client, hr, add, sql, ann):
    record = add("new")
    client.post(url(record))
    before = row(sql, record)
    assert client.get(f"/hr/candidates/{record}/arrange").status_code == 302
    booked = client.post(
        f"/hr/candidates/{record}/book",
        data={"duration": 60, "interviewer": ann, "start": START},
    )
    assert booked.status_code == 302 and booked.headers["Location"] == "/hr"
    assert row(sql, record) == before
    done = add("cancelled")
    interviewer = client.application.test_client()
    interviewer.post("/login", data={"user_id": ann})
    assert interviewer.post(f"/interviewer/interviews/{done}/conduct").status_code == 302
    assert status(sql, done) == "cancelled"


# --- repeated and simultaneous cancels ----------------------------------------------------------


def test_a_second_cancel_does_nothing_more(client, hr, add, sql):
    record = add("planned")
    client.post(url(record))
    after_first = row(sql, record)
    lang(client, "en")
    response = client.post(url(record), follow_redirects=True)
    assert ALREADY in response.get_data(as_text=True)
    assert row(sql, record) == after_first


def test_two_simultaneous_cancels_cancel_once(app, hr, add, sql):
    record = add("planned")
    barrier = threading.Barrier(2)
    results = []

    def attempt():
        client = app.test_client()
        client.post("/login", data={"user_id": hr})
        barrier.wait()
        try:
            response = client.post(url(record))
            results.append((response.status_code, response.headers["Location"]))
        except Exception as error:  # a crash must fail the test
            results.append(error)

    threads = [threading.Thread(target=attempt) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == [(302, "/hr"), (302, "/hr?status=cancelled")]
    assert status(sql, record) == "cancelled"


# --- access -------------------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["interviewer", "admin"])
def test_other_roles_get_403(client, sign_in, add, sql, role):
    record = add("planned")
    client.post("/logout")
    sign_in(role)
    assert client.get(url(record)).status_code == 403
    assert client.post(url(record)).status_code == 403
    assert status(sql, record) == "planned"


def test_signed_out_visitors_are_sent_to_login(client, add, sql):
    record = add("planned")
    client.post("/logout")
    for response in (client.get(url(record)), client.post(url(record))):
        assert response.status_code == 302 and response.headers["Location"] == "/login"
    assert status(sql, record) == "planned"
