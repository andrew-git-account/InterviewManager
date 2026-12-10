"""Admin screens for users and interviewer qualifications (SP-003)."""

import re
import sqlite3

import pytest

SENIOR, REGULAR, JUNIOR = 1, 2, 3  # seeded seniority levels, in this order


@pytest.fixture
def admin(sign_in):
    return sign_in("admin")  # the seeded Admin, id 1


def add_user(client, name, role):
    return client.post("/admin/users", data={"name": name, "role": role})


def user_id(sql, name):
    return sql("SELECT id FROM users WHERE name = ?", (name,))[0][0]


def make_area(sql, name_en="Java development", name_pl="Programowanie w Javie"):
    sql("INSERT INTO areas (name_en, name_pl) VALUES (?, ?)", (name_en, name_pl))
    return sql("SELECT id FROM areas WHERE name_en = ?", (name_en,))[0][0]


def give(sql, uid, area_id, level_id):
    sql(
        "INSERT INTO interviewer_qualifications (user_id, area_id, seniority_id) VALUES (?, ?, ?)",
        (uid, area_id, level_id),
    )


def text(client, path, lang="pl"):
    client.set_cookie("lang", lang)
    return client.get(path).get_data(as_text=True)


@pytest.fixture
def interviewer(client, admin, sql):
    add_user(client, "Ewa", "interviewer")
    return user_id(sql, "Ewa")


def simulate_windows_table(sql, uid, table="availability", column="interviewer_id"):
    """Stand-in for a later table (windows, interviews) with a foreign key to users."""
    sql(f"CREATE TABLE {table} ({column} INTEGER NOT NULL REFERENCES users(id))")
    sql(f"INSERT INTO {table} ({column}) VALUES (?)", (uid,))


# --- access -------------------------------------------------------------------------------

PROTECTED = [
    ("get", "/admin/users"),
    ("post", "/admin/users"),
    ("get", "/admin/users/1/edit"),
    ("post", "/admin/users/1/edit"),
    ("post", "/admin/users/1/delete"),
    ("post", "/admin/users/1/qualifications"),
    ("post", "/admin/users/1/qualifications/1/delete"),
]


@pytest.mark.parametrize(("method", "path"), PROTECTED)
@pytest.mark.parametrize("role", ["hr", "interviewer"])
def test_other_roles_get_403(client, sign_in, sql, method, path, role):
    sign_in(role)
    data = {"name": "Intruder", "role": "admin"} if method == "post" else None
    assert getattr(client, method)(path, data=data).status_code == 403
    assert sql("SELECT name, role FROM users WHERE id = 1") == [("Admin", "admin")]
    assert sql("SELECT COUNT(*) FROM users WHERE name = 'Intruder'") == [(0,)]


@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_signed_out_visitor_is_redirected_to_login(client, method, path):
    response = getattr(client, method)(path)
    assert response.status_code == 302
    assert response.headers["Location"] == "/login"


def test_admin_home_has_users_tile(client, admin):
    assert 'href="/admin/users"' in text(client, "/admin")


# --- list ---------------------------------------------------------------------------------


def test_list_shows_users_sorted_by_name_with_role_labels(client, admin):
    add_user(client, "zofia", "hr")
    add_user(client, "Ewa", "interviewer")
    pl = text(client, "/admin/users", "pl")
    assert pl.index(">Admin<") < pl.index(">Ewa<") < pl.index(">zofia<")
    for label in ("Administrator", "Prowadzący rozmowę", "Przedstawiciel HR"):
        assert f'">{label}</span>' in pl
    en = text(client, "/admin/users", "en")
    for label in ("Admin", "Interviewer", "HR representative"):
        assert f'">{label}</span>' in en


def test_list_shows_qualifications_grouped_by_area_in_active_language(
    client, admin, sql, interviewer
):
    java = make_area(sql)
    analyst = make_area(sql, "Business Analyst", "Analityk biznesowy")
    give(sql, interviewer, java, JUNIOR)
    give(sql, interviewer, java, SENIOR)
    give(sql, interviewer, analyst, REGULAR)
    en = text(client, "/admin/users", "en")
    assert en.index("Business Analyst (Regular)") < en.index("Java development (Senior, Junior)")
    assert en.count('class="chip"') == 2  # one entry per area, not per pair
    pl = text(client, "/admin/users", "pl")
    assert "Programowanie w Javie (Starszy, Młodszy)" in pl
    assert "Analityk biznesowy (Średni)" in pl
    assert "Java development" not in pl


