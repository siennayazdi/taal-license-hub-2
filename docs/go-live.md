# Go-live checklist

The code is finished and tested. What remains needs an account, a decision or a person that only the client or the team can supply. Tick these off in order.

## A. Decisions and answers (Ilana, Khalid)
- [ ] **Where do license records live?** TA'AL's API has no licenses, seats, customers or billing. Until Khalid answers, the license screens stay off. (Ask Khalid.)
- [ ] **Tiers.** The brief's sample contracts (50 and 100 seats) do not fit the tier ranges (1–5, 6–15, 16–50, 51–250+), and Ilana's later answer differs from the brief. We used the brief. Confirm or correct `backend/app/pricing.py`. (Ask Ilana.)
- [ ] **Add-on prices.** Not given, so add-ons are listed but not charged. (Ask Ilana.)
- [ ] **Contract expiry dates** from the brief: confirm they are real and still in the future. (Ask Ilana.)

## B. Accounts to create (client)
- [ ] **TA'AL read-only service account** for the hub (the server version currently needs one; do not use a person's login). Set `TAAL_API_BASE_URL`, `TAAL_LOGIN_NAME`, `TAAL_LOGIN_PASSWORD`. Ask Khalid to rotate the staging password that was shared earlier.
- [ ] **Stripe** account: `STRIPE_SECRET_KEY`, `STRIPE_PUBLISHABLE_KEY`, `STRIPE_WEBHOOK_SECRET`; add the webhook `https://<your host>/api/webhooks/stripe`. Test with Stripe's test keys before live keys.
- [ ] **Email (SMTP):** `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`.
- [ ] **Twilio** for SMS and WhatsApp: `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_SMS_FROM`, `TWILIO_WHATSAPP_FROM`. WhatsApp messages outside a worker's 24-hour chat window need templates approved by WhatsApp.
- [ ] **A server with HTTPS** to run `docker compose up --build -d` (see `deployment.md`), and a place to back up the database and the `uploads` volume.

## C. People who have to review
- [ ] **A lawyer** approves the ADA / assistance report wording, then set `ADA_WORDING_REVIEWED_BY` and `ADA_WORDING_REVIEWED_ON` (optionally `ADA_WORDING_FILE` with the approved text). Until both are set the report prints "DRAFT WORDING".
- [ ] **A native Hebrew speaker and a native Arabic speaker** read every screen and one real invoice PDF in their language (`translations.md`).
- [ ] **SOC 2:** someone owns each of the 20 checklist items and adds evidence links. The app tracks progress only; only an independent auditor issues a SOC 2 report.

## D. Settings and switches (the team)
- [ ] `UPTIME_TARGETS`: the addresses to check. Until set, the screen says "Not monitored yet".
- [ ] The daily job runs (the `jobs` container in `docker-compose.yml` does this for you; otherwise schedule `python -m app.jobs daily`).
- [ ] Fresh database: the app builds it on first start. A database made earlier by `create_all`: back it up, then run `python -m app.migrate adopt` once.
- [ ] Switch the license screens on: `LICENSE_SCREENS=on docker compose up --build -d`.
- [ ] Optional: bank-account (ACH) entry needs Stripe's bank form added to the web page; the server already accepts bank methods.

## E. Not built (by decision or not requested)
Single sign-on, write actions back to TA'AL, and anything AI-related.
