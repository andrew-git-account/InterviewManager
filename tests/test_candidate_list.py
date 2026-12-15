"""SP-016: the HR candidate list (interview records) with status tabs.

Clock fixed at 2026-12-10 12:00 in Warsaw (11:00 UTC, winter time).
"""

import html as htmllib
import re
from datetime import UTC, datetime

import pytest

NOW = datetime(2026, 12, 10, 11, 0, tzinfo=UTC)
SENIOR, REGULAR = 1, 2
SLOT = ("2026-12-14T10:00:00Z", "2026-12-14T11:00:00Z")  # 11:00-12:00 Warsaw


@pytest.fixture(autouse=True)
def fixed_clock(app):
    app.config["NOW"] = lambda: NOW


@pytest.fixture
def people(make_user):
    return {"ann": make_user("Ann", "interviewer"), "hanna": make_user("Hanna", "hr")}


@pytest.fixture
def areas(sql):
    sql("INSERT INTO areas (name_en, name_pl) VALUES ('Java development', 'Programowanie w Javie')")
    sql("INSERT INTO areas (name_en, name_pl) VALUES ('Business Analyst', 'Analityk biznesowy')")
    return {"java": 1, "ba": 2}


@pytest.fixture
def add(sql, people, areas):
    def _add(status="new", name="Jan Kowalski", created="2026-12-01T08:00:00Z", slot=None, **kw):
        if status in ("planned", "done") and slot is None:
            slot = SLOT
        row = {
            "candidate_name": name,
            "area_id": areas[kw.get("area", "java")],
            "seniority_id": kw.get("level", SENIOR),
            "status": status,
            "created_by_id": people["hanna"],
            "created_at": created,
            "interviewer_id": people["ann"] if slot else None,
            "booked_by_id": people["hanna"] if slot else None,
            "start_utc": slot[0] if slot else None,
            "end_utc": slot[1] if slot else None,
        }
        sql(
            f"INSERT INTO interviews ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
            tuple(row.values()),
        )

    return _add


@pytest.fixture
def hr(sign_in):
    return sign_in("hr")


def page(client, **params):
    return client.get("/hr", query_string=params)


def card(response):
    """The HTML of the candidates card only."""
    body = response.get_data(as_text=True)
    return body.split('id="candidates"')[1].split("</section>")[0]


def rows(response):
    out = []
    for row in re.findall(r"<tr>(.*?)</tr>", card(response).split("<tbody>")[-1], re.S):
        out.append(
            [
                htmllib.unescape(re.sub(r"<[^>]+>", "", cell)).strip()
                for cell in re.findall(r"<td(?![^>]*actions)[^>]*>(.*?)</td>", row, re.S)
            ]
        )
    return out


def names(response):
    return [cells[0] for cells in rows(response)]


def tabs(response):
    """(label, count, current) for each tab."""
    found = re.findall(r"<li><a href=\"[^\"]*\"([^>]*)>(.*?)</a></li>", card(response), re.S)
    out = []
    for attrs, inner in found:
        label, count = re.sub(r"<[^>]+>", "|", inner).split("|")[:2]
        out.append((label.strip(), int(count), "aria-current" in attrs))
    return out


# --- the rows -----------------------------------------------------------------------------------


def test_a_new_candidate_has_no_interview_columns(client, hr, add):
    client.set_cookie("lang", "en")
    add("new")
    assert rows(page(client)) == [["Jan Kowalski", "Java development", "Senior", "New", "", "", ""]]


def test_a_planned_candidate_shows_interviewer_date_and_time(client, hr, add):
    client.set_cookie("lang", "en")
    add("planned")
    assert rows(page(client)) == [
        [
            "Jan Kowalski",
            "Java development",
            "Senior",
            "Planned",
            "Ann",
            "Dec 14, 2026",
            "11:00 AM – 12:00 PM",
        ]
    ]