def test_interviewer_without_qualifications_shows_empty_state(client, admin, interviewer):
    assert "Brak kwalifikacji." in text(client, "/admin/users", "pl")
    assert "No qualifications yet." in text(client, "/admin/users", "en")


def test_non_interviewers_show_no_qualification_text(client, admin):
    add_user(client, "Jan", "hr")
    assert "No qualifications yet." not in text(client, "/admin/users", "en")


def test_own_row_has_no_delete_button(client, admin, sql):
    add_user(client, "Jan", "hr")
    html = text(client, "/admin/users")
    assert 'action="/admin/users/1/delete"' not in html
    assert f'action="/admin/users/{user_id(sql, "Jan")}/delete"' in html


# --- create -------------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["admin", "interviewer", "hr"])
def test_create_user_appears_on_login_page(client, admin, sql, role):
    response = add_user(client, "Nowy Użytkownik", role)
    assert response.status_code == 302
    assert response.headers["Location"] == "/admin/users"
    assert sql("SELECT name, role FROM users WHERE name = 'Nowy Użytkownik'") == [
        ("Nowy Użytkownik", role)
    ]
    client.post("/logout")
    assert "Nowy Użytkownik" in text(client, "/login")


def test_success_message_is_translated(client, admin):
    client.set_cookie("lang", "pl")
    add_user(client, "Jan", "hr")
    assert "Dodano użytkownika." in client.get("/admin/users").get_data(as_text=True)
    client.set_cookie("lang", "en")
    add_user(client, "Anna", "hr")
    assert "User added." in client.get("/admin/users").get_data(as_text=True)


def test_name_is_trimmed(client, admin, sql):
    add_user(client, "  Padded  ", "hr")
    assert sql("SELECT COUNT(*) FROM users WHERE name = 'Padded'") == [(1,)]


@pytest.mark.parametrize("name", ["", "   "])
def test_name_is_required(client, admin, sql, name):
    client.set_cookie("lang", "en")
    response = add_user(client, name, "hr")
    assert response.status_code == 400
    assert "Name is required." in response.get_data(as_text=True)
    assert sql("SELECT COUNT(*) FROM users") == [(1,)]


def test_name_length_is_limited(client, admin, sql):
    client.set_cookie("lang", "en")
    response = add_user(client, "x" * 101, "hr")
    assert response.status_code == 400
    assert "Name must be at most 100 characters." in response.get_data(as_text=True)
    assert add_user(client, "x" * 100, "hr").status_code == 302


@pytest.mark.parametrize("role", ["", "root", "ADMIN"])
def test_role_must_be_valid(client, admin, sql, role):
    client.set_cookie("lang", "en")
    response = add_user(client, "Someone", role)
    assert response.status_code == 400
    assert "Select a valid role." in response.get_data(as_text=True)
    assert sql("SELECT COUNT(*) FROM users WHERE name = 'Someone'") == [(0,)]


@pytest.mark.parametrize("duplicate", ["Admin", "ADMIN", "admin"])
def test_duplicate_name_is_rejected_ignoring_case(client, admin, sql, duplicate):
    client.set_cookie("lang", "en")
    response = add_user(client, duplicate, "hr")
    assert response.status_code == 400
    assert "A user with this name already exists." in response.get_data(as_text=True)
    assert sql("SELECT COUNT(*) FROM users") == [(1,)]


def test_duplicate_check_handles_polish_letters(client, admin):
    add_user(client, "Żaneta", "hr")
    assert add_user(client, "żANETA", "hr").status_code == 400


def test_database_backstops_case_insensitive_names(sql):
    with pytest.raises(sqlite3.IntegrityError):
        sql("INSERT INTO users (name, role) VALUES ('ADMIN', 'hr')")


def test_form_keeps_entered_values_after_an_error(client, admin):
    html = add_user(client, "Typed", "root").get_data(as_text=True)
    assert 'value="Typed"' in html


def test_html_in_names_is_escaped(client, admin):
    add_user(client, "<script>alert(1)</script>", "hr")
    html = text(client, "/admin/users")
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


# --- edit ---------------------------------------------------------------------------------


