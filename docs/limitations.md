# Limitations, assumptions and open questions

## Not built / not real yet
- **License management screens are switched off.** TA'AL's API has no licenses, seats, customers, invoices or billing, and the hub shows only live TA'AL data, so portfolio, purchase, renewal, utilization, billing, seats, audit, alerts and users are not routed. Ask Khalid where license records live.
- Real email, SMS, WhatsApp. Alerts and SOS are recorded in the app only; invite links print to the server log.
- Payments. Only a label and last 4 digits are stored. "Pay by invoice" and purchase orders work; cards and ACH are not charged.
- Automatic renewal. The `auto_renew` setting is saved but nothing renews on its own.
- Database migrations (Alembic) and a Postgres test run.
- SSO, TA'AL write actions, VAT certificate file upload (reference name only).
- Hebrew/Arabic text inside PDFs; native review of translations.
- Uptime monitoring and SOC 2. The Service Level screen says "not monitored" and "not started" on purpose.
- The assistance event trail ("ADA") wording has not been reviewed by a lawyer. Seed events are labelled sample data.

## Assumptions
- Fresh build from scratch (the team's existing repo could not be accessed).
- All TA'AL data shown is live; there is no sample data. The connector uses TA'AL's real API (sites, students, task-performance). It was first tested against staging (61 sites, 242 students on Dec 1 2026) with a personal editor login, and the GitHub Pages site now reads TA'AL's production API (switched Dec 3 2026). The server version still needs a dedicated read-only service account.
- TA'AL has no license or account data, so licenses, seats and billing live only in this hub, and a TA'AL "site" stands in for an account on the mobile dashboard.
- Prices follow the brief: $10/user/month; setup fee by tier; 2-year 5% and 3-year 10% discount; 18% VAT for Israeli organizations unless exempt. Add-on prices were not given, so add-ons are listed but not charged.
- Tier by seat count: Franchise 1–5 ($1,000), SME 6–15 ($1,500), Municipal 16–50 ($10,000), Enterprise 51–250+ ($30,000). Configurable in `backend/app/pricing.py`.

## Conflicts to settle with Ilana
1. The sample contracts in the brief (50 and 100 seats) do not fit the tier ranges above.
2. Her later answer on tiers differs from the brief. We used the brief.
3. Contract expiry dates in the brief; the demo uses them only if still in the future.
4. Add-on prices.
