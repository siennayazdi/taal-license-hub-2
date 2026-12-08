# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is
TA'AL License Hub: a mobile-first hub for TA'AL. FastAPI backend plus a React/Vite frontend. **Hard rule from the client: show only real data from TA'AL's live API. No demo, sample or seeded data in the running app.** TA'AL's API has no licenses, seats, customers or billing, so the license-management screens (`frontend/src/pages/` other than Overview/Accounts/Login, and the hub's `/api/orgs/...` routers) are kept but **unrouted by default**: they appear only when the server build sets `VITE_LICENSE_SCREENS=on` (never in the Pages build), until TA'AL provides that data. English, Hebrew and Arabic (RTL). Anything AI-related is out of scope by decision. `docs/limitations.md` lists what is unbuilt and the open questions with the client.

## Commands
`./dev.sh` (repo root) is the one-step local run: it creates the venv, installs packages, requires `backend/.env` with working TA'AL credentials (checked with `app.taal.check`), and runs uvicorn on :8000 plus Vite on :5173 together. Ctrl+C stops both.

Backend (Python 3.12, run from `backend/`):
```bash
python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
uvicorn app.main:app --reload       # http://localhost:8000
python -m pytest -q                 # all tests
python -m pytest -q tests/test_monitoring_taal.py::test_hub_logs_in_once_and_reuses_the_token   # one test
python -m app.taal.check            # verify the live TA'AL connection (counts only)
python -m app.jobs daily            # alerts, automatic renewals, sending alerts, uptime check (see docs/integrations.md)
TEST_DATABASE_URL=postgresql+psycopg://user:pass@host/db python -m pytest -q   # the suite on Postgres
```
Frontend (Node 22, run from `frontend/`): `npm install`, `npm run dev` (http://localhost:5173, proxies `/api` to :8000), `npm run build` (runs `tsc --noEmit` and then the Vite build; plus `npm test` runs the translation tests).

Docker: copy root `.env.example` to `.env`, then `docker compose up` (Postgres + backend + nginx frontend on :8080). See `docs/deployment.md`.

Sign in with a TA'AL editor account. The made-up hub records in `backend/tests/demo_seed.py` are a test fixture only (`AUTH_MODE=local`, set by `conftest.py`), and production refuses `AUTH_MODE=local`.

## Architecture
- **Data.** Everything shown comes from TA'AL (`backend/app/taal/connector.py` → `routers/taal.py` → `pages/Overview.tsx` and `pages/Accounts.tsx`). The hub's own database holds only users created at TA'AL sign-in, plus the dormant license tables. Licenses, seats, workers, billing, alerts and users would live only in the hub's own database (SQLAlchemy models in `backend/app/models.py`; tables are created on startup with `create_all` in development, and by Alembic migrations in production, `backend/migrations`). TA'AL's API has **no** accounts, organizations or licenses. The hub reads it (GET only) for activity: a TA'AL *site* is shown as an "account" (`backend/app/taal/connector.py` → `routers/taal.py` → `frontend/src/pages/Accounts.tsx`).
- **TA'AL connector.** It always calls the live API; there is no sample mode. Auth is either `TAAL_LOGIN_NAME`/`TAAL_LOGIN_PASSWORD` (`POST /editor/login`, token kept in memory, re-login on expiry or 401) or a static `TAAL_API_TOKEN`. `build_accounts` turns `/sites`, `/students` and `/task-performance?dateFilter=lastWeek` into counts and times only. Student PII (names, emails, phones, the `password` field TA'AL returns) is dropped there, and cognitive profiles, evaluation and AI endpoints are deliberately never read. The cache (45 s) is shared across users, and per-user filtering happens after it in the router.
- **TA'AL base URL quirk.** On TA'AL's server, `/api` is only the Swagger page; the routes are at the host root. `connector.base_url()` trims a trailing `/api`. Staging: `https://staging-gfa2eybwcweaerds.westus2-01.azurewebsites.net/api`. The spec is saved in `contracts/taal-backend-openapi.json` (live copy at `<host>/api-json`).
- **Tenancy and roles** (`backend/app/security.py`): `platform_admin` (TA'AL staff, sees every org), `org_admin`, and `job_coach` (view-only). Another org's resources must return **404, not 403** (`check_org_access`). Customers see only TA'AL sites linked to their org through `TaalAccountLink` (staff manage the links in Accounts).
- **Sign-in** (`routers/auth.py`): with `AUTH_MODE=taal` the hub verifies the username and password with `connector.editor_login` (`POST /editor/login`), discards TA'AL's token, and upserts a `User` by `taal_editor_id`. TA'AL role `ADMIN` maps to `platform_admin`. Other editors see the site ids from their login response (`users.taal_site_ids`, refreshed at each sign-in), plus any `TaalAccountLink` sites of their hub org, if they have one. Name, email and role are refreshed from TA'AL on every sign-in. `AUTH_MODE=local` keeps hub passwords, invites and resets (`conftest.py` sets it, and the TA'AL sign-in tests switch to `taal`). In development, columns added after v1 are patched in `main._add_missing_columns`; production uses `python -m app.migrate` (run automatically at start). After changing a model, run `alembic revision --autogenerate` from `backend/` and commit the file (a test fails if models and migrations disagree).
- **Auth**: JWT in an HttpOnly `session` cookie (8 h). The frontend never handles tokens. All calls go same-origin to `/api` (`frontend/src/api.ts`), served in production by nginx or by the backend itself via `FRONTEND_DIST`.
- **Settings** (`backend/app/config.py`) are re-read from the environment on every `get_settings()` call, so tests use `monkeypatch.setenv`. For local runs `backend/.env` is loaded (existing env vars win; `ENV_FILE=""` disables it). The root `.env` is for Docker Compose. With `APP_ENV=production` the app refuses to start on default secrets, an enabled dev header, an incomplete TA'AL config, or `AUTH_MODE` other than `taal`.
- **Tests** (`backend/tests/`): `conftest.py` sets env vars *before* importing the app (in-memory sqlite, local sign-in, no `.env`), then reseeds the database from `tests/demo_seed.py`, fakes `httpx` with a stand-in TA'AL (`fake_taal`, so no test touches the network), and clears the connector cache for every test. Fixtures `admin`/`dana`/`coach`/`noa` are logged-in `TestClient`s. Individual connector tests override the fake by monkeypatching `httpx.get`/`httpx.post`. Security tests assert that tokens, URLs and PII never appear in responses, so keep those passing when touching the connector.
- **Browser-only build** (GitHub Pages, `.github/workflows/pages.yml`): when `VITE_TAAL_API` is set, `api.ts` routes `/api/...` calls to `src/static/taal.ts`, which signs in to TA'AL directly and ports `build_accounts`. Keep it in step with `backend/app/taal/connector.py` when either changes. `PAGES_BASE` sets the Vite base path, and the router switches to `HashRouter`.
- **Frontend**: the session context (`session.tsx`) holds the user and the selected org (staff can switch). All UI strings go through `i18n.tsx` (`t("key")`) with en/he/ar entries, and Hebrew and Arabic need native review (`docs/translations.md`). Pricing rules (tiers, term discounts, 18% VAT) are in `backend/app/pricing.py`.