def test_edit_form_is_prefilled(client, admin, sql):
    add_user(client, "Jan", "hr")
    html = text(client, f"/admin/users/{user_id(sql, 'Jan')}/edit")
    assert 'value="Jan"' in html
    assert '<option value="hr" selected>' in html


def test_rename_shows_new_name_on_login_page(client, admin, sql):
    add_user(client, "Jan", "hr")
    uid = user_id(sql, "Jan")
    response = client.post(f"/admin/users/{uid}/edit", data={"name": "Janusz", "role": "hr"})
    assert response.status_code == 302
    client.post("/logout")
    login = text(client, "/login")
    assert "Janusz" in login and ">Jan<" not in login


def test_saving_unchanged_or_case_changed_own_name_is_allowed(client, admin, sql):
    add_user(client, "Jan", "hr")
    uid = user_id(sql, "Jan")
    for name in ("Jan", "JAN"):
        response = client.post(f"/admin/users/{uid}/edit", data={"name": name, "role": "hr"})
        assert response.status_code == 302


def test_rename_to_another_users_name_is_rejected(client, admin, sql):
    add_user(client, "Jan", "hr")
    client.set_cookie("lang", "en")
    uid = user_id(sql, "Jan")
    response = client.post(f"/admin/users/{uid}/edit", data={"name": "admin", "role": "hr"})
    assert response.status_code == 400
    assert "A user with this name already exists." in response.get_data(as_text=True)
    assert sql("SELECT name FROM users WHERE id = ?", (uid,)) == [("Jan",)]


@pytest.mark.parametrize("method", ["get", "post"])
@pytest.mark.parametrize("uid", ["999", "abc"])
def test_edit_of_unknown_user_is_404(client, admin, method, uid):
    data = {"name": "A", "role": "hr"} if method == "post" else None
    assert getattr(client, method)(f"/admin/users/{uid}/edit", data=data).status_code == 404


# --- role changes -------------------------------------------------------------------------


def change_role(client, uid, name, role):
    return client.post(f"/admin/users/{uid}/edit", data={"name": name, "role": role})


@pytest.mark.parametrize(
    ("start", "end"),
    [("hr", "interviewer"), ("hr", "admin"), ("admin", "hr"), ("interviewer", "hr")],
)
def test_role_can_be_changed(client, admin, sql, start, end):
    add_user(client, "Jan", start)
    uid = user_id(sql, "Jan")
    assert change_role(client, uid, "Jan", end).status_code == 302
    assert sql("SELECT role FROM users WHERE id = ?", (uid,)) == [(end,)]


def test_sole_admin_cannot_be_given_another_role(client, admin, sql):
    client.set_cookie("lang", "en")
    response = change_role(client, 1, "Admin", "hr")
    assert response.status_code == 400
    assert "The last administrator cannot be given another role." in response.get_data(as_text=True)
    assert sql("SELECT role FROM users WHERE id = 1") == [("admin",)]


def test_admin_role_can_change_once_another_admin_exists(client, admin, sql):
    add_user(client, "Second", "admin")
    assert change_role(client, user_id(sql, "Second"), "Second", "hr").status_code == 302


@pytest.mark.parametrize(
    ("lang", "message"),
    [
        (
            "en",
            "This user has qualifications, availability windows or interviews, "
            "so the role cannot be changed from interviewer.",
        ),
        ("pl", "Ten użytkownik ma kwalifikacje, terminy dostępności lub rozmowy"),
    ],
)
def test_interviewer_with_qualifications_keeps_role(client, admin, sql, interviewer, lang, message):
    give(sql, interviewer, make_area(sql), SENIOR)
    client.set_cookie("lang", lang)
    response = change_role(client, interviewer, "Ewa", "hr")
    assert response.status_code == 400
    assert message in response.get_data(as_text=True)
    assert sql("SELECT role FROM users WHERE id = ?", (interviewer,)) == [("interviewer",)]


def test_interviewer_with_windows_or_interviews_keeps_role(client, admin, sql, interviewer):
    simulate_windows_table(sql, interviewer)
    assert change_role(client, interviewer, "Ewa", "hr").status_code == 400
    sql("DELETE FROM availability")
    assert change_role(client, interviewer, "Ewa", "hr").status_code == 302


