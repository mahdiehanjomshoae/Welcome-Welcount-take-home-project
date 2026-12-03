# Newcomer Account — build round

A tiny version of a Welcount payment account: an API, one screen, and two tests.

## Stack

- Python 3.12, FastAPI, SQLAlchemy 2.0
- SQLite (file `welcount.db`, created automatically on first run)
- Server-rendered HTML (Jinja2) — no separate frontend app
- pytest + FastAPI's `TestClient` for tests

## How to run

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate | macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/ for the screen, or call the API directly:

- `GET /account` — balance, available balance, transactions (newest first)
- `POST /transactions` — body `{"amount": "-30", "label": "coffee", "reference": "abc", "type": "card_pending"}`
  (`type` is one of `transfer`, `card_pending`, `card_settled`)

## Tests

```bash
pytest
```

Covers FR8 (a payment that would take the available balance below zero is
refused) and FR9 (the same reference + type sent twice is counted once),
plus the pending → settled reconciliation and the HTML form.

## Design, in one paragraph

The `transactions` table is an append-only ledger: nothing is ever updated
or deleted. `balance` and `available_balance` are always *derived* from it
(service.py), not stored as a counter that could drift out of sync. A
`card_pending` row lowers the available balance only, until a
`card_settled` row with the same `reference` appears — at that point its
money counts through the balance instead, and the available balance
catches back up to the balance. Duplicates (FR4) are caught by a database
`UNIQUE(reference, type)` constraint, so a race between two identical
requests can't slip past a check made at the application level.

The code is layered: `main.py` (router) only parses a request and calls
`service.py` (business rules), which in turn never writes a database query
itself — it asks `repository.py` for data. That split means the balance
rules don't know or care how transactions are actually stored, and
`service.py`'s tests run against the business logic without going through
HTTP at all.

## Configuration

Everything has a default, so the app runs with zero setup. To override
it, copy `.env.example` to `.env` and edit it — see that file for the two
available settings (`DATABASE_URL`, `APP_TITLE`). `.env` itself is
git-ignored, since real deployments usually set these as actual
environment variables instead of a committed file.

## What I left out, on purpose

- No login, no multiple accounts, no multiple currencies — the PRD's
  non-goals.
- No visual polish beyond making the pending/error states legible.
- No cancelling a card payment (non-goal).
- No deployment config.

## AI tools

I used Claude Code to help write this (FastAPI/SQLAlchemy boilerplate,
the test fixtures, this README). I reviewed every file, and checked the
result by running the app and exercising it manually (`/account`,
`POST /transactions` for a normal payment, an overdraft, a pending→settled
pair, and a duplicate) before writing the automated tests, which all pass
(`pytest`, 4 passed).

## What I'd do next

- Add a test for the HTML form's error message rendering (currently only
  the redirect is tested, not the rendered error text).
- Add Alembic for real schema migrations. Right now the app only calls
  `Base.metadata.create_all()`, which creates tables that don't exist yet
  but can't alter ones that already do — fine while the schema is this
  stable, not something I'd rely on once it starts changing.
- Add an endpoint-level test for `GET /account`'s transaction ordering
  with more than a couple of rows.
