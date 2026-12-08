# TA'AL connector

The phone never talks to TA'AL directly. The backend does, so the token stays secret and responses can be cached.
TA'AL's own API description is saved in `contracts/taal-backend-openapi.json` (taal-backend-crud v0.0.60, from the staging Swagger page).

## Configuration
Live data only; there is no sample mode. Needs `TAAL_API_BASE_URL` (https; production is `https://prod-web-app0da5905.azurewebsites.net/api`, staging is `https://staging-gfa2eybwcweaerds.westus2-01.azurewebsites.net/api`) and **either**
  - `TAAL_LOGIN_NAME` + `TAAL_LOGIN_PASSWORD` (recommended): the hub signs in with `POST /editor/login`, keeps the token in memory, and signs in again before it expires or if TA'AL answers 401; or
  - `TAAL_API_TOKEN`: a ready-made token. Khalid confirmed these tokens come from the editor login and **expire** (date unknown), so this is only for quick tests.

  Put these in `.env` on the server only. Never in git, chat or email.

## Base URL: routes are at the host root
TA'AL's server is NestJS: `/api` serves only the Swagger page (and `/api-json` the spec); the real routes are at the root (`/sites`, `/editor/login`, ...). People are given the `/api` address, so `connector.base_url()` trims a trailing `/api`. Either form works in `TAAL_API_BASE_URL`.

## Local live run
Copy `backend/.env.example` to `backend/.env` (git-ignored, not copied into the Docker image), fill in the editor login, then:
- `python -m app.taal.check` prints counts per site (no names) to confirm the connection;
- `uvicorn app.main:app --reload` and open Accounts in the dashboard.

## What TA'AL's API actually has
Sites, students (the workers), coaches, editors, routes, stations, tasks, packs, loops, notifications, task-performance, evaluation events, cognitive profiles, and AI endpoints. **It has no accounts, organizations or licenses.** License and seat data therefore lives only in this hub.

## How the hub uses it (read-only, GET only)
- A TA'AL **site** is shown as an "account" on the mobile dashboard.
- Calls: `GET /sites`, `GET /students`, `GET /task-performance?dateFilter=lastWeek`.
- Per site we show: number of workers (students on the site), how many were active in the last 14 days (sign-in or a completed task), tasks completed this week, average task time, last activity, and up to 10 recent "a worker completed a task" lines.
- We keep counts and times only. Worker names, emails, phones, passwords, pictures, descriptions and anything else are dropped immediately. **We deliberately do not read cognitive profiles, task requirements, evaluation events or AI endpoints**: they describe individual people's abilities and are not needed for license management.
- Each person signs in with their own TA'AL editor account. `ADMIN` editors see every site; other editors see the sites TA'AL assigns them (`user.sites` from the login response).
- 45 second shared cache; errors shown to users are generic (a rejected token says it "may have expired"). The token and URL never appear.

## What Khalid confirmed (Nov 29)
- The token comes from the editor login and expires; he did not know when.
- `GET /sites` and `GET /students` return only what the logged-in user may see; an admin sees everything. The hub still filters by linked site, so customers only see their own.
- Which sites belong to which customer: Ilana knows. Staff can link sites to a customer in the hub (Accounts → Linked accounts) whenever that is known; nothing is blocked on it.
- His `/students` example matches what the connector reads (`siteIds`, `lastLoginAt`, and so on).

## Security notes for TA'AL
- **`GET /students` and the students embedded in `GET /sites` include a `password` field.** The hub throws it away, but TA'AL should stop returning it to any client.
- Staging editor logins were shared by email. Rotate them, and use a dedicated read-only editor account for the hub, with its own strong password, and keep it only in `.env`.
- The hub only ever sends GET requests (plus the login request). Its account should not be able to change anything.

## Live staging shapes (checked Dec 1 2026)
- `POST /editor/login` → 201 `{token, user}`.
- `GET /sites` (~6 s, hence the 20 s timeout) → list; each site embeds `students[]` objects (**including `password`**), plus tasks, routes, etc.
- `GET /students` → list with `sites[]` objects and `lastLoginAt`; there is **no `siteIds`** field.
- `GET /task-performance?dateFilter=lastWeek` → an object keyed `"0"`, `"1"`, … rather than a list; rows have `siteId`, `studentId`, `startTime`, `endTime`.
- `build_accounts` links workers to sites from both directions and reads only ids and `lastLoginAt`.

## Still open
1. Whether TA'AL can later send SOS events and activity to the hub's integration endpoints (`docs/integration-guide.md`), since the hub has no live view of SOS today.