def test_any_foreign_key_to_users_counts_even_with_other_names(client, admin, sql, interviewer):
    simulate_windows_table(sql, interviewer, table="later_interviews", column="booked_for")
    assert change_role(client, interviewer, "Ewa", "hr").status_code == 400


def test_role_change_is_not_blocked_for_non_interviewers_with_references(client, admin, sql):
    add_user(client, "Jan", "hr")
    uid = user_id(sql, "Jan")
    simulate_windows_table(sql, uid, table="later_interviews", column="booked_by")
    assert change_role(client, uid, "Jan", "admin").status_code == 302


def test_role_can_change_after_qualifications_are_removed(client, admin, sql, interviewer):
    java = make_area(sql)
    give(sql, interviewer, java, SENIOR)
    assert change_role(client, interviewer, "Ewa", "hr").status_code == 400
    client.post(f"/admin/users/{interviewer}/qualifications/{java}/delete")
    assert change_role(client, interviewer, "Ewa", "hr").status_code == 302


# --- delete -------------------------------------------------------------------------------


def test_delete_unused_user(client, admin, sql):
    add_user(client, "Jan", "hr")
    uid = user_id(sql, "Jan")
    response = client.post(f"/admin/users/{uid}/delete")
    assert response.status_code == 302
    assert sql("SELECT COUNT(*) FROM users WHERE id = ?", (uid,)) == [(0,)]


@pytest.mark.parametrize(
    ("lang", "message"),
    [("en", "You cannot delete your own account."), ("pl", "Nie możesz usunąć własnego konta.")],
)
def test_admin_cannot_delete_own_account(client, admin, sql, lang, message):
    add_user(client, "Second", "admin")  # even with another admin around
    client.set_cookie("lang", lang)
    html = client.post("/admin/users/1/delete", follow_redirects=True).get_data(as_text=True)
    assert message in html
    assert 'role="alert"' in html
    assert sql("SELECT COUNT(*) FROM users WHERE id = 1") == [(1,)]


def test_one_admin_always_remains(client, admin, sql):
    add_user(client, "Second", "admin")
    client.post(f"/admin/users/{user_id(sql, 'Second')}/delete")
    client.post("/admin/users/1/delete")
    assert sql("SELECT COUNT(*) FROM users WHERE role = 'admin'") == [(1,)]


def test_deleting_an_interviewer_deletes_their_qualifications(client, admin, sql, interviewer):
    java = make_area(sql)
    give(sql, interviewer, java, SENIOR)
    give(sql, interviewer, java, JUNIOR)
    client.post(f"/admin/users/{interviewer}/delete")
    assert sql("SELECT COUNT(*) FROM users WHERE id = ?", (interviewer,)) == [(0,)]
    assert sql("SELECT COUNT(*) FROM interviewer_qualifications") == [(0,)]
    assert sql("SELECT COUNT(*) FROM areas") == [(1,)]  # areas are untouched


@pytest.mark.parametrize(
    ("lang", "message"),
    [
        ("en", "This user has availability windows or interviews and cannot be deleted."),
        ("pl", "Ten użytkownik ma terminy dostępności lub rozmowy i nie można go usunąć."),
    ],
)
def test_user_with_windows_or_interviews_cannot_be_deleted(
    client, admin, sql, interviewer, lang, message
):
    give(sql, interviewer, make_area(sql), SENIOR)
    simulate_windows_table(sql, interviewer)
    client.set_cookie("lang", lang)
    html = client.post(f"/admin/users/{interviewer}/delete", follow_redirects=True).get_data(
        as_text=True
    )
    assert message in html
    assert 'role="alert"' in html
    # Nothing was deleted, not even the qualifications.
    assert sql("SELECT COUNT(*) FROM users WHERE id = ?", (interviewer,)) == [(1,)]
    assert sql("SELECT COUNT(*) FROM interviewer_qualifications") == [(1,)]
    # Once nothing refers to the user any more, they can be deleted.
    sql("DELETE FROM availability")
    client.post(f"/admin/users/{interviewer}/delete")
    assert sql("SELECT COUNT(*) FROM users WHERE id = ?", (interviewer,)) == [(0,)]


