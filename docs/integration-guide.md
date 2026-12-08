# Integration guide (for TA'AL's developers)

These endpoints let TA'AL's worker app report to the hub. Send the header `X-Integration-Key: <INTEGRATION_API_KEY>` (server-to-server only; never ship the key in a mobile app). Identify the worker with `worker_id` or `device_id`.

## GET /api/integration/entitlement?worker_id=1
Does this worker have a seat?
```json
{"has_active_seat": true, "read_only": false, "license_status": "active", "contract_key": "TLV-ENT-001", "expiry_date": "2027-03-31"}
```
No seat: `{"has_active_seat": false, "read_only": false, "reason": "no_seat"}`. An expired license returns `has_active_seat: false, read_only: true`.

## POST /api/integration/activity
`{"worker_id": 1, "kind": "login"}` or `"kind": "step_completed"`. Feeds utilization and the idle seat detector (default idle = 14 days).

## POST /api/integration/ada-event
`{"worker_id": 1, "kind": "step_guidance", "detail": "..."}`. Kinds used by the UI: `step_guidance`, `ai_pacing`, `whatsapp_sos`. A `whatsapp_sos` event is recorded, shown as a notification, and **sent right away** by email, SMS and WhatsApp to each SOS contact on the channels they chose (when those services are set up; see `docs/integrations.md`). The reply includes counts: `{"ok": true, "sos": {"email": 1, "sms": 1, "whatsapp": 1, "failed": 0, "skipped": 0}}`.

## Daily job
`POST /api/jobs/daily-checks` (platform admin) evaluates capacity, idle and expiry alerts and creates de-duplicated notifications. Better: run `python -m app.jobs daily` once a day (it also does automatic renewals, sends the alerts by email/SMS/WhatsApp and runs an uptime check), or use the `jobs` service in `docker-compose.yml`. `POST /api/jobs/run-all` does the same on demand.

Full request and response shapes: `contracts/openapi.json`.
