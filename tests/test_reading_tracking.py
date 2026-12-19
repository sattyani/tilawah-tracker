"""Tests for reading tracking: what a Reader sees on the reading pages."""

import re
from collections.abc import Callable
from datetime import date
from html import unescape

import pytest
from flask.testing import FlaskClient
from werkzeug.test import TestResponse

import app as app_module
import db


PASSWORD = "correct horse"


def register(client: FlaskClient, name: str, email: str) -> None:
    client.post("/register", data={"name": name, "email": email, "password": PASSWORD})


def login(client: FlaskClient, email: str) -> None:
    client.post("/login", data={"email": email, "password": PASSWORD})


@pytest.fixture
def reader(client: FlaskClient) -> FlaskClient:
    """A test client logged in as a newly registered Reader."""
    register(client, "Samir", "samir@example.com")
    return client


def page_text(client: FlaskClient, path: str) -> str:
    """Return the text a Reader sees on a page, without tags or extra whitespace."""
    resp = client.get(path)
    assert resp.status_code == 200
    return response_text(resp)


def response_text(resp: TestResponse) -> str:
    """Return the text a Reader sees in a response, without tags or extra whitespace."""
    main = resp.get_data(as_text=True).split("<main", 1)[1]
    text = re.sub(r"<!--.*?-->|<[^>]*>", " ", "<main" + main, flags=re.DOTALL)
    return " ".join(text.split())


def set_date(monkeypatch: pytest.MonkeyPatch, day: date) -> None:
    """Make the app believe today is `day`."""
    monkeypatch.setattr(app_module, "current_date", lambda: day)


def submit(client: FlaskClient, page: str, ayah: str = "") -> TestResponse:
    """Submit the update form on Today."""
    return client.post("/update", data={"page": page, "ayah": ayah})


def confirm(
    client: FlaskClient, page: str, ayah: str = "", number: str | None = None,
) -> TestResponse:
    """Confirm an update to Khatma `number`, or to the current one if not given."""
    if number is None:
        shown = re.search(r"Khatma (\d+)", client.get("/").get_data(as_text=True))
        number = shown.group(1) if shown else "1"
    return client.post(
        "/update/confirm", data={"page": page, "ayah": ayah, "khatma_number": number},
    )


def complete(client: FlaskClient) -> TestResponse:
    """Press the "Khatma completed" button on Today."""
    return client.post("/complete")


def confirm_complete(client: FlaskClient, number: str) -> TestResponse:
    """Confirm completing Khatma `number` on the confirmation page."""
    return client.post("/complete/confirm", data={"khatma_number": number})


def read_khatma(
    client: FlaskClient, monkeypatch: pytest.MonkeyPatch, number: int, start: date, end: date,
) -> None:
    """Read and complete Khatma `number`, from its first update to its completion."""
    set_date(monkeypatch, start)
    confirm(client, "1")
    set_date(monkeypatch, end)
    confirm(client, "604")
    assert confirm_complete(client, str(number)).status_code == 302


def saved_updates() -> list[tuple[int, int | None, str]]:
    """Return every kept Position update as (page, ayah, date), oldest first."""
    conn = db.get_connection()
    try:
        rows = conn.execute(
            "SELECT page, ayah, updated_on FROM position_updates ORDER BY id"
        ).fetchall()
    finally:
        conn.close()
    return [tuple(row) for row in rows]


def test_today_shows_a_new_reader_that_khatma_1_has_not_started(reader: FlaskClient) -> None:
    text = page_text(reader, "/")
    assert "Khatma 1 " in text
    assert "Page 0 / 604" in text
    assert "Not started yet" in text
    assert "0% through" in text
    assert "Khatmas completed 0" in text
    assert "Juz" not in text
    assert "Update your position" in text


def test_progress_shows_a_new_reader_the_whole_mushaf_left(reader: FlaskClient) -> None:
    text = page_text(reader, "/progress")
    assert "Khatma 1 " in text
    assert "Page 0 / 604" in text
    assert "Not started yet" in text
    assert "0% through" in text
    assert "604 pages left" in text
    assert "0 Khatmas completed" in text
    assert "Juz" not in text


