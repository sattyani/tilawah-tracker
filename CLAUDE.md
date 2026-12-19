# Tilawah Tracker

## Overview

A Flask app for tracking daily Quran reading through the 604-page Madinah Mushaf.
Each feature's requirements are agreed before any code is written.

## Where things belong

- Routes live in `app.py`. Keep them thin: read the request, call a function, render a template.
- All database code lives in `db.py` — never inside a route.
- `tilawah.db` is created by `db.py`. It's in `.gitignore`: never commit it or edit it by hand.
- Every page is a template that extends `templates/base.html`.
- All styles live in `static/style.css` — no `<style>` tags and no `style=` attributes. The one
  exception: a value computed in Python, like the progress bar's width.
- Tests live in `tests/`, one `test_<feature>.py` per feature.

## Code tyle

- Python: PEP 8 — `snake_case` for functions and variables, `UPPER_CASE` for constants
- Type hints on every function's parameters and return value
- Templates: `url_for()` for every internal link — never hardcode URLs
- Errors: `abort()` for HTTP errors — never return a bare error string
- SQL: always parameterized (`?` placeholders) — never f-strings in SQL
- Input: validate every form value on the server — never trust the browser

## Stack

- Fixed: Python 3.10+, Flask, uv (never `pip`, never `python -m venv`), and SQLite through the
  built-in `sqlite3` module.
- SQLite foreign keys are off by default — every connection must run `PRAGMA foreign_keys = ON`.
- Anything new — a framework, library, JavaScript, or service — is proposed with a reason and
  agreed before it's used. Never add a dependency silently.

## Scope

- Build only what we've agreed on for the current feature. Nothing extra.

## Agent skills

### Issue tracker

Issues and specs live as GitHub issues in `sattyani/tilawah-tracker`, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
