# Switching on payments, alerts, renewals, uptime, SOC 2, VAT files and migrations

Everything below is configured with environment variables (see `.env.example`). Never put real secrets in the repo.

## 1. Card payments (Stripe)
1. Create a Stripe account. Copy the **secret key** (`sk_...`) and **publishable key** (`pk_...`).
2. In Stripe, add a webhook endpoint `https://YOUR-DOMAIN/api/webhooks/stripe` for the events `payment_intent.succeeded` and `payment_intent.payment_failed`. Copy its signing secret (`whsec_...`).
3. Set `PAYMENTS_PROVIDER=stripe`, `STRIPE_SECRET_KEY`, `STRIPE_PUBLISHABLE_KEY`, `STRIPE_WEBHOOK_SECRET`.
4. If you put a Content-Security-Policy in front of the site, allow `js.stripe.com` (script and frame) and `api.stripe.com` (connect).

How it works: the browser sends the card straight to Stripe and gets a token (`pm_...`). Our server attaches it to the customer and stores only Stripe's id, the brand and the last four digits. Charges use an idempotency key, so a retried request cannot charge twice. Bank debits settle in days; the webhook then marks the invoice paid or reopens it. Production refuses to start with `PAYMENTS_PROVIDER=fake`.

`PAYMENTS_PROVIDER=fake` never moves money and is for demos and tests. Tokens ending in `_decline` are declined.

## 2. Email, SMS and WhatsApp
- Email: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`. Also set `APP_BASE_URL` (for example `https://hub.example.com`) so invite and reset emails carry a working link.
- SMS and WhatsApp: `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_SMS_FROM`, `TWILIO_WHATSAPP_FROM`. WhatsApp needs a WhatsApp-enabled Twilio sender and approved message templates for messages outside a 24-hour window.
- Who is told: email goes to the billing contact and the organization's admins. SMS and WhatsApp go to the SOS contacts who have those channels switched on (Alerts screen). SOS presses go to every channel each contact chose, immediately.
- Every attempt (sent, failed, skipped) is on the Alerts screen under "Delivery log". A service that is down never breaks the request that triggered it.

## 3. Scheduled jobs (alerts, automatic renewal, uptime)
Run on a schedule:
- `python -m app.jobs daily` once a day: creates alerts, runs automatic renewals, sends alerts, does an uptime check.
- `python -m app.jobs uptime` every 5 minutes (optional; `loop` does both).
The `jobs` service in `docker-compose.yml` runs `python -m app.jobs loop`.

**Automatic renewal rules.** For organizations with automatic renewal on, a license is renewed when it is within `AUTO_RENEW_DAYS_BEFORE` days of expiry (default 7), or expired less than 30 days ago. Same seats and term. If a chargeable payment method is saved, the charge must succeed first; if it fails, nothing is renewed and the customer is told (one notice a day). With no saved method, the license is renewed and an invoice is issued.

## 4. Uptime and SOC 2
- `UPTIME_TARGETS` = comma-separated URLs to check, for example `https://hub.example.com/health`.
- The percentage on the Service Level screen is successful checks / all checks over 30 days, shown with the number of checks.
- SOC 2 checklist: TA'AL staff open it at `/api/soc2/controls` and update each control (status, owner, evidence link). "Verified" needs an evidence link. The screen can say "In progress" but never "certified".

## 5. ADA report wording
Give the text to the client's lawyer. When approved, set `ADA_WORDING_REVIEWED_BY`, `ADA_WORDING_REVIEWED_ON` (both required) and, to replace the built-in paragraphs, `ADA_WORDING_FILE` pointing to a UTF-8 text file with the approved text. Until both are set, the report and the Audit screen show a draft notice.

## 6. VAT certificate files
`UPLOAD_DIR` (default `./uploads`) holds the files; mount a persistent, backed-up volume there. `MAX_UPLOAD_BYTES` defaults to 5 MB. Files are accepted by content (PDF, PNG, JPG), stored under random names, and only the organization's own people and TA'AL staff can download them.

## 7. Database migrations
- New database: `python -m app.migrate` (production does this automatically when the app starts).
- After changing a model: `cd backend && alembic revision --autogenerate -m "what changed"`, read the file it creates, commit it.
- Run the whole test suite on Postgres: `TEST_DATABASE_URL=postgresql+psycopg://user:pass@host/db pytest`.
