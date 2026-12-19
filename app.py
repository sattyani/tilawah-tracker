"""Tilawah Tracker — Flask app.

Readers can register, log in and log out. Once logged in, they save the Position
they reached in their current Khatma and see their progress through the Mushaf.
"""

import os
import re
import secrets
from bisect import bisect_right
from datetime import date, datetime
from functools import wraps
from typing import Any, Callable

from flask import (
    Flask, flash, g, redirect, render_template, request, session, url_for,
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

# --- Reading ---

AYAH_MAX = 999

UPDATES_CLOSED = (
    f"You've reached Page {db.MUSHAF_PAGES}."
    " Complete this Khatma before saving a new Position."
)
OUTDATED_UPDATE = "This confirmation is out of date. Enter your Position again."
COMPLETED_TOO_EARLY = (
    f"You can complete a Khatma only once your Position is Page {db.MUSHAF_PAGES}."
)

# The Page each of the 30 Juz starts on in the Madinah Mushaf. Checked against the
# Page and Juz data of api.alquran.cloud, and spot-checked on api.quran.com.
JUZ_START_PAGES = [
    1, 22, 42, 62, 82, 102, 121, 142, 162, 182,
    201, 222, 242, 262, 282, 302, 322, 342, 362, 382,
    402, 422, 442, 462, 482, 502, 522, 542, 562, 582,
]


def current_date() -> date:
    """Return today's date on the server."""
    return date.today()


def _juz_of(page: int) -> int:
    """Return the Juz of a Page; where a Juz starts partway down, that Juz."""
    return bisect_right(JUZ_START_PAGES, page)


def _format_day(day: str) -> str:
    """Format a stored date like '5 Nov 2026'."""
    parsed = date.fromisoformat(day)
    return f"{parsed.day} {parsed:%b %Y}"


def _format_duration(started_on: str, completed_on: str) -> str:
    """Return a Khatma's Duration, counting both days, like '10 days'."""
    days = (date.fromisoformat(completed_on) - date.fromisoformat(started_on)).days + 1
    return f"{days} day{'' if days == 1 else 's'}"


def _completed_khatmas(account_id: int) -> list[dict[str, Any]]:
    """Return a Reader's completed Khatmas as the Khatmas page shows them, newest first."""
    return [
        {
            "number": khatma["number"],
            "started_on": _format_day(khatma["started_on"]),
            "completed_on": _format_day(khatma["completed_on"]),
            "duration": _format_duration(khatma["started_on"], khatma["completed_on"]),
        }
        for khatma in db.get_completed_khatmas(account_id)
    ]


def _current_progress(account_id: int) -> dict[str, Any]:
    """Return the figures the reading pages show for a Reader's current Khatma."""
    khatma = db.get_current_khatma(account_id)
    position = khatma["page"] if khatma else 0
    khatmas_completed = len(db.get_completed_khatmas(account_id))
    return {
        "khatma_number": khatma["number"] if khatma else khatmas_completed + 1,
        "started_on": _format_day(khatma["started_on"]) if khatma else None,
        "position": position,
        "ayah": khatma["ayah"] if khatma else None,
        "juz": _juz_of(position) if khatma else None,
        "total_pages": db.MUSHAF_PAGES,
        "at_last_page": position == db.MUSHAF_PAGES,
        # Rounded down, so only Page 604 shows 100%.
        "percent": position * 100 // db.MUSHAF_PAGES,
        "pages_left": db.MUSHAF_PAGES - position,
        "khatmas_completed": khatmas_completed,
    }


def _parse_whole_number(text: str, maximum: int) -> int | None:
    """Return the whole number from 1 to `maximum` written in `text`, or None."""
    # The length check also keeps int() away from absurdly long input.
    if not text.isdecimal() or len(text) > 10:
        return None
    number = int(text)
    return number if 1 <= number <= maximum else None


def _update_field(name: str) -> str:
    """Return what was entered in a field of the update form ("" if nothing)."""
    return request.form.get(name, "").strip()


def _read_update() -> tuple[int | None, int | None, list[str]]:
    """Return the Page, the Ayah and the error messages for the submitted update."""
    progress = _current_progress(g.reader["id"])
    if progress["at_last_page"]:
        return None, None, [UPDATES_CLOSED]
    position = progress["position"]
    page_text = _update_field("page")
    ayah_text = _update_field("ayah")
    errors = []
    page = _parse_whole_number(page_text, db.MUSHAF_PAGES)
    if not page_text:
        errors.append("Page is required.")
    elif page is None:
        errors.append(f"Page must be a whole number from 1 to {db.MUSHAF_PAGES}.")
    elif page < position:
        errors.append(f"Page can't be lower than your Position, Page {position}.")
    ayah = _parse_whole_number(ayah_text, AYAH_MAX)
    if ayah_text and ayah is None:
        errors.append(f"Ayah must be a whole number from 1 to {AYAH_MAX}.")
    return page, ayah, errors


def _confirmed_khatma_number() -> int | None:
    """Return the Khatma number a confirmation was for, or None if it isn't valid.

    It keeps an outdated confirmation from changing a later Khatma.
    """
    current = _current_progress(g.reader["id"])["khatma_number"]
    return _parse_whole_number(request.form.get("khatma_number", ""), current)


def _completed_message(account_id: int) -> str:
    """Return the message for the Khatma a Reader has just completed."""
    khatma = _completed_khatmas(account_id)[0]
    return f"Khatma {khatma['number']} completed. Duration: {khatma['duration']}."


def _render_today(errors: list[str] | None = None) -> str:
    """Render Today, keeping whatever was entered in the update form."""
    return render_template(
        "today.html",
        progress=_current_progress(g.reader["id"]),
        ayah_max=AYAH_MAX,
        errors=errors,
        page=_update_field("page"),
        ayah=_update_field("ayah"),
    )


# --- Authentication helpers ---

@app.before_request
def load_reader() -> None:
    """Load the logged-in reader into g.reader; drop sessions for deleted accounts."""
    g.reader = None
    account_id = session.get("account_id")
    if account_id is None:
        return
    g.reader = db.get_account_by_id(account_id)
    if g.reader is None:
        session.clear()


@app.context_processor
def inject_reader() -> dict[str, Any]:
    """Make the logged-in reader available to every template as `reader`."""
    return {"reader": g.get("reader")}


def login_required(view: Callable[..., Any]) -> Callable[..., Any]:
    """Redirect to the login page unless someone is logged in."""
    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if g.reader is None:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def _log_in(account_id: int) -> None:
    """Start a fresh session for this account."""
    session.clear()
    session["account_id"] = account_id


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
def today() -> str:
    """Today: the progress card and the position update form."""
    return _render_today()


@app.route("/progress")
@login_required
def progress() -> str:
    """Current Khatma: how far the Reader is and how many Pages are left."""
    return render_template("progress.html", progress=_current_progress(g.reader["id"]))


@app.route("/khatmas")
@login_required
def khatmas() -> str:
    """Khatmas: overview and the completed Khatmas."""
    return render_template(
        "khatmas.html",
        progress=_current_progress(g.reader["id"]),
        completed=_completed_khatmas(g.reader["id"]),
        member_since=_member_since(g.reader["created_at"]),
    )


@app.route("/update", methods=["POST"])
@login_required
def update() -> str | tuple[str, int]:
    """Show what the Reader entered and ask them to confirm; saves nothing."""
    page, ayah, errors = _read_update()
    if errors:
        return _render_today(errors), 400
    return render_template(
        "confirm_update.html",
        progress=_current_progress(g.reader["id"]),
        page=page,
        ayah=ayah,
    )


@app.route("/update/confirm", methods=["POST"])
@login_required
def confirm_update() -> Response | tuple[str, int]:
    """Check the confirmed update again, then save it."""
    page, ayah, errors = _read_update()
    if not errors:
        number = _confirmed_khatma_number()
        if number and db.save_position(
            g.reader["id"], number, page, ayah, current_date(),
        ):
            return redirect(url_for("today"))
        # Either another update was saved since the check above, or the
        # confirmation was for a different Khatma.
        errors = _read_update()[2] or [OUTDATED_UPDATE]
    return _render_today(errors), 400


@app.route("/complete", methods=["POST"])
@login_required
def complete() -> str | tuple[str, int]:
    """Ask the Reader to confirm completing their Khatma; completes nothing."""
    progress = _current_progress(g.reader["id"])
    if not progress["at_last_page"]:
        return _render_today([COMPLETED_TOO_EARLY]), 400
    return render_template("confirm_complete.html", progress=progress)


@app.route("/complete/confirm", methods=["POST"])
@login_required
def confirm_complete() -> Response | tuple[str, int]:
    """Complete the Khatma the Reader confirmed, then show it on the Khatmas page."""
    account_id = g.reader["id"]
    number = _confirmed_khatma_number()
    if number and db.complete_khatma(account_id, number, current_date()):
        flash(_completed_message(account_id))
    elif number in (None, _current_progress(account_id)["khatma_number"]):
        return _render_today([COMPLETED_TOO_EARLY]), 400
    # Confirming again for a completed Khatma changes nothing and lands here too.
    return redirect(url_for("khatmas"))


# --- Authentication ---

@app.route("/login", methods=["GET", "POST"])
def login() -> str | Response | tuple[str, int]:
    """Log in with email and password."""
    if g.reader is not None:
        return redirect(url_for("today"))
    if request.method == "GET":
        return render_template("login.html", email="")

    email = _normalize_email(request.form.get("email", ""))
    password = request.form.get("password", "")
    account = db.get_account_by_email(email) if email else None
    if account is None or not check_password_hash(account["password_hash"], password):
        return render_template(
            "login.html", errors=[LOGIN_FAILED], email=email,
        ), 400

    _log_in(account["id"])
    return redirect(url_for("today"))


@app.route("/register", methods=["GET", "POST"])
def register() -> str | Response | tuple[str, int]:
    """Create an account, then log the new reader in."""
    if g.reader is not None:
        return redirect(url_for("today"))
    if request.method == "GET":
        return render_template("register.html", name="", email="")

    name = request.form.get("name", "").strip()
    email = _normalize_email(request.form.get("email", ""))
    password = request.form.get("password", "")

    errors = _validate_registration(name, email, password)
    account_id = None
    if not errors:
        account_id = db.create_account(name, email, generate_password_hash(password))
        if account_id is None:
            errors.append(EMAIL_TAKEN)
    if errors:
        return render_template(
            "register.html", errors=errors, name=name, email=email,
        ), 400

    _log_in(account_id)
    return redirect(url_for("today"))


@app.route("/logout", methods=["POST"])
def logout() -> Response:
    """End the session and go back to the login page."""
    session.clear()
    return redirect(url_for("login"))


if __name__ == "__main__":
    db.init_db()
    # Port 5001 (macOS uses 5000 for AirPlay).
    app.run(debug=True, port=5001)
