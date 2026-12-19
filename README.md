# Tilawah Tracker

A web app for tracking daily Quran reading through the 604-page Madinah Mushaf.

## Why

Reading the Quran regularly is easier when you can see your progress. Tilawah
Tracker helps you answer three questions:

- **Where do I continue?** Pick up exactly where you stopped.
- **How much have I read?** Pages and progress through each khatma.
- **How has my reading developed?** Your history over time.

## Who it's for

Anyone who reads the Quran regularly and wants a simple way to keep track,
without paper notes or spreadsheets.

## How it's built

Built in the open in the TechSpire series, as a real project for building
software with AI agents. The app grows one feature at a time. Each feature's
requirements are agreed before any code is written, so they're decided
feature by feature, not listed here up front.

## Current state

You can register, log in and save the last page you reached, with the ayah
where you stopped if you like. The reading pages then show your real progress:
page, juz, percentage and pages left. Completing a khatma isn't built yet.

## Run it

You'll need [uv](https://docs.astral.sh/uv/) installed.

```bash
uv sync                                                    # create the environment + install Flask
export SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
uv run python app.py                                       # start the app
```

Then open **http://localhost:5001**. Press `Ctrl + C` to stop it.

`SECRET_KEY` signs the login cookie. If it isn't set, the app makes up a
random one at startup, so everyone is logged out whenever it restarts. The
database (`tilawah.db`) is created automatically on first start.

Run the tests with `uv run pytest`.

— TechSpire · @techspire-sa