def test_hr_user_referenced_by_a_later_table_cannot_be_deleted(client, admin, sql):
    add_user(client, "Jan", "hr")
    uid = user_id(sql, "Jan")
    simulate_windows_table(sql, uid, table="later_interviews", column="booked_by")
    client.post(f"/admin/users/{uid}/delete")
    assert sql("SELECT COUNT(*) FROM users WHERE id = ?", (uid,)) == [(1,)]


def test_delete_requires_post(client, admin, sql):
    add_user(client, "Jan", "hr")
    uid = user_id(sql, "Jan")
    assert client.get(f"/admin/users/{uid}/delete").status_code == 405
    assert sql("SELECT COUNT(*) FROM users WHERE id = ?", (uid,)) == [(1,)]


def test_delete_unknown_user_is_404(client, admin):
    assert client.post("/admin/users/999/delete").status_code == 404


# --- qualifications: save ----------------------------------------------------------------


def save(client, uid, area_id, level_ids):
    return client.post(
        f"/admin/users/{uid}/qualifications",
        data={"area_id": area_id, "seniority_id": [str(i) for i in level_ids]},
    )


def levels_of(sql, uid, area_id):
    rows = sql(
        "SELECT seniority_id FROM interviewer_qualifications WHERE user_id = ? AND area_id = ?",
        (uid, area_id),
    )
    return sorted(row[0] for row in rows)


def test_save_adds_several_levels_at_once_as_one_row_per_pair(client, admin, sql, interviewer):
    java = make_area(sql)
    response = save(client, interviewer, java, [SENIOR, JUNIOR])
    assert response.status_code == 302
    assert response.headers["Location"] == (
        f"/admin/users/{interviewer}/edit?area={java}#qualification-form"
    )
    assert sql(
        "SELECT user_id, area_id, seniority_id FROM interviewer_qualifications ORDER BY 3"
    ) == [(interviewer, java, SENIOR), (interviewer, java, JUNIOR)]


def test_save_sets_levels_for_the_area_only(client, admin, sql, interviewer):
    java, analyst = make_area(sql), make_area(sql, "Business Analyst", "Analityk biznesowy")
    give(sql, interviewer, java, SENIOR)
    give(sql, interviewer, java, JUNIOR)
    give(sql, interviewer, analyst, SENIOR)
    save(client, interviewer, java, [REGULAR, JUNIOR])  # adds Regular, drops Senior, keeps Junior
    assert levels_of(sql, interviewer, java) == [REGULAR, JUNIOR]
    assert levels_of(sql, interviewer, analyst) == [SENIOR]


def test_save_without_changes_succeeds(client, admin, sql, interviewer):
    java = make_area(sql)
    give(sql, interviewer, java, SENIOR)
    assert save(client, interviewer, java, [SENIOR]).status_code == 302
    assert levels_of(sql, interviewer, java) == [SENIOR]


def test_same_levels_may_belong_to_different_interviewers(client, admin, sql, interviewer):
    add_user(client, "Adam", "interviewer")
    java = make_area(sql)
    save(client, interviewer, java, [SENIOR])
    save(client, user_id(sql, "Adam"), java, [SENIOR])
    assert sql("SELECT COUNT(*) FROM interviewer_qualifications") == [(2,)]


@pytest.mark.parametrize(
    ("lang", "message"),
    [("en", "Qualifications saved."), ("pl", "Zapisano kwalifikacje.")],
)
def test_save_message_is_translated(client, admin, sql, interviewer, lang, message):
    client.set_cookie("lang", lang)
    response = client.post(
        f"/admin/users/{interviewer}/qualifications",
        data={"area_id": make_area(sql), "seniority_id": [str(SENIOR)]},
        follow_redirects=True,
    )
    assert message in response.get_data(as_text=True)


@pytest.mark.parametrize(
    ("lang", "message"),
    [
        ("en", "Select an area and at least one seniority level."),
        ("pl", "Wybierz obszar i co najmniej jeden poziom doświadczenia."),
    ],
)
def test_at_least_one_level_is_required_and_nothing_changes(
    client, admin, sql, interviewer, lang, message
):
    java = make_area(sql)
    give(sql, interviewer, java, SENIOR)
    client.set_cookie("lang", lang)
    response = client.post(
        f"/admin/users/{interviewer}/qualifications", data={"area_id": java}, follow_redirects=True
    )
    html = response.get_data(as_text=True)
    assert message in html
    assert 'role="alert"' in html
    assert levels_of(sql, interviewer, java) == [SENIOR]  # use Remove to delete an area
    # the form keeps the area that was being edited, with its stored levels ticked
    assert f'<option value="{java}" selected>' in html
    assert f'name="seniority_id" value="{SENIOR}" checked' in html