def test_khatmas_shows_a_new_reader_no_completed_khatmas(reader: FlaskClient) -> None:
    text = page_text(reader, "/khatmas")
    assert "0 Khatmas completed" in text
    assert "0/604 Position" in text
    assert "Not started yet This khatma started" in text
    assert "You haven't completed a Khatma yet." in text
    assert "Duration" not in text


def test_khatmas_shows_when_the_account_was_created(reader: FlaskClient) -> None:
    conn = db.get_connection()
    with conn:
        conn.execute("UPDATE accounts SET created_at = ?", ("2025-03-14 09:00:00",))
    conn.close()
    assert "Mar 2025 Member since" in page_text(reader, "/khatmas")


@pytest.mark.parametrize("path", ["/", "/progress", "/khatmas"])
@pytest.mark.parametrize("started", [False, True])
def test_figures_for_features_not_built_yet_are_hidden(
    reader: FlaskClient, started: bool, path: str,
) -> None:
    if started:
        confirm(reader, "150")
    text = page_text(reader, path).lower()
    for hidden in ["pace", "per day", "/ day", "pages/day", "this month",
                   "days to finish", "goal", "on track", "behind"]:
        assert hidden not in text


# --- Saving a Position ---

def test_submitting_shows_a_confirmation_and_saves_nothing(reader: FlaskClient) -> None:
    resp = submit(reader, "150", "7")
    assert resp.status_code == 200
    text = response_text(resp)
    assert "Page 150" in text
    assert "Ayah 7" in text
    assert "can't go back to an earlier Page" in text
    assert "Cancel" in text
    assert "Page 0 / 604" in page_text(reader, "/")
    assert saved_updates() == []


def test_confirmation_without_an_ayah_shows_only_the_page(reader: FlaskClient) -> None:
    resp = submit(reader, "150")
    assert resp.status_code == 200
    text = response_text(resp)
    assert "Page 150" in text
    assert "Ayah" not in text