def test_the_rows_are_formatted_and_translated_in_polish(client, hr, add):
    client.set_cookie("lang", "pl")
    add("planned")
    assert rows(page(client)) == [
        [
            "Jan Kowalski",
            "Programowanie w Javie",
            "Starszy",
            "Zaplanowany",
            "Ann",
            "14.12.2026",
            "11:00 – 12:00",
        ]
    ]


@pytest.mark.parametrize(
    ("status", "english", "polish"),
    [
        ("new", "New", "Nowy"),
        ("planned", "Planned", "Zaplanowany"),
        ("done", "Done", "Odbyty"),
        ("cancelled", "Cancelled", "Anulowany"),
    ],
)
def test_status_labels_follow_the_language(client, hr, add, status, english, polish):
    add(status, slot=SLOT if status == "cancelled" else None)
    for lang, label in (("en", english), ("pl", polish)):
        client.set_cookie("lang", lang)
        assert rows(page(client))[0][3] == label
        assert f'class="badge badge-status-{status}"' in card(page(client))


def test_names_are_escaped(client, hr, add):
    add("new", name="<b>Mallory</b>")
    assert "&lt;b&gt;Mallory&lt;/b&gt;" in card(page(client))
    assert "<b>Mallory</b>" not in card(page(client))


def test_newest_added_comes_first_then_highest_id(client, hr, add):
    add("new", name="old", created="2026-12-01T08:00:00Z")
    add("new", name="same-time-first", created="2026-12-05T08:00:00Z")
    add("new", name="same-time-second", created="2026-12-05T08:00:00Z")
    add("planned", name="newest", created="2026-12-09T08:00:00Z")
    assert names(page(client)) == ["newest", "same-time-second", "same-time-first", "old"]


# --- the tabs -----------------------------------------------------------------------------------


@pytest.fixture
def one_of_each(add):
    add("new", name="N1", created="2026-12-01T08:00:00Z")
    add("new", name="N2", created="2026-12-02T08:00:00Z")
    add("planned", name="P1", created="2026-12-03T08:00:00Z")
    add("done", name="D1", created="2026-12-04T08:00:00Z")
    add("cancelled", name="C1", created="2026-12-05T08:00:00Z", slot=SLOT)
    add("cancelled", name="C2", created="2026-12-06T08:00:00Z")


def test_tabs_show_counts_and_mark_the_current_one(client, hr, one_of_each):
    client.set_cookie("lang", "en")
    assert tabs(page(client)) == [
        ("All", 6, True),
        ("New", 2, False),
        ("Planned", 1, False),
        ("Done", 1, False),
        ("Cancelled", 2, False),
    ]
    assert tabs(page(client, status="planned")) == [
        ("All", 6, False),
        ("New", 2, False),
        ("Planned", 1, True),
        ("Done", 1, False),
        ("Cancelled", 2, False),
    ]


def test_tabs_link_to_their_status(client, hr, one_of_each):
    body = card(page(client))
    for status in ("new", "planned", "done", "cancelled"):
        assert f'href="/hr?status={status}"' in body
    assert re.search(r'<a href="/hr" aria-current="page">', body)


def test_tab_labels_are_translated(client, hr, one_of_each):
    client.set_cookie("lang", "pl")
    assert [label for label, _n, _c in tabs(page(client))] == [
        "Wszystkie",
        "Nowy",
        "Zaplanowany",
        "Odbyty",
        "Anulowany",
    ]


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("new", ["N2", "N1"]),
        ("planned", ["P1"]),
        ("done", ["D1"]),
        ("cancelled", ["C2", "C1"]),
    ],
)
def test_each_tab_lists_only_its_status(client, hr, one_of_each, status, expected):
    assert names(page(client, status=status)) == expected


def test_all_lists_every_record(client, hr, one_of_each):
    assert names(page(client)) == ["C2", "C1", "D1", "P1", "N2", "N1"]
    assert names(page(client, status="")) == names(page(client))  # an empty value means all