@pytest.mark.parametrize(
    ("area", "levels"),
    [
        (None, [SENIOR]),
        ("999", [SENIOR]),
        ("abc", [SENIOR]),
        ("AREA", ["999"]),
        ("AREA", ["abc"]),
        ("AREA", [SENIOR, "999"]),  # one bad level refuses the whole request
        ("AREA", [SENIOR, "abc"]),
    ],
)
def test_invalid_area_or_level_is_refused_and_nothing_changes(
    client, admin, sql, interviewer, area, levels
):
    java = make_area(sql)
    area_id = java if area == "AREA" else area
    data = {"seniority_id": [str(level) for level in levels]}
    if area_id is not None:
        data["area_id"] = area_id
    client.set_cookie("lang", "en")
    response = client.post(
        f"/admin/users/{interviewer}/qualifications", data=data, follow_redirects=True
    )
    assert "Select an area and at least one seniority level." in response.get_data(as_text=True)
    assert sql("SELECT COUNT(*) FROM interviewer_qualifications") == [(0,)]


@pytest.mark.parametrize("role", ["hr", "admin"])
def test_only_interviewers_have_qualifications(client, admin, sql, role):
    add_user(client, "Other", role)
    uid = user_id(sql, "Other")
    java = make_area(sql)
    assert save(client, uid, java, [SENIOR]).status_code == 404
    assert client.post(f"/admin/users/{uid}/qualifications/{java}/delete").status_code == 404
    assert 'id="qualifications"' not in text(client, f"/admin/users/{uid}/edit")


def test_qualifications_for_unknown_user_are_404(client, admin, sql):
    java = make_area(sql)
    assert save(client, 999, java, [SENIOR]).status_code == 404
    assert client.post(f"/admin/users/999/qualifications/{java}/delete").status_code == 404


# --- qualifications: remove ---------------------------------------------------------------


def test_remove_deletes_all_levels_of_that_area_only(client, admin, sql, interviewer):
    java, analyst = make_area(sql), make_area(sql, "Business Analyst", "Analityk biznesowy")
    give(sql, interviewer, java, SENIOR)
    give(sql, interviewer, java, JUNIOR)
    give(sql, interviewer, analyst, SENIOR)
    response = client.post(f"/admin/users/{interviewer}/qualifications/{java}/delete")
    assert response.status_code == 302
    assert levels_of(sql, interviewer, java) == []
    assert levels_of(sql, interviewer, analyst) == [SENIOR]


def test_remove_does_not_touch_other_interviewers(client, admin, sql, interviewer):
    add_user(client, "Adam", "interviewer")
    adam = user_id(sql, "Adam")
    java = make_area(sql)
    give(sql, interviewer, java, SENIOR)
    give(sql, adam, java, SENIOR)
    client.post(f"/admin/users/{interviewer}/qualifications/{java}/delete")
    assert levels_of(sql, adam, java) == [SENIOR]


def test_remove_of_an_area_the_user_does_not_have_is_404(client, admin, sql, interviewer):
    java = make_area(sql)
    other = make_area(sql, "Business Analyst", "Analityk biznesowy")
    give(sql, interviewer, java, SENIOR)
    assert (
        client.post(f"/admin/users/{interviewer}/qualifications/{other}/delete").status_code == 404
    )
    assert client.post(f"/admin/users/{interviewer}/qualifications/999/delete").status_code == 404
    assert levels_of(sql, interviewer, java) == [SENIOR]


@pytest.mark.parametrize(
    ("lang", "message"),
    [("en", "Qualifications removed."), ("pl", "Usunięto kwalifikacje.")],
)
def test_remove_message_is_translated(client, admin, sql, interviewer, lang, message):
    java = make_area(sql)
    give(sql, interviewer, java, SENIOR)
    client.set_cookie("lang", lang)
    response = client.post(
        f"/admin/users/{interviewer}/qualifications/{java}/delete", follow_redirects=True
    )
    assert message in response.get_data(as_text=True)


# --- qualifications: display and form -----------------------------------------------------


