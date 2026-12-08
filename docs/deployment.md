# Deployment

## Docker (recommended)
```bash
cp .env.example .env     # fill in POSTGRES_PASSWORD, JWT_SECRET, INTEGRATION_API_KEY and the TA'AL settings
docker compose up --build -d
```
Open http://localhost:8080 and sign in with a TA'AL editor account. TA'AL `ADMIN` editors are the hub's admins; there are no separate hub passwords.

Put it behind HTTPS (a load balancer or reverse proxy). Cookies are `Secure` in production, so sign-in will not work over plain http.

## Secrets
- Generate with `python -c "import secrets;print(secrets.token_urlsafe(48))"`.
- `.env` is git-ignored. **Never commit it and never paste the TA'AL token or any password into GitHub, chat or docs.**
- If a password was shared in a chat or email (the staging password was), ask Khalid to rotate it.

## What production refuses
With `APP_ENV=production` the app will not start if: the dev header login is on, `JWT_SECRET` is the default or under 32 characters, the integration key is the default, TA'AL's URL and service login are missing, or `AUTH_MODE` is not `taal`. There is no demo data to load.

## Database
SQLite is used in development and tests. The compose file uses Postgres 16 with a named volume. In production the app applies Alembic migrations (`backend/migrations`) when it starts; in development it creates tables directly (`create_all`). The whole test suite passes on Postgres 16 (`TEST_DATABASE_URL=postgresql+psycopg://... python -m pytest`). The migrations build a brand-new database. If the app finds tables but no migration history (a database made earlier by `create_all`), production refuses to start with a clear message: back it up, then run `python -m app.migrate adopt` once. It checks the tables match the models and only then takes over. Back up the database before every upgrade.

## Without Docker
Needs Node 22+. Run `npm run build` in `frontend`, then start the backend with `FRONTEND_DIST=/path/to/frontend/dist`; it serves the site and the API from one port.

## Not wired up
Nothing is hard-wired any more, but the outside services need the client's accounts: Stripe, an SMTP server, Twilio, and a lawyer's approval of the report wording. See `docs/integrations.md`.

## Turning on the license screens

The portfolio, purchase, seats, utilization, billing, renewal, audit, alerts and users screens are off by default (TA'AL's API has no license data yet, and the hub shows only real data). They need the hub database, so they only work in the server version, never in the GitHub Pages build.

- Docker: `LICENSE_SCREENS=on docker compose up --build`
- Local: `VITE_LICENSE_SCREENS=on ./dev.sh`

When on, the menu gains nine entries and the routes `/portfolio`, `/purchase`, `/seats`, `/utilization`, `/billing`, `/renewal`, `/audit`, `/alerts` and `/users` exist. Turn it off again by rebuilding without the setting.
