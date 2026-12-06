"""Tests for account authentication V1: register, login, logout, and page gating."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from flask.testing import FlaskClient
from werkzeug.security import check_password_hash
from werkzeug.test import TestResponse

import app as app_module
import db

PASSWORD = "correct horse"
PROTECTED_GET = ["/", "/progress", "/khatmas"]


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[FlaskClient]:
    """A test client backed by a fresh temporary database."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()
    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as client:
        yield client


def register(client: FlaskClient, name: str = "Samir",
             email: str = "samir@example.com",
             password: str = PASSWORD) -> TestResponse:
    return client.post("/register", data={
        "name": name, "email": email, "password": password,
    })


def login(client: FlaskClient, email: str = "samir@example.com",
          password: str = PASSWORD) -> TestResponse:
    return client.post("/login", data={"email": email, "password": password})


def logout(client: FlaskClient) -> TestResponse:
    return client.post("/logout")


# 1
def test_register_creates_account_logs_in_and_hashes_password(client: FlaskClient) -> None:
    resp = register(client, name="  Samir  ", email="  Samir@Example.COM ")
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/"

    account = db.get_account_by_email("samir@example.com")
    assert account is not None
    assert account["name"] == "Samir"
    assert account["password_hash"] != PASSWORD
    assert check_password_hash(account["password_hash"], PASSWORD)

    page = client.get("/")
    assert page.status_code == 200
    assert b"Samir" in page.data


# 2
def test_register_duplicate_email_any_case(client: FlaskClient) -> None:
    register(client)
    logout(client)
    resp = register(client, email="SAMIR@example.com")
    assert resp.status_code == 400
    assert b"An account with this email already exists." in resp.data


# 3
@pytest.mark.parametrize("name, email, password, message", [
    ("", "a@b.co", PASSWORD, "Name is required."),
    ("   ", "a@b.co", PASSWORD, "Name is required."),
    ("x" * 51, "a@b.co", PASSWORD, "Name must be at most 50 characters."),
    ("Samir", "", PASSWORD, "Email is required."),
    ("Samir", "not-an-email", PASSWORD, "Enter a valid email address."),
    ("Samir", "a@b", PASSWORD, "Enter a valid email address."),
    ("Samir", "a" * 250 + "@b.co", PASSWORD, "Email must be at most 254 characters."),
    ("Samir", "a@b.co", "x" * 7, "Password must be at least 8 characters."),
    ("Samir", "a@b.co", "x" * 129, "Password must be at most 128 characters."),
])
def test_register_validation_errors(client: FlaskClient, name: str, email: str,
                                    password: str, message: str) -> None:
    resp = register(client, name=name, email=email, password=password)
    assert resp.status_code == 400
    assert message.encode() in resp.data
    if name.strip():
        assert f'value="{name.strip()}"'.encode() in resp.data
    if email:
        assert f'value="{email}"'.encode() in resp.data
    assert password.encode() not in resp.data or password == ""


@pytest.mark.parametrize("name, email, password", [
    ("x", "a@b.co", "x" * 8),
    ("x" * 50, "a" * 249 + "@b.co", "x" * 128),
])
def test_register_accepts_boundary_lengths(client: FlaskClient, name: str,
                                           email: str, password: str) -> None:
    assert len(email) in (6, 254)
    resp = register(client, name=name, email=email, password=password)
    assert resp.status_code == 302


# 4
def test_login_success(client: FlaskClient) -> None:
    register(client)
    logout(client)
    resp = login(client, email=" SAMIR@example.com ")
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/"
    page = client.get("/")
    assert b'<span class="greeting">Samir</span>' in page.data


# 5
@pytest.mark.parametrize("email, password", [
    ("samir@example.com", "wrong password"),
    ("nobody@example.com", PASSWORD),
    ("", ""),
])
def test_login_failure_is_generic(client: FlaskClient, email: str, password: str) -> None:
    register(client)
    logout(client)
    resp = login(client, email=email, password=password)
    assert resp.status_code == 400
    assert b"Email or password is incorrect." in resp.data
    assert client.get("/").status_code == 302


# 6
def test_logout_clears_session(client: FlaskClient) -> None:
    register(client)
    resp = logout(client)
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/login"
    today_page = client.get("/")
    assert today_page.status_code == 302
    assert today_page.headers["Location"] == "/login"


# 7
@pytest.mark.parametrize("path", PROTECTED_GET)
def test_protected_pages_redirect_when_logged_out(client: FlaskClient, path: str) -> None:
    resp = client.get(path)
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/login"


def test_update_redirects_when_logged_out(client: FlaskClient) -> None:
    resp = client.post("/update", data={"page": "150"})
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/login"


def test_protected_pages_load_when_logged_in(client: FlaskClient) -> None:
    register(client)
    for path in PROTECTED_GET:
        assert client.get(path).status_code == 200
    khatmas = client.get("/khatmas")
    account = db.get_account_by_email("samir@example.com")
    assert app_module._member_since(account["created_at"]).encode() in khatmas.data


# 8
@pytest.mark.parametrize("path", ["/login", "/register"])
def test_logged_in_reader_is_redirected_from_auth_pages(client: FlaskClient, path: str) -> None:
    register(client)
    resp = client.get(path)
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/"


# 9
def test_session_for_deleted_account_is_logged_out(client: FlaskClient) -> None:
    register(client)
    conn = db.get_connection()
    with conn:
        conn.execute("DELETE FROM accounts")
    conn.close()
    resp = client.get("/")
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/login"
    with client.session_transaction() as sess:
        assert "account_id" not in sess


# 10
def test_logout_via_get_is_rejected(client: FlaskClient) -> None:
    register(client)
    assert client.get("/logout").status_code == 405
    assert client.get("/").status_code == 200


# 11
def test_session_cookie_flags(client: FlaskClient) -> None:
    resp = register(client)
    cookie = resp.headers["Set-Cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie
