"""SP-018: the arrange page of a new candidate, and the whole HR flow around it.

Clock fixed at 2026-12-10 12:00 in Warsaw (11:00 UTC). Ann (Java development / Senior) is
available on 2026-12-14 from 09:00Z to 11:00Z, so a 60-minute slot starts at 09:00Z, 09:30Z or
10:00Z (10:00, 10:30 or 11:00 in Warsaw).
"""

import re
import sqlite3
from datetime import UTC, datetime

import pytest

NOW = datetime(2026, 12, 10, 11, 0, tzinfo=UTC)
SENIOR, REGULAR = 1, 2
NOT_NEW = "An interview can only be arranged for a new candidate."


@pytest.fixture(autouse=True)
def fixed_clock(app):
    app.config["NOW"] = lambda: NOW


@pytest.fixture
def hr(sign_in):
    return sign_in("hr")


@pytest.fixture
def areas(sql):
    sql("INSERT INTO areas (name_en, name_pl) VALUES ('Java development', 'Programowanie w Javie')")
    sql("INSERT INTO areas (name_en, name_pl) VALUES ('Business Analyst', 'Analityk biznesowy')")
    return {"java": 1, "ba": 2}


def interviewer(
    sql, make_user, name, area, level, start="2026-12-14T09:00:00Z", end="2026-12-14T11:00:00Z"
):
    user_id = make_user(name, "interviewer")
    sql(
        "INSERT INTO interviewer_qualifications (user_id, area_id, seniority_id) VALUES (?, ?, ?)",
        (user_id, area, level),
    )
    sql(
        "INSERT INTO availability_windows (user_id, start_utc, end_utc) VALUES (?, ?, ?)",
        (user_id, start, end),
    )
    return user_id


@pytest.fixture
def ann(sql, make_user, areas):
    return interviewer(sql, make_user, "Ann", areas["java"], SENIOR)


def candidate(client, area, level=SENIOR, name="Jan Kowalski", status="new"):
    con = sqlite3.connect(client.application.config["DATABASE"])
    try:
        (hr_id,) = con.execute("SELECT id FROM users WHERE role = 'hr' ORDER BY id").fetchone()
        cur = con.execute(
            "INSERT INTO interviews (candidate_name, area_id, seniority_id, status, created_by_id,"
            " created_at) VALUES (?, ?, ?, ?, ?, '2026-12-01T08:00:00Z')",
            (name, area, level, status, hr_id),
        )
        con.commit()
        return cur.lastrowid
    finally:
        con.close()


def arrange(client, candidate_id, **params):
    return client.get(f"/hr/candidates/{candidate_id}/arrange", query_string=params)


def slot_rows(response):
    html = response.get_data(as_text=True)
    if 'id="slot-results"' not in html:
        return []
    body = html.split('id="slot-results"')[1]
    found = re.findall(r"<tr>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*<td>(.*?)</td>", body, re.S)
    return [(day, time.replace("&ndash;", "–"), who) for day, time, who in found]


# --- the page -----------------------------------------------------------------------------------


def test_the_page_shows_the_candidate_and_the_default_duration(client, hr, areas, ann):
    client.set_cookie("lang", "en")
    body = arrange(client, candidate(client, areas["java"])).get_data(as_text=True)
    assert "<h1>Arrange interview</h1>" in body
    summary = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body.split("<dl")[1].split("</dl>")[0]))
    assert "Jan Kowalski" in summary and "Java development" in summary and "Senior" in summary
    assert '<option value="60" selected>1 hour</option>' in body
    assert re.findall(r'<option value="(\d+)"', body.split('id="duration"')[1]) == [
        "30",
        "60",
        "90",
        "120",
    ]
    assert 'class="back-link" href="/hr"' in body


def test_the_page_is_translated(client, hr, areas, ann):
    client.set_cookie("lang", "pl")
    body = arrange(client, candidate(client, areas["java"])).get_data(as_text=True)
    assert "<h1>Umów rozmowę</h1>" in body
    assert "Programowanie w Javie" in body and "Starszy" in body and "1 godzina" in body
    assert slot_rows(arrange(client, candidate(client, areas["java"]))) == [
        ("14.12.2026", "10:00 – 11:00", "Ann"),
        ("14.12.2026", "10:30 – 11:30", "Ann"),
        ("14.12.2026", "11:00 – 12:00", "Ann"),
    ]


def test_the_free_slots_come_from_the_candidates_area_and_level(
    client, hr, sql, make_user, areas, ann
):
    interviewer(sql, make_user, "Bea", areas["ba"], REGULAR)
    client.set_cookie("lang", "en")
    java_senior = candidate(client, areas["java"], SENIOR)
    ba_regular = candidate(client, areas["ba"], REGULAR)
    java_regular = candidate(client, areas["java"], REGULAR)
    assert {who for _d, _t, who in slot_rows(arrange(client, java_senior))} == {"Ann"}
    assert {who for _d, _t, who in slot_rows(arrange(client, ba_regular))} == {"Bea"}
    assert slot_rows(arrange(client, java_regular)) == []  # nobody holds Java / Regular


def test_the_chosen_duration_is_used_and_kept(client, hr, areas, ann):
    client.set_cookie("lang", "en")
    page = arrange(client, candidate(client, areas["java"]), duration=120)
    assert '<option value="120" selected>2 hours</option>' in page.get_data(as_text=True)
    assert slot_rows(page) == [("Dec 14, 2026", "10:00 AM – 12:00 PM", "Ann")]


