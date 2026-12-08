# TA'AL License Hub

A mobile-first hub for TA'AL: a live dashboard of TA'AL sites and workers, plus a complete SaaS license-management system (portfolio, purchasing, seats, billing, renewals, alerts, audit) that can be switched on once TA'AL supplies license data.

Built by a TAMID team for TA'AL (client contact: Ilana Mushkin). **Everything the app shows comes from TA'AL's live API. There is no demo or sample data.**

## Status at a glance
| Area | State |
|---|---|
| Live dashboard (Overview, Sites) | **Live** on https://siennayazdi.github.io/taal-license-hub-2/ (reads TA'AL's production API) |
| Server version (Docker / `./dev.sh`) | **Built and tested**; needs a host, HTTPS and a TA'AL service account |
| License screens (portfolio, purchase, seats, utilization, billing, renewal, audit, alerts, users) | **Built, tested, switched off by default** until TA'AL says where license records live |
| Payments (Stripe), email, SMS, WhatsApp | **Built**; need the client's accounts (`docs/integrations.md`) |
| Auto-renewal, uptime checks, SOC 2 tracker, VAT certificate upload, Hebrew/Arabic PDFs | **Built and tested**; some need a schedule or a person (`docs/go-live.md`) |
| Languages | English complete; Hebrew and Arabic complete as first drafts, **need a native speaker's review** |

**What is left, and who has to do it, is in [`docs/go-live.md`](docs/go-live.md).**

## What is in it
| Screen | Route | Data |
|---|---|---|
| Overview | `/` | Totals across your sites: sites, workers, active workers (14 days), tasks (7 days), most active sites |
| Sites | `/accounts`, `/accounts/:id` | Each TA'AL site: workers, active workers, tasks this week, average task time, recent activity |
| License Portfolio, Purchasing Wizard, Seat Allocation, Live Utilization, Billing & POs, Renewal Hub, ADA Audit Log, Alert Settings, Users | `/portfolio` `/purchase` `/seats` `/utilization` `/billing` `/renewal` `/audit` `/alerts` `/users` | The hub's own database. **Off by default.** |

### Turning the license screens on
TA'AL's API (v0.0.60) has no licenses, seats, customers or billing, and the hub will not show made-up records, so these screens are hidden. They keep their records in the hub's database, so they only work in the server version, never in the browser-only GitHub Pages site.

```bash
VITE_LICENSE_SCREENS=on ./dev.sh                 # local
LICENSE_SCREENS=on docker compose up --build     # Docker
```
The menu then gains nine entries. Rebuild without the setting to hide them again.

## Run it locally
Needs Python 3.12+ and Node 22+.

```bash
cp backend/.env.example backend/.env   # fill in TAAL_LOGIN_NAME and TAAL_LOGIN_PASSWORD (a TA'AL editor account)
./dev.sh                               # sets everything up on first run, then starts both servers
```
Open http://localhost:5173 and sign in with your TA'AL editor account. Ctrl+C stops everything. `./dev.sh` refuses to start without a working TA'AL connection.

<details><summary>Running the pieces by hand</summary>

```bash
cd backend && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload                 # API on :8000
cd frontend && npm install && npm run dev     # pages on :5173, forwards /api to :8000
```
</details>

## Production (Docker)
```bash
cp .env.example .env          # secrets, TA'AL service account, and any outside services you have
docker compose up --build -d  # frontend :8080, backend, Postgres 16, daily jobs, uploads volume
```
Put it behind HTTPS. Full steps, what production refuses to start without, backups and the first admin: [`docs/deployment.md`](docs/deployment.md).

## Cloud version (GitHub Pages)
https://siennayazdi.github.io/taal-license-hub-2/ is rebuilt by `.github/workflows/pages.yml` on every push to `main`, after the tests pass. Pages cannot run the Python backend, so this build (`VITE_TAAL_API` set) runs in the browser only: each person signs in to TA'AL with their own editor account, the TA'AL token stays in that tab's sessionStorage, and the same counts are computed in the browser (`frontend/src/static/taal.ts`). It points at TA'AL's production API unless the repository variable `TAAL_API_URL` is set. The server version remains the production architecture because it keeps TA'AL tokens and worker records off people's devices.

## Signing in
People sign in with their **TA'AL editor username and password**. The hub checks them live against TA'AL (`POST /editor/login`) and never stores the password or TA'AL's token.
- TA'AL editors with role `ADMIN` become hub platform admins and see every site.
- Other editors see the sites TA'AL assigns them (refreshed at every sign-in).
- Passwords are reset in TA'AL, not in the hub.

## What the back end can do (when the license screens are on)
- **Pricing:** $10/user/month, setup fee by tier (Franchise 1–5, SME 6–15, Municipal 16–50, Enterprise 51–250+), 2-year 5% and 3-year 10% discount, 18% VAT for Israeli organizations unless exempt (`backend/app/pricing.py`).
- **Payments:** invoice, purchase order or card. Card numbers go from the browser to Stripe; the server only sees a token. Signed Stripe webhooks settle slow bank debits.
- **Renewals:** a daily job renews licenses automatically (charging the saved card, or issuing an invoice if none).
- **Alerts:** email, SMS and WhatsApp, with a delivery log. SOS button presses are routed to on-call job coaches.
- **Compliance:** uptime percentage from real checks, a SOC 2 progress checklist (never claims certification), a lawyer-approval gate on the ADA report wording, VAT exemption certificate uploads.
- **PDFs:** invoices and the ADA report in English, Hebrew and Arabic.
- **Integration hooks** for TA'AL's app (entitlement, activity, events): `docs/integration-guide.md`.

## Tests and checks
```bash
cd backend && python -m pytest -q                       # 135 tests (SQLite)
TEST_DATABASE_URL=postgresql+psycopg://user:pw@host/db python -m pytest -q   # same suite on Postgres
cd frontend && npm run build && npm test                # typecheck, build, translation tests
```
GitHub runs all of this on every pull request (`.github/workflows/ci.yml`: SQLite, Postgres 16, frontend in all three build modes, and a security audit of shipped dependencies) and again before every deploy.

## Docs
- [`docs/go-live.md`](docs/go-live.md): **what still has to happen before this is fully live, and who does it**
- `docs/deployment.md`: Docker, secrets, migrations, backups, first admin
- `docs/integrations.md`: switching on payments, email/SMS/WhatsApp, renewals, uptime, SOC 2, VAT files
- `docs/taal-connector.md`: how it talks to TA'AL's API, and what we still need from Khalid
- `docs/integration-guide.md`: hooks TA'AL's app calls
- `docs/translations.md`: Hebrew / Arabic status
- `docs/limitations.md`: what is not built, assumptions, and open questions with the client
- `contracts/openapi.json`: full API description

## Security in one paragraph
Sessions use an HttpOnly cookie. Customers can only see their own organization (other organizations return 404). Passwords need 10+ characters and are hashed; invite and reset links are single-use, hashed in the database and expire. The 6th wrong login in 15 minutes is blocked. Card numbers are never stored or seen by the server. Uploaded files are checked by content and stored under random names. The TA'AL token stays on the server and is never sent to a phone or written in an error. In production the app refuses to start with default secrets, with the fake payment provider, or on a database it did not build by migration. Anything AI-related is out of scope by decision.