def test_confirming_saves_the_position_and_starts_khatma_1(
    reader: FlaskClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_date(monkeypatch, date(2026, 3, 5))
    resp = confirm(reader, "150", "7")
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/"

    today = page_text(reader, "/")
    assert "Khatma 1 " in today
    assert "Page 150 / 604" in today
    assert "Ayah 7" in today
    assert "24% through" in today
    assert "Juz 8" in today
    assert "Not started yet" not in today

    progress = page_text(reader, "/progress")
    assert "Page 150 / 604" in progress
    assert "Ayah 7" in progress
    assert "24% through" in progress
    assert "Juz 8" in progress
    assert "454 pages left" in progress
    assert "Not started yet" not in progress

    khatmas = page_text(reader, "/khatmas")
    assert "150/604 Position" in khatmas
    assert "5 Mar 2026 This khatma started" in khatmas
    assert "Not started yet" not in khatmas


def test_confirmation_page_posts_back_what_was_entered(reader: FlaskClient) -> None:
    html = submit(reader, "150", "7").get_data(as_text=True)
    assert 'action="/update/confirm"' in html
    assert re.search(r'name="page" value="150"', html)
    assert re.search(r'name="ayah" value="7"', html)
    assert re.search(r'name="khatma_number" value="1"', html)
    assert re.search(r'href="/"[^>]*>Cancel<', html)


def test_cancelling_leaves_the_position_unchanged(reader: FlaskClient) -> None:
    confirm(reader, "150", "7")
    html = submit(reader, "200").get_data(as_text=True)
    cancel_path = re.search(r'href="([^"]*)"[^>]*>Cancel<', html).group(1)
    text = page_text(reader, cancel_path)
    assert "Page 150 / 604" in text
    assert "Ayah 7" in text


# --- Rejected updates ---

PAGE_REQUIRED = "Page is required."
PAGE_INVALID = "Page must be a whole number from 1 to 604."
AYAH_INVALID = "Ayah must be a whole number from 1 to 999."
PAGE_TOO_LOW = "Page can't be lower than your Position, Page 150."

REJECTED = [
    ("", "", PAGE_REQUIRED),
    ("   ", "", PAGE_REQUIRED),
    ("abc", "", PAGE_INVALID),
    ("200.5", "", PAGE_INVALID),
    ("-1", "", PAGE_INVALID),
    ("0", "", PAGE_INVALID),
    ("605", "", PAGE_INVALID),
    ("9" * 5000, "", PAGE_INVALID),
    ("149", "", PAGE_TOO_LOW),
    ("200", "abc", AYAH_INVALID),
    ("200", "1.5", AYAH_INVALID),
    ("200", "-1", AYAH_INVALID),
    ("200", "0", AYAH_INVALID),
    ("200", "1000", AYAH_INVALID),
]


@pytest.mark.parametrize("send", [submit, confirm])
@pytest.mark.parametrize("page, ayah, message", REJECTED)
def test_invalid_updates_are_rejected_on_submitting_and_confirming(
    reader: FlaskClient, send: Callable[[FlaskClient, str, str], TestResponse],
    page: str, ayah: str, message: str,
) -> None:
    confirm(reader, "150", "7")
    resp = send(reader, page, ayah)
    assert resp.status_code == 400
    html = unescape(resp.get_data(as_text=True))
    assert message in html
    assert f'value="{page.strip()}"' in html
    assert f'value="{ayah}"' in html
    assert "Page 150 / 604" in html.replace('<span class="of">', "")
    assert len(saved_updates()) == 1


def test_both_messages_show_when_page_and_ayah_are_invalid(reader: FlaskClient) -> None:
    text = unescape(response_text(submit(reader, "605", "0")))
    assert PAGE_INVALID in text
    assert AYAH_INVALID in text


def test_update_without_any_fields_is_rejected(reader: FlaskClient) -> None:
    for path in ["/update", "/update/confirm"]:
        resp = reader.post(path)
        assert resp.status_code == 400
        assert PAGE_REQUIRED in response_text(resp)


def test_outdated_confirmation_cannot_move_the_position_backwards(reader: FlaskClient) -> None:
    assert submit(reader, "150").status_code == 200  # first tab, left waiting
    confirm(reader, "200")  # second tab
    resp = confirm(reader, "150")
    assert resp.status_code == 400
    assert "lower than your Position, Page 200." in unescape(response_text(resp))
    assert "Page 200 / 604" in page_text(reader, "/")


def test_save_position_itself_refuses_a_lower_page(reader: FlaskClient) -> None:
    """Covers two confirmations racing each other, which pages alone can't reproduce."""
    confirm(reader, "200")
    account_id = db.get_account_by_email("samir@example.com")["id"]
    assert db.save_position(account_id, 1, 150, None, date(2026, 3, 5)) is False
    assert "Page 200 / 604" in page_text(reader, "/")


# --- Position rules ---

@pytest.mark.parametrize("page, ayah", [("1", "1"), ("604", "999"), (" 300 ", " 12 ")])
def test_first_update_can_be_any_page(reader: FlaskClient, page: str, ayah: str) -> None:
    assert submit(reader, page, ayah).status_code == 200
    assert confirm(reader, page, ayah).status_code == 302
    text = page_text(reader, "/")
    assert f"Page {page.strip()} / 604" in text
    assert f"Ayah {ayah.strip()} " in text


def test_same_page_can_be_saved_again_with_any_ayah_or_none(reader: FlaskClient) -> None:
    confirm(reader, "150", "7")
    assert submit(reader, "150", "3").status_code == 200
    confirm(reader, "150", "3")
    assert "Ayah 3 " in page_text(reader, "/")
    confirm(reader, "150")
    text = page_text(reader, "/")
    assert "Page 150 / 604" in text
    assert "Ayah 3" not in text


def test_every_update_is_kept_with_its_date(
    reader: FlaskClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_date(monkeypatch, date(2026, 3, 5))
    confirm(reader, "10", "7")
    confirm(reader, "10")
    set_date(monkeypatch, date(2026, 3, 8))
    confirm(reader, "25")
    assert saved_updates() == [
        (10, 7, "2026-03-05"), (10, None, "2026-03-05"), (25, None, "2026-03-08"),
    ]
    assert "5 Mar 2026 This khatma started" in page_text(reader, "/khatmas")


def test_position_is_still_there_after_logging_back_in(reader: FlaskClient) -> None:
    confirm(reader, "150", "7")
    reader.post("/logout")
    login(reader, "samir@example.com")
    text = page_text(reader, "/")
    assert "Page 150 / 604" in text
    assert "Ayah 7" in text


# --- Showing progress ---

# Where each Juz starts in the Madinah Mushaf, from Juz 1 to Juz 30.
JUZ_STARTS = [
    (1, 1), (22, 2), (42, 3), (62, 4), (82, 5), (102, 6), (121, 7), (142, 8),
    (162, 9), (182, 10), (201, 11), (222, 12), (242, 13), (262, 14), (282, 15),
    (302, 16), (322, 17), (342, 18), (362, 19), (382, 20), (402, 21), (422, 22),
    (442, 23), (462, 24), (482, 25), (502, 26), (522, 27), (542, 28), (562, 29),
    (582, 30),
]
LAST_PAGES_OF_A_JUZ = [(21, 1), (120, 6), (141, 7), (200, 10), (221, 11), (581, 29), (604, 30)]


@pytest.mark.parametrize("page, juz", JUZ_STARTS + LAST_PAGES_OF_A_JUZ)
def test_juz_changes_on_the_page_where_it_starts(
    reader: FlaskClient, page: int, juz: int,
) -> None:
    confirm(reader, str(page))
    assert f"Juz {juz} ·" in page_text(reader, "/")
    assert f"Juz {juz} ·" in page_text(reader, "/progress")


@pytest.mark.parametrize("page, percent, pages_left", [
    ("603", "99% through", "1 page left"),
    ("604", "100% through", "0 pages left"),
])
def test_only_the_last_page_is_100_percent(
    reader: FlaskClient, page: str, percent: str, pages_left: str,
) -> None:
    confirm(reader, page)
    text = page_text(reader, "/progress")
    assert f" {percent}" in text
    assert pages_left in text


# --- At Page 604 ---

@pytest.mark.parametrize("ayah", ["", "6"])
def test_at_page_604_today_offers_only_the_khatma_completed_button(
    reader: FlaskClient, ayah: str,
) -> None:
    confirm(reader, "604", ayah)
    html = reader.get("/").get_data(as_text=True).split("<main", 1)[1]
    assert re.findall(r"<button[^>]*>([^<]*)<", html) == ["Khatma completed"]
    assert "<input" not in html
    assert "Update your position" not in html


@pytest.mark.parametrize("send", [submit, confirm])
@pytest.mark.parametrize("page", ["604", "603", "1", ""])
def test_at_page_604_updates_are_rejected(
    reader: FlaskClient, send: Callable[[FlaskClient, str, str], TestResponse], page: str,
) -> None:
    confirm(reader, "604")
    resp = send(reader, page, "6")
    assert resp.status_code == 400
    text = unescape(response_text(resp))
    assert "You've reached Page 604. Complete this Khatma before saving a new Position." in text
    assert "lower than" not in text
    assert len(saved_updates()) == 1


def test_save_position_itself_refuses_updates_at_page_604(reader: FlaskClient) -> None:
    """Covers two confirmations racing each other, which pages alone can't reproduce."""
    confirm(reader, "604")
    account_id = db.get_account_by_email("samir@example.com")["id"]
    assert db.save_position(account_id, 1, 604, 6, date(2026, 3, 5)) is False
    assert len(saved_updates()) == 1


def test_reaching_page_604_does_not_complete_the_khatma(reader: FlaskClient) -> None:
    confirm(reader, "604")
    text = page_text(reader, "/")
    assert "Khatma 1 " in text
    assert "Page 604 / 604" in text
    assert "Khatmas completed 0" in text
    assert "You haven't completed a Khatma yet." in page_text(reader, "/khatmas")


# --- Completing a Khatma ---

TOO_EARLY = "You can complete a Khatma only once your Position is Page 604."


def test_khatma_completed_button_asks_for_confirmation(reader: FlaskClient) -> None:
    confirm(reader, "604")
    resp = complete(reader)
    assert resp.status_code == 200
    assert "Khatma 1 " in response_text(resp)
    html = resp.get_data(as_text=True)
    assert 'action="/complete/confirm"' in html
    assert 'name="khatma_number" value="1"' in html
    cancel_path = re.search(r'href="([^"]*)"[^>]*>Cancel<', html).group(1)
    text = page_text(reader, cancel_path)
    assert "Page 604 / 604" in text
    assert "Khatmas completed 0" in text


def test_completing_shows_the_khatma_and_its_duration_on_khatmas(
    reader: FlaskClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_date(monkeypatch, date(2026, 2, 27))
    confirm(reader, "300")
    set_date(monkeypatch, date(2026, 3, 5))
    confirm(reader, "604", "6")
    set_date(monkeypatch, date(2026, 3, 8))  # completed later than Page 604 was reached
    resp = confirm_complete(reader, "1")
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/khatmas"
    text = page_text(reader, "/khatmas")
    assert "Khatma 1 completed. Duration: 10 days." in text
    assert "Khatma 1 27 Feb 2026 8 Mar 2026 10 days" in text
    assert "1 Khatmas completed" in text
    assert "You haven't completed a Khatma yet." not in text
    # The message is for that moment only; the Khatma stays in the list.
    assert "Duration: 10 days." not in page_text(reader, "/khatmas")


def test_starting_and_completing_on_the_same_day_is_a_duration_of_1(
    reader: FlaskClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    read_khatma(reader, monkeypatch, 1, date(2026, 3, 5), date(2026, 3, 5))
    text = page_text(reader, "/khatmas")
    assert "Duration: 1 day." in text
    assert text.endswith("Khatma 1 5 Mar 2026 5 Mar 2026 1 day")


@pytest.mark.parametrize("page", [None, "1", "603"])
def test_a_khatma_cannot_be_completed_before_page_604(
    reader: FlaskClient, page: str | None,
) -> None:
    if page:
        confirm(reader, page)
    for resp in [complete(reader), confirm_complete(reader, "1")]:
        assert resp.status_code == 400
        assert TOO_EARLY in response_text(resp)
    text = page_text(reader, "/")
    assert "Khatma 1 " in text
    assert f"Page {page or 0} / 604" in text
    assert "Khatmas completed 0" in text


@pytest.mark.parametrize("number", ["", "abc", "0", "-1", "2", "9" * 5000])
def test_completing_is_rejected_unless_it_names_the_current_khatma(
    reader: FlaskClient, number: str,
) -> None:
    confirm(reader, "604")
    assert confirm_complete(reader, number).status_code == 400
    assert reader.post("/complete/confirm").status_code == 400
    assert "Khatmas completed 0" in page_text(reader, "/")


def test_confirming_twice_completes_only_one_khatma(
    reader: FlaskClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    read_khatma(reader, monkeypatch, 1, date(2026, 3, 5), date(2026, 3, 8))
    set_date(monkeypatch, date(2026, 3, 9))
    resp = confirm_complete(reader, "1")
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/khatmas"
    text = page_text(reader, "/khatmas")
    assert "1 Khatmas completed" in text
    assert "Khatma 1 5 Mar 2026 8 Mar 2026 4 days" in text


def test_an_outdated_confirmation_does_not_complete_the_next_khatma(
    reader: FlaskClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    read_khatma(reader, monkeypatch, 1, date(2026, 3, 5), date(2026, 3, 8))
    confirm(reader, "604")
    confirm_complete(reader, "1")
    text = page_text(reader, "/")
    assert "Khatma 2 " in text
    assert "Khatmas completed 1" in text


# --- The next Khatma ---

def test_next_khatma_has_not_started_until_its_first_update(
    reader: FlaskClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    read_khatma(reader, monkeypatch, 1, date(2026, 3, 5), date(2026, 3, 8))
    for path in ["/", "/progress"]:
        text = page_text(reader, path)
        assert "Khatma 2 " in text
        assert "Page 0 / 604" in text
        assert "Not started yet · 0% through" in text
        assert "Juz" not in text
    assert "Khatmas completed 1" in page_text(reader, "/")
    assert "1 Khatmas completed" in page_text(reader, "/progress")
    assert "Update your position" in page_text(reader, "/")
    text = page_text(reader, "/khatmas")
    assert "0/604 Position" in text
    assert "Not started yet This khatma started" in text


@pytest.mark.parametrize("started", [False, True])
def test_an_outdated_update_is_not_saved_in_the_next_khatma(
    reader: FlaskClient, monkeypatch: pytest.MonkeyPatch, started: bool,
) -> None:
    read_khatma(reader, monkeypatch, 1, date(2026, 3, 5), date(2026, 3, 8))
    if started:
        confirm(reader, "20")
    for number in ["1", "3", "abc", ""]:
        resp = confirm(reader, "604", number=number)
        assert resp.status_code == 400
        assert "This confirmation is out of date." in response_text(resp)
    text = page_text(reader, "/")
    assert "Khatma 2 " in text
    assert f"Page {20 if started else 0} / 604" in text


@pytest.mark.parametrize("start, started, duration", [
    (date(2026, 3, 8), "8 Mar 2026", "13 days"),
    (date(2026, 3, 15), "15 Mar 2026", "6 days"),
])
def test_next_khatma_starts_on_the_day_of_its_first_update(
    reader: FlaskClient, monkeypatch: pytest.MonkeyPatch,
    start: date, started: str, duration: str,
) -> None:
    read_khatma(reader, monkeypatch, 1, date(2026, 3, 5), date(2026, 3, 8))
    set_date(monkeypatch, start)
    confirm(reader, "20")
    today = page_text(reader, "/")
    assert "Khatma 2 " in today
    assert "Page 20 / 604" in today
    assert f"{started} This khatma started" in page_text(reader, "/khatmas")

    set_date(monkeypatch, date(2026, 3, 20))
    confirm(reader, "604")
    confirm_complete(reader, "2")
    text = page_text(reader, "/khatmas")
    assert "2 Khatmas completed" in text
    assert (
        f"Khatma 2 {started} 20 Mar 2026 {duration}"
        " Khatma 1 5 Mar 2026 8 Mar 2026 4 days"
    ) in text
    assert "Khatma 3 " in page_text(reader, "/")


# --- Access ---

def test_a_reader_never_sees_another_readers_position(reader: FlaskClient) -> None:
    confirm(reader, "150", "7")
    reader.post("/logout")
    register(reader, "Maryam", "maryam@example.com")
    for path in ["/", "/progress", "/khatmas"]:
        text = page_text(reader, path)
        assert "Not started yet" in text
        assert "150 / 604" not in text
        assert "150/604" not in text
    confirm(reader, "20")
    reader.post("/logout")
    login(reader, "samir@example.com")
    assert "Page 150 / 604" in page_text(reader, "/")


@pytest.mark.parametrize("send", [submit, confirm])
def test_logged_out_visitors_are_sent_to_login_and_nothing_is_saved(
    client: FlaskClient, send: Callable[[FlaskClient, str], TestResponse],
) -> None:
    resp = send(client, "150")
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/login"
    assert saved_updates() == []


def test_a_reader_never_sees_another_readers_completed_khatmas(
    reader: FlaskClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    read_khatma(reader, monkeypatch, 1, date(2026, 3, 5), date(2026, 3, 8))
    reader.post("/logout")
    register(reader, "Maryam", "maryam@example.com")
    assert "Khatma 1 " in page_text(reader, "/")
    assert "Khatmas completed 0" in page_text(reader, "/")
    assert "0 Khatmas completed" in page_text(reader, "/progress")
    text = page_text(reader, "/khatmas")
    assert "0 Khatmas completed" in text
    assert "You haven't completed a Khatma yet." in text
    assert "8 Mar 2026" not in text


def test_logged_out_visitors_cannot_complete_a_khatma(reader: FlaskClient) -> None:
    confirm(reader, "604")
    reader.post("/logout")
    for resp in [complete(reader), confirm_complete(reader, "1")]:
        assert resp.status_code == 302
        assert resp.headers["Location"] == "/login"
    login(reader, "samir@example.com")
    text = page_text(reader, "/")
    assert "Page 604 / 604" in text
    assert "Khatmas completed 0" in text


def test_accounts_from_before_reading_tracking_keep_working(reader: FlaskClient) -> None:
    conn = db.get_connection()
    with conn:
        conn.execute("DROP TABLE position_updates")
        conn.execute("DROP TABLE khatmas")
    conn.close()
    db.init_db()  # what the app does when it starts
    reader.post("/logout")
    login(reader, "samir@example.com")
    assert "Not started yet" in page_text(reader, "/")
    confirm(reader, "150")
    assert "Page 150 / 604" in page_text(reader, "/")
