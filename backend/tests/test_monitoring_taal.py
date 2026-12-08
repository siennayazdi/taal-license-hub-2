import json
from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy import select

from app.models import License, Notification
from app.services import run_daily_checks
from app.taal import connector

KEY = {"X-Integration-Key": "dev-integration-key"}


# ---- Screen 5: billing ----

def test_billing_overview_and_update(dana):
    b = dana.get("/api/orgs/1/billing").json()
    assert b["payment_methods"][0]["last4"] == "4242" and b["vat_rate"] == 0.18
    assert dana.patch("/api/orgs/1/billing", json={"auto_renew": True, "billing_contact_name": "Finance"}).status_code == 200
    again = dana.get("/api/orgs/1/billing").json()
    assert again["auto_renew"] is True and again["billing_contact_name"] == "Finance"


def test_full_card_numbers_are_never_accepted(dana):
    bad = dana.post("/api/orgs/1/payment-methods", json={"kind": "card", "label": "x", "last4": "4242424242424242"})
    assert bad.status_code == 422
    ok = dana.post("/api/orgs/1/payment-methods", json={"kind": "ach", "label": "Bank", "last4": "0099"})
    assert ok.status_code == 201 and "number" not in json.dumps(ok.json()).lower()


def test_only_staff_can_confirm_vat_exemption(dana, admin):
    assert dana.patch("/api/orgs/1/billing", json={"vat_exempt": True}).status_code == 403
    assert admin.patch("/api/orgs/1/billing", json={"vat_exempt": True}).status_code == 200
    assert dana.get("/api/orgs/1/quote", params={"seats": 10}).json()["vat"] == 0


def test_invoice_pdf_is_private_to_the_org(dana, noa):
    inv = dana.get("/api/orgs/1/invoices").json()[0]
    assert dana.get(f"/api/invoices/{inv['id']}/pdf").status_code == 200
    assert noa.get(f"/api/invoices/{inv['id']}/pdf").status_code == 404


def test_seeded_po_is_listed(dana):
    pos = dana.get("/api/orgs/1/purchase-orders").json()
    assert pos[0]["po_number"] == "PO-SDEROT-2026" and pos[0]["status"] == "approved"


# ---- Screen 7: audit log and SLA ----