@pytest.mark.parametrize("bad", ["NEW", "waiting", "new ", "1", "new,planned"])
def test_an_unknown_status_is_refused_without_a_list(client, hr, one_of_each, bad):
    client.set_cookie("lang", "en")
    response = page(client, status=bad)
    assert response.status_code == 400
    assert "Unknown status." in card(response)
    assert "<table" not in card(response) and "There are no candidates" not in card(response)


def test_the_unknown_status_message_is_translated(client, hr):
    client.set_cookie("lang", "pl")
    assert "Nieznany status." in card(page(client, status="x"))


def test_empty_states_differ(client, hr, add):
    client.set_cookie("lang", "en")
    assert "There are no candidates yet." in card(page(client))
    assert "<table" not in card(page(client))
    add("new")
    empty_tab = card(page(client, status="done"))
    assert "There are no candidates with this status." in empty_tab
    assert "There are no candidates yet." not in empty_tab
    client.set_cookie("lang", "pl")
    assert "Nie ma kandydatów z tym statusem." in card(page(client, status="done"))


def test_the_empty_message_in_polish(client, hr):
    client.set_cookie("lang", "pl")
    assert "Nie ma jeszcze żadnych kandydatów." in card(page(client))


# --- the page around the list -------------------------------------------------------------------


def test_only_new_candidates_have_an_arrange_action(client, hr, add, sql):
    client.set_cookie("lang", "en")
    add("new", name="N1")
    add("planned", name="P1")
    add("done", name="D1")
    add("cancelled", name="C1")
    body = card(page(client))
    table = body.split("<tbody>")[1]
    (new_id,) = sql("SELECT id FROM interviews WHERE candidate_name = 'N1'")[0]
    links = re.findall(r'<a class="btn btn-sm" href="([^"]*)">([^<]*)</a>', table)
    assert links == [(f"/hr/candidates/{new_id}/arrange", "Arrange interview")]
    assert "<form" not in table and "<button" not in table  # no other actions on the rows


def test_the_action_header_and_label_are_translated(client, hr, add):
    client.set_cookie("lang", "pl")
    add("new")
    body = card(page(client))
    assert "Umów rozmowę" in body and "Działania" in body


def test_the_old_search_card_is_gone(client, hr, areas):
    body = page(client).get_data(as_text=True)
    assert 'id="slot-search"' not in body and 'id="slot-results"' not in body
    assert 'name="seniority"' not in body
    # a leftover search query does nothing
    response = page(client, name="X", area=1, seniority=SENIOR, duration=60)
    assert response.status_code == 200
    assert 'id="slot-results"' not in response.get_data(as_text=True)


def test_a_booking_made_for_a_candidate_appears_as_planned(client, hr, sql, people, areas, add):
    sql(
        "INSERT INTO interviewer_qualifications (user_id, area_id, seniority_id) VALUES (?, 1, 1)",
        (people["ann"],),
    )
    sql(
        "INSERT INTO availability_windows (user_id, start_utc, end_utc) VALUES (?, ?, ?)",
        (people["ann"], "2026-12-14T09:00:00Z", "2026-12-14T11:00:00Z"),
    )
    add("new", name="Booked Now")
    (candidate,) = sql("SELECT id FROM interviews")[0]
    client.set_cookie("lang", "en")
    response = client.post(
        f"/hr/candidates/{candidate}/book",
        data={"duration": 60, "interviewer": people["ann"], "start": "2026-12-14T09:00:00Z"},
    )
    assert response.status_code == 302
    listing = page(client, status="planned")
    assert rows(listing) == [
        [
            "Booked Now",
            "Java development",
            "Senior",
            "Planned",
            "Ann",
            "Dec 14, 2026",
            "10:00 AM – 11:00 AM",
        ]
    ]


# --- access -------------------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["admin", "interviewer"])
def test_other_roles_get_403(client, sign_in, role):
    sign_in(role)
    assert page(client).status_code == 403
    assert page(client, status="new").status_code == 403


def test_signed_out_visitors_are_sent_to_login(client):
    response = page(client)
    assert response.status_code == 302 and response.headers["Location"] == "/login"
