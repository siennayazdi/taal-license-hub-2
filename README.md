# TA'AL License Hub

A mobile-first hub for TA'AL. **Everything it shows comes live from TA'AL's API; there is no demo or sample data.**

Built by a TAMID team for TA'AL (client contact: Ilana Mushkin). Read `docs/limitations.md` for what is not built yet.

## What is in it
| Screen | Where | Data (all live from TA'AL) |
|---|---|---|
| Overview | `/` | Totals across your sites: sites, workers, active workers (14 days), tasks (7 days), most active sites |
| Sites | `/accounts` | Each TA'AL site: workers, active workers, tasks this week, average task time, recent activity |

**License screens are switched off by default.** The code for portfolio, purchase, renewal, utilization, billing, seats, audit, alerts and users (`frontend/src/pages/`, hub API under `/api/orgs/...`) is still in the repo but not shown: TA'AL's API (v0.0.60) has no licenses, seats, customers or billing, and the hub will not show made-up records. They also keep their records in the hub's own database, so they need the server version (`./dev.sh` or Docker, see `docs/deployment.md`); the browser-only GitHub Pages site cannot run them. They come back once TA'AL provides that data and hosts the server version. To turn them on in the server version, build the frontend with `VITE_LICENSE_SCREENS=on` (for example `VITE_LICENSE_SCREENS=on ./dev.sh`, or `LICENSE_SCREENS=on docker compose up --build`). The GitHub Pages build never shows them.

Languages: English, Hebrew, Arabic (right-to-left). Hebrew and Arabic are first drafts and **need a native speaker's review** (`docs/translations.md`).

Out of scope by decision: anything AI-related.

## Run it locally
Needs Python 3.12+ and Node 20+. From the repo root:

```bash
./dev.sh            # sets everything up on first run, then starts both servers
```

First copy `backend/.env.example` to `backend/.env` and fill in `TAAL_LOGIN_NAME` and `TAAL_LOGIN_PASSWORD` (a TA'AL editor account). `./dev.sh` refuses to start without a working TA'AL connection.

Open http://localhost:5173 and sign in with your TA'AL editor account. Ctrl+C stops everything.

<details><summary>What dev.sh does (to run the pieces by hand)</summary>

```bash
cd backend && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload      # API on :8000
cd frontend && npm install && npm run dev   # pages on :5173, forwards /api to :8000
```
</details>

## Cloud version (GitHub Pages)
https://siennayazdi.github.io/taal-license-hub-2/ is rebuilt by `.github/workflows/pages.yml` on every push to `main`, after the tests pass. GitHub Pages cannot run the Python backend, so this build (`VITE_TAAL_API` set) runs **in the browser only**: it signs in to TA'AL directly with each person's own editor account, keeps their TA'AL token in the tab's sessionStorage, and computes the same counts as the backend (`frontend/src/static/taal.ts`). TA'AL's API allows this (`Access-Control-Allow-Origin: *`). It points at TA'AL's production API (`https://prod-web-app0da5905.azurewebsites.net/api`) unless the repository variable `TAAL_API_URL` is set. The backend version (`./dev.sh`, Docker) remains the production architecture: it keeps TA'AL tokens and worker records off people's devices.

## Signing in
People sign in with their **TA'AL editor username and password**. The hub checks them live against TA'AL (`POST /editor/login`) and never stores the password or TA'AL's token.
- TA'AL editors with role `ADMIN` become hub platform admins: they see every site.
- Other editors see the sites TA'AL assigns them (refreshed at every sign-in).
- Passwords are reset in TA'AL, not in the hub.

## Tests
```bash
cd backend && python -m pytest -q     # 134 tests
cd frontend && npm run build          # typecheck + production build
```

## Docs
- `docs/deployment.md` – Docker, secrets, first admin, what production refuses to do
- `docs/taal-connector.md` – how it talks to TA'AL's API, and what we still need from Khalid
- `docs/integration-guide.md` – hooks TA'AL's app calls (entitlement, activity, events)
- `docs/translations.md` – Hebrew / Arabic status
- `docs/integrations.md` – switching on payments, email/SMS/WhatsApp, renewals, uptime, SOC 2, VAT files, migrations
- `docs/limitations.md` – what is not built, assumptions, and conflicts in the brief
- `contracts/openapi.json` – full API description

## Security in one paragraph
Sessions use an HttpOnly cookie. Customers can only see their own organization (other orgs return 404). Passwords need 10+ characters and are hashed; invite and reset links are single-use, hashed in the database and expire. The 6th wrong login in 15 minutes is blocked. Card numbers are never stored, only a label and last 4 digits. The TA'AL API token stays on the server and is never sent to a phone or written in an error. In production the app refuses to start with default secrets.