def test_ada_events_and_report(dana):
    events = dana.get("/api/orgs/1/ada-events").json()
    assert events and all(e["sample"] for e in events)  # seeded events are labeled as sample data
    pdf = dana.get("/api/orgs/1/ada-report.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    from pypdf import PdfReader
    import io
    text = " ".join(page.extract_text() for page in PdfReader(io.BytesIO(pdf.content)).pages)
    assert "SAMPLE DATA" in text


def test_sla_makes_no_uptime_or_soc2_claim_before_anything_is_set_up(dana):
    sla = dana.get("/api/orgs/1/sla").json()
    assert sla["uptime_monitored"] is False and sla["uptime_pct"] is None and sla["soc2"] == "not started"


# ---- Screen 8: alerts ----

def test_default_rules_match_the_brief(dana):
    rules = dana.get("/api/orgs/1/alert-rules").json()["rules"]
    got = sorted((r["kind"], r["threshold"]) for r in rules)
    assert got == sorted([("capacity", 90), ("idle", 14), ("expiry", 60), ("expiry", 30), ("expiry", 7)])


def test_rules_can_be_changed_and_validated(dana):
    rules = dana.get("/api/orgs/1/alert-rules").json()["rules"]
    cap = next(r for r in rules if r["kind"] == "capacity")
    out = dana.put("/api/orgs/1/alert-rules", json={"rules": [{"id": cap["id"], "threshold": 80, "sms": True}]}).json()
    changed = next(r for r in out["rules"] if r["id"] == cap["id"])
    assert changed["threshold"] == 80 and changed["sms"] is True
    assert dana.put("/api/orgs/1/alert-rules", json={"rules": [{"id": cap["id"], "threshold": 150}]}).status_code == 422


def test_cannot_edit_another_orgs_rules(noa, dana):
    rule_id = dana.get("/api/orgs/1/alert-rules").json()["rules"][0]["id"]
    assert noa.put("/api/orgs/2/alert-rules", json={"rules": [{"id": rule_id, "enabled": False}]}).status_code == 404


def test_daily_checks_create_deduplicated_notifications(admin, dana, db):
    created = admin.post("/api/jobs/daily-checks").json()["created"]
    assert created == 0  # the seed already ran the checks once
    notes = dana.get("/api/orgs/1/notifications").json()
    kinds = {n["kind"] for n in notes}
    assert {"idle", "expiry"} <= kinds and "capacity" not in kinds  # 218 of 250 is 87%, under the 90% rule
    before = len(notes)
    run_daily_checks(db)
    assert len(dana.get("/api/orgs/1/notifications").json()) == before


def test_capacity_alert_fires_when_over_the_threshold(dana, admin):
    cap = next(r for r in dana.get("/api/orgs/1/alert-rules").json()["rules"] if r["kind"] == "capacity")
    dana.put("/api/orgs/1/alert-rules", json={"rules": [{"id": cap["id"], "threshold": 80}]})
    assert admin.post("/api/jobs/daily-checks").json()["created"] == 1
    note = next(n for n in dana.get("/api/orgs/1/notifications").json() if n["kind"] == "capacity")
    assert "218 of 250" in note["message"]
    assert admin.post("/api/jobs/daily-checks").json()["created"] == 0  # not repeated


def test_expiry_reminder_fires_at_each_threshold(db):
    lic = db.get(License, 3)
    lic.expiry_date = date.today() + timedelta(days=5)
    db.commit()
    run_daily_checks(db)
    msgs = [n.dedupe_key for n in db.scalars(select(Notification).where(Notification.kind == "expiry"))]
    for threshold in (60, 30, 7):
        assert f"expiry:3:{threshold}" in msgs


def test_notifications_can_be_marked_read(dana):
    n = dana.get("/api/orgs/1/notifications").json()[0]
    assert dana.post(f"/api/notifications/{n['id']}/read").status_code == 200


# ---- Integration hooks ----

def test_integration_needs_the_key(anon):
    assert anon.get("/api/integration/entitlement", params={"worker_id": 1}).status_code == 401
    assert anon.get("/api/integration/entitlement", params={"worker_id": 1},
                    headers={"X-Integration-Key": "wrong"}).status_code == 401


def test_entitlement_for_active_unassigned_and_expired(anon, dana, db):
    workers = dana.get("/api/orgs/1/workers").json()
    holder = next(w for w in workers if w["seat_id"] and w["license_id"] == 1)
    free = next(w for w in workers if w["seat_id"] is None)
    ok = anon.get("/api/integration/entitlement", params={"worker_id": holder["id"]}, headers=KEY).json()
    assert ok["has_active_seat"] is True and ok["read_only"] is False
    none = anon.get("/api/integration/entitlement", params={"worker_id": free["id"]}, headers=KEY).json()
    assert none["has_active_seat"] is False
    lic = db.get(License, 1)
    lic.expiry_date = date.today() - timedelta(days=1)
    db.commit()
    gone = anon.get("/api/integration/entitlement", params={"worker_id": holder["id"]}, headers=KEY).json()
    assert gone["has_active_seat"] is False and gone["read_only"] is True


def test_activity_updates_last_active_and_clears_idle(anon, dana):
    idle = dana.get("/api/orgs/1/utilization").json()["idle_seats_list"][0]
    resp = anon.post("/api/integration/activity", json={"worker_id": idle["worker_id"], "kind": "login"}, headers=KEY)
    assert resp.status_code == 200
    after = dana.get("/api/orgs/1/utilization").json()
    assert idle["seat_id"] not in [r["seat_id"] for r in after["idle_seats_list"]]


def test_sos_event_is_recorded_and_attempted(anon, dana):
    worker = next(w for w in dana.get("/api/orgs/1/workers").json() if w["device_id"])
    anon.post("/api/integration/ada-event", json={"device_id": worker["device_id"], "kind": "whatsapp_sos"}, headers=KEY)
    sos = [n for n in dana.get("/api/orgs/1/notifications").json() if n["kind"] == "sos"]
    assert sos and "needs help" in sos[0]["message"]
    real = [e for e in dana.get("/api/orgs/1/ada-events").json() if not e["sample"]]
    assert real and real[0]["kind"] == "whatsapp_sos"


# ---- TA'AL connector (mobile dashboard) ----

def test_org_admin_sees_only_linked_accounts(dana, noa):
    ids = {a["id"] for a in dana.get("/api/taal/accounts").json()["accounts"]}
    assert ids == {"acc-1001", "acc-1002", "acc-1003"}
    assert {a["id"] for a in noa.get("/api/taal/accounts").json()["accounts"]} == {"acc-2001"}


def test_platform_admin_sees_every_account(admin):
    assert len(admin.get("/api/taal/accounts").json()["accounts"]) == 6


def test_account_detail_is_private_to_linked_org(dana, noa):
    assert dana.get("/api/taal/accounts/acc-1001").status_code == 200
    assert noa.get("/api/taal/accounts/acc-1001").status_code == 404
    assert dana.get("/api/taal/accounts/acc-2001").status_code == 404  # exists, but not theirs
    assert dana.get("/api/taal/accounts/acc-9999").status_code == 404  # does not exist: same answer


def test_accounts_need_sign_in(anon):
    assert anon.get("/api/taal/accounts").status_code == 401


def test_responses_are_labeled_live(dana):
    assert dana.get("/api/taal/accounts").json()["source"] == "taal_api"


def test_only_staff_can_link_accounts(dana, admin):
    assert dana.post("/api/orgs/1/taal-links", json={"taal_account_id": "acc-2003"}).status_code == 403
    assert admin.post("/api/orgs/1/taal-links", json={"taal_account_id": "acc-2003"}).status_code == 201
    assert admin.post("/api/orgs/1/taal-links", json={"taal_account_id": "acc-2003"}).status_code == 409
    assert "acc-2003" in {a["id"] for a in dana.get("/api/taal/accounts").json()["accounts"]}


def _http_mode(monkeypatch, handler):
    monkeypatch.setenv("TAAL_API_BASE_URL", "https://taal.example/api")
    monkeypatch.setenv("TAAL_API_TOKEN", "SUPER-SECRET-TOKEN-123")
    connector.clear_cache()

    def fake_get(url, headers=None, timeout=None, **kw):
        return handler(url, headers)

    monkeypatch.setattr(httpx, "get", fake_get)


def _recent(days):
    from datetime import datetime, timedelta, timezone
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


def _taal_api(calls=None, token_seen=None):
    """A fake of TA'AL's real API shapes (taal-backend-crud): sites, students, task-performance."""
    def handler(url, headers):
        if calls is not None:
            calls.append(url)
        if token_seen is not None:
            token_seen.append(headers["Authorization"])
        if url.endswith("/sites"):
            return httpx.Response(200, json=[
                {"_id": "acc-1001", "name": "אורות", "nameInEnglish": "Orot Cafe", "description": "private text"},
                {"_id": "acc-2001", "name": "Quiet Site"}])
        if url.endswith("/students"):
            return httpx.Response(200, json=[
                {"_id": "s1", "name": "Real Person", "email": "p@x.com", "phone": "050", "password": "HASH",
                 "siteIds": ["acc-1001"], "lastLoginAt": _recent(1)},
                {"_id": "s2", "name": "Other Person", "siteIds": ["acc-1001"], "lastLoginAt": _recent(60)},
                {"_id": "s3", "name": "Third", "siteIds": ["acc-2001"]}])
        if "/task-performance" in url:
            return httpx.Response(200, json=[
                {"taskId": "t", "studentId": "s1", "siteId": "acc-1001", "startTime": _recent(2), "endTime": _recent(2)},
                {"taskId": "t", "studentId": "s2", "siteId": "acc-1001", "startTime": _recent(1) , "endTime": _recent(1)}])
        return httpx.Response(404)
    return handler


def test_http_mode_builds_accounts_from_real_taal_shapes_and_never_leaks(dana, monkeypatch):
    calls, auth = [], []
    _http_mode(monkeypatch, _taal_api(calls, auth))
    resp = dana.get("/api/taal/accounts")
    assert resp.status_code == 200 and resp.json()["source"] == "taal_api"
    assert set(auth) == {"Bearer SUPER-SECRET-TOKEN-123"}
    # TA'AL routes sit at the host root; the configured ".../api" (its Swagger page) is trimmed off
    assert "https://taal.example/sites" in calls and "https://taal.example/students" in calls
    acct = resp.json()["accounts"][0]
    assert acct["id"] == "acc-1001" and acct["name"] == "Orot Cafe"
    assert acct["seats_total"] == 2 and acct["seats_active"] == 2  # s2 logged in long ago but did a task yesterday
    assert acct["status"] == "active"
    body = dana.get("/api/taal/accounts/acc-1001").text
    for private in ("SUPER-SECRET", "Real Person", "p@x.com", "050", "HASH", "private text", "taal.example"):
        assert private not in resp.text and private not in body


def test_site_with_no_recent_activity_is_inactive(noa, monkeypatch):
    _http_mode(monkeypatch, _taal_api())
    acct = noa.get("/api/taal/accounts").json()["accounts"][0]
    assert acct["id"] == "acc-2001" and acct["status"] == "inactive" and acct["seats_active"] == 0


def test_errors_never_leak_the_token_or_url(dana, monkeypatch):
    def handler(url, headers):
        raise httpx.ConnectError("boom " + url + " " + headers["Authorization"])

    _http_mode(monkeypatch, handler)
    resp = dana.get("/api/taal/accounts")
    assert resp.status_code == 502
    assert "SUPER-SECRET" not in resp.text and "taal.example" not in resp.text


def test_rejected_token_gives_a_clear_but_safe_message(dana, monkeypatch):
    _http_mode(monkeypatch, lambda url, headers: httpx.Response(401, json={"error": "bad token SUPER-SECRET-TOKEN-123"}))
    resp = dana.get("/api/taal/accounts")
    assert resp.status_code == 502 and "expired" in resp.text and "SUPER-SECRET" not in resp.text


def test_cache_avoids_repeat_calls_and_never_mixes_users(dana, noa, monkeypatch):
    calls = []
    _http_mode(monkeypatch, _taal_api(calls))
    first = dana.get("/api/taal/accounts").json()
    n = len(calls)
    second = noa.get("/api/taal/accounts").json()
    assert len(calls) == n and second["cached"] is True
    assert [a["id"] for a in first["accounts"]] == ["acc-1001"]  # filtered per user after the shared cache
    assert [a["id"] for a in second["accounts"]] == ["acc-2001"]


def test_plain_http_to_a_remote_host_is_refused(dana, monkeypatch):
    monkeypatch.setenv("TAAL_API_BASE_URL", "http://taal.example/api")
    monkeypatch.setenv("TAAL_API_TOKEN", "t")
    connector.clear_cache()
    assert dana.get("/api/taal/accounts").status_code == 502


def test_missing_configuration_gives_a_safe_error(dana, monkeypatch):
    monkeypatch.setenv("TAAL_API_BASE_URL", "")
    monkeypatch.setenv("TAAL_API_TOKEN", "")
    connector.clear_cache()
    assert dana.get("/api/taal/accounts").status_code == 502
    assert dana.get("/api/taal/status").json()["configured"] is False


def test_status_reports_read_only(dana):
    s = dana.get("/api/taal/status").json()
    assert s["read_only"] is True and s["mode"] == "live"


def test_token_is_not_exposed_in_any_settings_response(dana):
    assert "token" not in json.dumps(dana.get("/api/taal/status").json()).lower().replace("read_only", "")


def _jwt(exp_in_seconds):
    import base64, time as _t
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()
    return f"{enc({'alg': 'none'})}.{enc({'exp': int(_t.time()) + exp_in_seconds})}.sig"


def _login_mode(monkeypatch, tokens, get_status=None):
    """Hub signs in itself. tokens: the tokens the fake login hands out, one per login."""
    monkeypatch.setenv("TAAL_API_BASE_URL", "https://taal.example/api")
    monkeypatch.setenv("TAAL_API_TOKEN", "")
    monkeypatch.setenv("TAAL_LOGIN_NAME", "hub-service")
    monkeypatch.setenv("TAAL_LOGIN_PASSWORD", "LOGIN-PASSWORD-XYZ")
    connector.clear_cache()
    log = {"logins": [], "bearers": []}
    api = _taal_api()

    def fake_post(url, json=None, headers=None, timeout=None, **kw):
        log["logins"].append((url, json))
        return httpx.Response(201, json={"access_token": tokens[len(log["logins"]) - 1]})

    def fake_get(url, headers=None, timeout=None, **kw):
        log["bearers"].append(headers["Authorization"])
        if get_status and get_status(len(log["bearers"])):
            return httpx.Response(401)
        return api(url, headers)

    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setattr(httpx, "get", fake_get)
    return log


def test_hub_logs_in_once_and_reuses_the_token(dana, monkeypatch):
    log = _login_mode(monkeypatch, [_jwt(3600)])
    assert dana.get("/api/taal/accounts").status_code == 200
    assert len(log["logins"]) == 1 and log["logins"][0][0] == "https://taal.example/editor/login"
    assert log["logins"][0][1] == {"name": "hub-service", "password": "LOGIN-PASSWORD-XYZ"}
    assert len(set(log["bearers"])) == 1


def test_expired_token_triggers_one_fresh_login(dana, monkeypatch):
    log = _login_mode(monkeypatch, [_jwt(3600), _jwt(7200)], get_status=lambda n: n == 2)
    resp = dana.get("/api/taal/accounts")
    assert resp.status_code == 200 and len(log["logins"]) == 2
    assert log["bearers"][1] != log["bearers"][2]  # retried with the new token


def test_login_failure_is_safe_and_does_not_loop(dana, monkeypatch):
    _login_mode(monkeypatch, [])
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(401, json={"msg": "bad LOGIN-PASSWORD-XYZ"}))
    resp = dana.get("/api/taal/accounts")
    assert resp.status_code == 502 and "LOGIN-PASSWORD" not in resp.text and "hub-service" not in resp.text


