"""Tilawah Tracker — Flask app.

Users can register, log in and log out; the reading pages require login. The
reading data (progress, pace, khatmas) is still hardcoded and the update form
doesn't save yet: each is built when its feature is agreed.
"""

import os
import re
import secrets
from datetime import datetime
from functools import wraps
from typing import Any, Callable

from flask import (
    Flask, g, redirect, render_template, request, session, url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.wrappers import Response

import db

app = Flask(__name__)
# Set SECRET_KEY in the environment; without it, a random key is used and
# everyone is logged out whenever the app restarts.
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

# --- Account validation rules ---

NAME_MAX = 50
EMAIL_MAX = 254
PASSWORD_MIN = 8
PASSWORD_MAX = 128
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

LOGIN_FAILED = "Email or password is incorrect."
EMAIL_TAKEN = "An account with this email already exists."

# --- Placeholder data (hardcoded for now — no reading data in the database yet) ---

# Where the reader currently is, this cycle.
PROGRESS = {
    "cycle": 1,
    "current_page": 142,
    "total_pages": 604,    # pages in the Mushaf
    "current_juz": 8,
    "ayah": 5,
    "cycle_started": "Sep 18, 2026",
}

# Pace / activity figures.
PACE = {
    "this_month_pages": 96,
    "pages_per_day": 8,
    "cycles_done": 2,
}

# The reader's goal, used for the KPI check.
TARGET = {
    "days_per_khatma": 30,   # "monthly khatma"
    "pages_per_juz": 20,
}

# Completed khatmas so far (newest first).
KHATMAS = [
    {"n": 2, "started": "Aug 10, 2026", "finished": "Sep 16, 2026", "days": 37},
    {"n": 1, "started": "Jul 5, 2026",  "finished": "Aug 8, 2026",  "days": 34},
]


def _percent() -> int:
    return round(PROGRESS["current_page"] / PROGRESS["total_pages"] * 100)


# --- Authentication helpers ---

@app.before_request
def load_user() -> None:
    """Load the logged-in user into g.user; drop sessions for deleted users."""
    g.user = None
    user_id = session.get("user_id")
    if user_id is None:
        return
    g.user = db.get_user_by_id(user_id)
    if g.user is None:
        session.clear()


@app.context_processor
def inject_user() -> dict[str, Any]:
    """Make the logged-in user available to every template as `user`."""
    return {"user": g.get("user")}


def login_required(view: Callable[..., Any]) -> Callable[..., Any]:
    """Redirect to the login page unless someone is logged in."""
    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if g.user is None:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def _log_in(user_id: int) -> None:
    """Start a fresh session for this user."""
    session.clear()
    session["user_id"] = user_id


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _validate_registration(name: str, email: str, password: str) -> list[str]:
    """Return the list of error messages for a registration form (empty if valid)."""
    errors = []
    if not name:
        errors.append("Name is required.")
    elif len(name) > NAME_MAX:
        errors.append(f"Name must be at most {NAME_MAX} characters.")
    if not email:
        errors.append("Email is required.")
    elif len(email) > EMAIL_MAX:
        errors.append(f"Email must be at most {EMAIL_MAX} characters.")
    elif not EMAIL_PATTERN.match(email):
        errors.append("Enter a valid email address.")
    if len(password) < PASSWORD_MIN:
        errors.append(f"Password must be at least {PASSWORD_MIN} characters.")
    elif len(password) > PASSWORD_MAX:
        errors.append(f"Password must be at most {PASSWORD_MAX} characters.")
    return errors


def _member_since(created_at: str) -> str:
    """Format a stored timestamp like 'Nov 2026'."""
    return datetime.fromisoformat(created_at).strftime("%b %Y")


# --- Pages ---

@app.route("/")
@login_required
def home() -> str:
    """Today: the progress card, last stop, and the update form."""
    return render_template(
        "index.html",
        progress=PROGRESS, pace=PACE, percent=_percent(),
    )


@app.route("/progress")
@login_required
def progress() -> str:
    """This cycle: progress, pace, and the goal check."""
    target_per_day = round(PROGRESS["total_pages"] / TARGET["days_per_khatma"])
    on_track = PACE["pages_per_day"] >= target_per_day
    pages_left = PROGRESS["total_pages"] - PROGRESS["current_page"]
    days_to_finish = round(pages_left / PACE["pages_per_day"])
    return render_template(
        "progress.html",
        progress=PROGRESS, pace=PACE, percent=_percent(),
        target_per_day=target_per_day, on_track=on_track,
        pages_left=pages_left, days_to_finish=days_to_finish,
    )


@app.route("/khatmas")
@login_required
def khatmas() -> str:
    """Dashboard: total khatmas and the khatma history."""
    return render_template(
        "khatmas.html",
        progress=PROGRESS, pace=PACE, khatmas=KHATMAS,
        member_since=_member_since(g.user["created_at"]),
    )


@app.route("/update", methods=["POST"])
@login_required
def update() -> Response:
    """Not built yet — the new last stop isn't saved yet."""
    return redirect(url_for("home"))


# --- Authentication ---

@app.route("/login", methods=["GET", "POST"])
def login() -> str | Response | tuple[str, int]:
    """Log in with email and password."""
    if g.user is not None:
        return redirect(url_for("home"))
    if request.method == "GET":
        return render_template("login.html", email="")

    email = _normalize_email(request.form.get("email", ""))
    password = request.form.get("password", "")
    user = db.get_user_by_email(email) if email else None
    if user is None or not check_password_hash(user["password_hash"], password):
        return render_template(
            "login.html", errors=[LOGIN_FAILED], email=email,
        ), 400

    _log_in(user["id"])
    return redirect(url_for("home"))


@app.route("/register", methods=["GET", "POST"])
def register() -> str | Response | tuple[str, int]:
    """Create an account, then log the new user in."""
    if g.user is not None:
        return redirect(url_for("home"))
    if request.method == "GET":
        return render_template("register.html", name="", email="")

    name = request.form.get("name", "").strip()
    email = _normalize_email(request.form.get("email", ""))
    password = request.form.get("password", "")

    errors = _validate_registration(name, email, password)
    user_id = None
    if not errors:
        user_id = db.create_user(name, email, generate_password_hash(password))
        if user_id is None:
            errors.append(EMAIL_TAKEN)
    if errors:
        return render_template(
            "register.html", errors=errors, name=name, email=email,
        ), 400

    _log_in(user_id)
    return redirect(url_for("home"))


@app.route("/logout", methods=["POST"])
def logout() -> Response:
    """End the session and go back to the login page."""
    session.clear()
    return redirect(url_for("login"))


if __name__ == "__main__":
    db.init_db()
    # Port 5001 (macOS uses 5000 for AirPlay).
    app.run(debug=True, port=5001)