def test_without_free_slots_a_message_is_shown(client, hr, areas):
    client.set_cookie("lang", "en")
    body = arrange(client, candidate(client, areas["java"])).get_data(as_text=True)
    assert "No free slots found for this area, seniority level and duration." in body
    assert 'id="slot-results"' in body and "<table" not in body


def test_the_candidate_name_is_escaped(client, hr, areas, ann):
    body = arrange(client, candidate(client, areas["java"], name="<b>Mallory</b>")).get_data(
        as_text=True
    )
    assert "&lt;b&gt;Mallory&lt;/b&gt;" in body and "<b>Mallory</b>" not in body


@pytest.mark.parametrize("bad", ["45", "150", "abc", "", "60.0", "-60"])
def test_an_invalid_duration_shows_an_inline_error_and_no_slots(client, hr, areas, ann, bad):
    client.set_cookie("lang", "en")
    response = arrange(client, candidate(client, areas["java"]), duration=bad)
    body = response.get_data(as_text=True)
    assert response.status_code == 400
    assert body.count("Select a duration.") == 1 and 'class="field-error"' in body
    assert 'id="slot-results"' not in body


def test_the_duration_error_is_translated(client, hr, areas):
    client.set_cookie("lang", "pl")
    body = arrange(client, candidate(client, areas["java"]), duration="45").get_data(as_text=True)
    assert "Wybierz czas trwania." in body


def test_an_unknown_candidate_gives_404(client, hr):
    assert arrange(client, 999).status_code == 404


@pytest.mark.parametrize("status", ["done", "cancelled"])
def test_a_candidate_who_is_not_new_is_sent_back_with_a_message(
    client, hr, sql, areas, ann, status
):
    client.set_cookie("lang", "en")
    record = candidate(client, areas["java"])
    if status == "done":  # a done record has a slot, so it is booked first
        client.post(
            f"/hr/candidates/{record}/book",
            data={"duration": 60, "interviewer": ann, "start": "2026-12-14T09:00:00Z"},
        )
    sql("UPDATE interviews SET status = ? WHERE id = ?", (status, record))
    response = arrange(client, record)
    assert response.status_code == 302 and response.headers["Location"] == "/hr"
    page = client.get("/hr").get_data(as_text=True)
    assert NOT_NEW in page and 'class="flash flash-error"' in page


def test_a_planned_candidate_cannot_be_arranged_again(client, hr, sql, areas, ann):
    booked = candidate(client, areas["java"])
    client.post(
        f"/hr/candidates/{booked}/book",
        data={"duration": 60, "interviewer": ann, "start": "2026-12-14T09:00:00Z"},
    )
    assert sql("SELECT status FROM interviews") == [("planned",)]
    assert arrange(client, booked).status_code == 302


# --- the whole flow -----------------------------------------------------------------------------


def test_add_arrange_book_and_see_it_everywhere(app, client, hr, sql, areas, ann):
    client.set_cookie("lang", "en")
    # 1. HR adds the candidate by hand and finds it on the New tab
    created = client.post(
        "/hr/candidates/new",
        data={"name": "Jan Kowalski", "area": areas["java"], "seniority": SENIOR},
    )
    assert created.headers["Location"] == "/hr?status=new"
    (record,) = sql("SELECT id FROM interviews")[0]
    new_tab = client.get("/hr?status=new").get_data(as_text=True)
    assert f'href="/hr/candidates/{record}/arrange"' in new_tab
    # 2. HR opens the arrange page, picks the second slot and books it
    page = arrange(client, record, duration=60)
    assert [t for _d, t, _w in slot_rows(page)][1] == "10:30 AM – 11:30 AM"
    booked = client.post(
        f"/hr/candidates/{record}/book",
        data={"duration": 60, "interviewer": ann, "start": "2026-12-14T09:30:00Z"},
        follow_redirects=True,
    )
    html = booked.get_data(as_text=True)
    assert (
        "Interview booked: Jan Kowalski with Ann on Dec 14, 2026, 10:30 AM – 11:30 AM (1 hour)."
        in html
    )
    # 3. the candidate is planned and no longer arrangeable
    assert sql("SELECT status, interviewer_id, start_utc, end_utc FROM interviews") == [
        ("planned", ann, "2026-12-14T09:30:00Z", "2026-12-14T10:30:00Z")
    ]
    planned_tab = client.get("/hr?status=planned").get_data(as_text=True)
    assert "Jan Kowalski" in planned_tab and f"/hr/candidates/{record}/arrange" not in planned_tab
    assert "No candidates" not in client.get("/hr?status=new").get_data(as_text=True)
    # 4. the interviewer sees the interview on the calendar, and the scheduled list has it
    interviewer_client = app.test_client()
    interviewer_client.post("/login", data={"user_id": ann})
    found = interviewer_client.get(
        "/interviewer/availability/interviews",
        query_string={"start": "2026-12-10T00:00:00", "end": "2026-12-25T00:00:00"},
    ).get_json()
    assert [(i["candidate"], i["start"]) for i in found] == [
        ("Jan Kowalski", "2026-12-14T10:30:00")
    ]
    assert "Jan Kowalski" in client.get("/interviews").get_data(as_text=True)
    # 5. the slot is taken for the next candidate
    other = candidate(client, areas["java"], name="Next")
    # Ann's 10:00-11:00 starts before the booked 10:30 and the 11:30 one would end after the window
    assert slot_rows(arrange(client, other)) == []