def test_login_details_never_appear_in_status(dana, monkeypatch):
    _login_mode(monkeypatch, [_jwt(3600)])
    s = dana.get("/api/taal/status")
    assert s.json()["configured"] is True
    assert "LOGIN-PASSWORD" not in s.text and "hub-service" not in s.text


def test_base_url_trims_swagger_suffix_and_keeps_a_root_url(monkeypatch):
    for configured in ("https://taal.example/api", "https://taal.example/api/", "https://taal.example", " https://taal.example/ "):
        monkeypatch.setenv("TAAL_API_BASE_URL", configured)
        assert connector.base_url() == "https://taal.example"


def test_live_taal_shapes_embedded_links_and_index_keyed_performance(admin, monkeypatch):
    """Shapes seen on live staging (Dec 2026): student.sites[] / site.students[] objects, no siteIds,
    and /task-performance as {"0": row, "1": row}. Embedded passwords must still never leak."""
    def handler(url, headers):
        if url.endswith("/sites"):
            return httpx.Response(200, json=[
                {"id": "site-a", "name": "א", "nameInEnglish": "Site A",
                 "students": [{"id": "s1", "name": "Embedded Name", "password": "EMB-HASH", "lastLoginAt": _recent(1)},
                              {"id": "s9", "name": "Only Embedded", "lastLoginAt": _recent(2)}]},
                {"id": "site-b", "name": "Site B", "students": []}])
        if url.endswith("/students"):
            return httpx.Response(200, json=[
                {"id": "s1", "name": "Real Person", "email": "p@x.com", "lastLoginAt": _recent(1), "sites": [{"id": "site-a"}]},
                {"id": "s2", "name": "Via Student Side", "sites": [{"id": "site-b", "name": "Site B"}]}])
        if "/task-performance" in url:
            return httpx.Response(200, json={
                "0": {"id": "p1", "studentId": "s2", "siteId": "site-b", "startTime": _recent(1), "endTime": _recent(1)},
                "1": {"id": "p2", "studentId": "s2", "siteId": "site-b", "startTime": _recent(2), "endTime": _recent(2)}})
        return httpx.Response(404)

    _http_mode(monkeypatch, handler)
    resp = admin.get("/api/taal/accounts")
    by_id = {a["id"]: a for a in resp.json()["accounts"]}
    assert by_id["site-a"]["seats_total"] == 2 and by_id["site-a"]["seats_active"] == 2  # s1 (both sides) + s9 (embedded only)
    assert by_id["site-b"]["seats_total"] == 1 and by_id["site-b"]["seats_active"] == 1
    detail = admin.get("/api/taal/accounts/site-b").json()["account"]
    assert detail["metrics"]["tasks_completed_7d"] == 2
    for private in ("EMB-HASH", "Embedded Name", "Only Embedded", "Real Person", "p@x.com", "Via Student"):
        assert private not in resp.text and private not in json.dumps(detail)