def checked_levels(html):
    return sorted(int(v) for v in re.findall(r'name="seniority_id" value="(\d+)" checked', html))


def selected_area(html):
    match = re.search(r'<option value="(\d+)" selected>', html)
    return int(match.group(1)) if match else None


def test_edit_page_shows_one_grouped_entry_per_area_in_active_language(
    client, admin, sql, interviewer
):
    java = make_area(sql)
    analyst = make_area(sql, "Business Analyst", "Analityk biznesowy")
    give(sql, interviewer, java, JUNIOR)
    give(sql, interviewer, java, SENIOR)
    give(sql, interviewer, analyst, REGULAR)
    pl = text(client, f"/admin/users/{interviewer}/edit", "pl")
    assert '<span class="chip">Programowanie w Javie (Starszy, Młodszy)</span>' in pl
    assert '<span class="chip">Analityk biznesowy (Średni)</span>' in pl
    assert "Business Analyst" not in pl
    en = text(client, f"/admin/users/{interviewer}/edit", "en")
    assert '<span class="chip">Java development (Senior, Junior)</span>' in en
    assert en.count('class="chip"') == 2


def test_levels_in_brackets_follow_the_seniority_list_order(client, admin, sql, interviewer):
    java = make_area(sql)
    give(sql, interviewer, java, SENIOR)
    give(sql, interviewer, java, JUNIOR)
    assert "Java development (Senior, Junior)" in text(client, "/admin/users", "en")
    sql("UPDATE seniority_levels SET sort_order = 0 WHERE id = ?", (JUNIOR,))
    assert "Java development (Junior, Senior)" in text(client, "/admin/users", "en")


def test_each_assigned_area_has_edit_and_remove_buttons(client, admin, sql, interviewer):
    java = make_area(sql)
    give(sql, interviewer, java, SENIOR)
    html = text(client, f"/admin/users/{interviewer}/edit", "en")
    assert f'href="/admin/users/{interviewer}/edit?area={java}#qualification-form"' in html
    assert f'action="/admin/users/{interviewer}/qualifications/{java}/delete"' in html


def test_form_shows_all_areas_and_all_levels(client, admin, sql, interviewer):
    make_area(sql, "Zeta", "Zeta PL")
    make_area(sql, "Alpha", "Alfa PL")
    html = text(client, f"/admin/users/{interviewer}/edit", "en")
    assert html.index(">Alpha</option>") < html.index(">Zeta</option>")
    assert html.count('name="seniority_id"') == 3  # every level, none hidden
    names = re.findall(r'name="seniority_id"[^>]*>\s*([^<]+?)\s*</label>', html)
    assert names == ["Senior", "Regular", "Junior"]  # in the order of the seniority list
    assert checked_levels(html) == []
    pl = text(client, f"/admin/users/{interviewer}/edit", "pl")
    assert re.findall(r'name="seniority_id"[^>]*>\s*([^<]+?)\s*</label>', pl) == [
        "Starszy",
        "Średni",
        "Młodszy",
    ]


def test_form_defaults_to_the_first_area(client, admin, sql, interviewer):
    make_area(sql, "Zeta", "Zeta PL")
    alpha = make_area(sql, "Alpha", "Alfa PL")
    html = text(client, f"/admin/users/{interviewer}/edit", "en")
    assert selected_area(html) == alpha
    assert "Add area qualifications" in html


def test_edit_button_preselects_the_area_and_ticks_exactly_its_levels(
    client, admin, sql, interviewer
):
    java = make_area(sql)
    analyst = make_area(sql, "Business Analyst", "Analityk biznesowy")
    give(sql, interviewer, java, SENIOR)
    give(sql, interviewer, java, JUNIOR)
    give(sql, interviewer, analyst, REGULAR)
    html = text(client, f"/admin/users/{interviewer}/edit?area={java}", "en")
    assert selected_area(html) == java
    assert checked_levels(html) == [SENIOR, JUNIOR]
    assert "Edit area qualifications" in html
    html = text(client, f"/admin/users/{interviewer}/edit?area={analyst}", "en")
    assert selected_area(html) == analyst
    assert checked_levels(html) == [REGULAR]


