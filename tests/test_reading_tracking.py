"""Tests for reading tracking: what a Reader sees on the reading pages."""

import re

import pytest
from flask.testing import FlaskClient

import db


@pytest.fixture
def reader(client: FlaskClient) -> FlaskClient:
    """A test client logged in as a newly registered Reader."""
    client.post("/register", data={
        "name": "Samir", "email": "samir@example.com", "password": "correct horse",
    })
    return client


def page_text(client: FlaskClient, path: str) -> str:
    """Return the text a Reader sees on a page, without tags or extra whitespace."""
    resp = client.get(path)
    assert resp.status_code == 200
    main = resp.get_data(as_text=True).split("<main", 1)[1]
    text = re.sub(r"<!--.*?-->|<[^>]*>", " ", "<main" + main, flags=re.DOTALL)
    return " ".join(text.split())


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
def test_figures_for_features_not_built_yet_are_hidden(reader: FlaskClient, path: str) -> None:
    text = page_text(reader, path).lower()
    for hidden in ["pace", "per day", "/ day", "pages/day", "this month",
                   "days to finish", "goal", "on track", "behind"]:
        assert hidden not in text
