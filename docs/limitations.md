# Limitations, assumptions and open questions

## Not built / not real yet
- **License management screens are switched off.** TA'AL's API has no licenses, seats, customers, invoices or billing, and the hub shows only live TA'AL data, so portfolio, purchase, renewal, utilization, billing, seats, audit, alerts and users are not routed unless the server version is built with `VITE_LICENSE_SCREENS=on` (see `docs/deployment.md`). Ask Khalid where license records live.
- SSO and TA'AL write actions. Bank-account (ACH) entry on the web page. Nothing AI-related, by decision.
- Sample events exist only in the test suite (`backend/tests/demo_seed.py`) and are labelled "[sample]"; the running app never loads them.

## Built, but needs your accounts or a person before it is "real"
The code below is written and tested (135 backend tests on SQLite and on Postgres 16, plus frontend tests), but it sits behind the license screens, which are off by default, so it only matters once those are turned on. Each item needs something only the client can supply. Setup steps: `docs/integrations.md`. The full list of who does what: `docs/go-live.md`.
- **Card and bank payments.** Real Stripe code (customers, saved methods, charges, signed webhooks for slow bank debits). Tested against a recorded copy of Stripe's protocol, never against Stripe itself. Needs a Stripe account and keys. The web form collects cards only; bank debits need Stripe's bank-account form added (the server already accepts bank methods).
- **Email, SMS and WhatsApp.** Email through any SMTP server; SMS and WhatsApp through Twilio. Tested with fakes only. WhatsApp messages outside a worker's 24-hour chat window need templates approved by WhatsApp. Until configured, every alert is logged as "skipped" in the delivery log.
- **Automatic renewal.** Runs from `python -m app.jobs daily` (or the `jobs` container in `docker-compose.yml`); it must be scheduled.
- **Uptime.** Real checks are stored and the Service Level screen shows the real percentage with the number of checks. Needs `UPTIME_TARGETS` and the job running; until then it says "Not monitored yet".
- **SOC 2.** A 20-item checklist with owners and evidence links. It tracks progress only; only an independent auditor can issue a SOC 2 report, and the app never says "certified".
- **Assistance report ("ADA") wording.** Prints "DRAFT WORDING" until `ADA_WORDING_REVIEWED_BY` and `ADA_WORDING_REVIEWED_ON` are set. A lawyer has to approve the text; the approved text can be supplied as a file (`ADA_WORDING_FILE`).
- **VAT certificates.** Real upload (PDF, PNG, JPG; 5 MB; checked by content) into `UPLOAD_DIR`, which must be backed up. Staff still confirm the exemption by hand.
- **Hebrew and Arabic in PDFs.** Embedded font, Arabic letter joining, right-to-left order. Checked by eye on a sample page; a native speaker should check a real invoice.
- **Database.** Alembic migrations (`backend/migrations`); the full suite passes on Postgres 16. In production the app applies migrations on start. They build a brand-new database. A database created earlier by `create_all` is refused at start-up with a clear message; run `python -m app.migrate adopt` once (it checks the tables match the models before taking over, and changes nothing if they do not).

## Assumptions
- All TA'AL data shown is live; there is no sample data. The connector uses TA'AL's real API (sites, students, task-performance). It was first tested against staging (61 sites, 242 students on Dec 1 2026) with a personal editor login, and the GitHub Pages site now reads TA'AL's production API (switched Dec 3 2026). The server version still needs a dedicated read-only service account.
- TA'AL has no license or account data, so licenses, seats and billing live only in this hub, and a TA'AL "site" stands in for an account on the mobile dashboard.
- Prices follow the brief: $10/user/month; setup fee by tier; 2-year 5% and 3-year 10% discount; 18% VAT for Israeli organizations unless exempt. Add-on prices were not given, so add-ons are listed but not charged.
- Tier by seat count: Franchise 1–5 ($1,000), SME 6–15 ($1,500), Municipal 16–50 ($10,000), Enterprise 51–250+ ($30,000). Configurable in `backend/app/pricing.py`.

## Conflicts to settle with Ilana
1. The sample contracts in the brief (50 and 100 seats) do not fit the tier ranges above.
2. Her later answer on tiers differs from the brief. We used the brief.
3. Contract expiry dates in the brief (only used in test fixtures; confirm they are real).
4. Add-on prices.