def test_heading_is_translated(client, admin, sql, interviewer):
    java = make_area(sql)
    give(sql, interviewer, java, SENIOR)
    assert "Edytuj kwalifikacje obszaru" in text(
        client, f"/admin/users/{interviewer}/edit?area={java}", "pl"
    )
    other = make_area(sql, "Business Analyst", "Analityk biznesowy")
    assert "Dodaj kwalifikacje obszaru" in text(
        client, f"/admin/users/{interviewer}/edit?area={other}", "pl"
    )


def test_unassigned_area_shows_empty_ticks_and_add_heading(client, admin, sql, interviewer):
    java = make_area(sql)
    other = make_area(sql, "Business Analyst", "Analityk biznesowy")
    give(sql, interviewer, java, SENIOR)
    html = text(client, f"/admin/users/{interviewer}/edit?area={other}", "en")
    assert selected_area(html) == other
    assert checked_levels(html) == []
    assert "Add area qualifications" in html


@pytest.mark.parametrize("value", ["999", "abc", ""])
def test_invalid_area_parameter_is_ignored(client, admin, sql, interviewer, value):
    first = make_area(sql, "Alpha", "Alfa PL")
    make_area(sql, "Zeta", "Zeta PL")
    client.set_cookie("lang", "en")
    response = client.get(f"/admin/users/{interviewer}/edit", query_string={"area": value})
    assert response.status_code == 200
    assert selected_area(response.get_data(as_text=True)) == first


def test_changing_the_area_select_reloads_the_form_for_that_area(client, admin, sql, interviewer):
    make_area(sql)
    html = text(client, f"/admin/users/{interviewer}/edit", "en")
    assert f'data-base="/admin/users/{interviewer}/edit"' in html
    assert "onchange=" in html and "#qualification-form" in html


def test_edit_page_without_qualifications_shows_empty_state_and_no_edit_buttons(
    client, admin, interviewer, sql
):
    make_area(sql)
    html = text(client, f"/admin/users/{interviewer}/edit", "en")
    assert "No qualifications yet." in html
    assert 'class="chip"' not in html
    assert "/qualifications/" not in html


@pytest.mark.parametrize(
    ("delete_areas", "delete_levels", "links"),
    [
        (True, False, ['href="/admin/areas"']),
        (False, True, ['href="/admin/seniority-levels"']),
        (True, True, ['href="/admin/areas"', 'href="/admin/seniority-levels"']),
    ],
)
def test_form_is_replaced_by_message_when_lists_are_empty(
    client, admin, sql, interviewer, delete_areas, delete_levels, links
):
    if not delete_areas:
        make_area(sql)
    if delete_levels:
        sql("DELETE FROM seniority_levels")
    html = text(client, f"/admin/users/{interviewer}/edit", "en")
    assert "Qualifications need at least one area and one seniority level." in html
    assert 'name="area_id"' not in html and 'name="seniority_id"' not in html
    block = html[html.index('id="qualifications"') :]
    for link in links:
        assert link in block


def test_edit_page_with_validation_error_still_shows_qualifications(
    client, admin, sql, interviewer
):
    give(sql, interviewer, make_area(sql), SENIOR)
    response = client.post(
        f"/admin/users/{interviewer}/edit", data={"name": "", "role": "interviewer"}
    )
    assert response.status_code == 400
    assert 'class="chip"' in response.get_data(as_text=True)


# --- areas and levels in use --------------------------------------------------------------


@pytest.mark.parametrize("kind", ["areas", "seniority-levels"])
def test_item_used_by_a_qualification_cannot_be_deleted(client, admin, sql, interviewer, kind):
    java = make_area(sql)
    give(sql, interviewer, java, SENIOR)
    item_id = java if kind == "areas" else SENIOR
    table = "areas" if kind == "areas" else "seniority_levels"
    client.set_cookie("lang", "en")
    html = client.post(f"/admin/{kind}/{item_id}/delete", follow_redirects=True).get_data(
        as_text=True
    )
    assert "is in use and cannot be deleted." in html
    assert sql(f"SELECT COUNT(*) FROM {table} WHERE id = ?", (item_id,)) == [(1,)]
    # After the qualification is removed, the item can be deleted.
    sql("DELETE FROM interviewer_qualifications")
    client.post(f"/admin/{kind}/{item_id}/delete")
    assert sql(f"SELECT COUNT(*) FROM {table} WHERE id = ?", (item_id,)) == [(0,)]
