"""Payments, automatic renewal, alert delivery, uptime, SOC 2, ADA wording, VAT files, PDFs and migrations."""
import hashlib
import hmac
import io
import json
import time
from datetime import date, timedelta
from urllib.parse import parse_qs

import httpx
import pytest
from pypdf import PdfReader
from sqlalchemy import select

from app import notify, payments, uptime
from app.models import AdminAction, Invoice, License, Notification, NotificationDelivery, Organization, Payment, SosContact
from app.renewal import run_auto_renewals
from app.pdf import make_pdf

KEY = {"X-Integration-Key": "dev-integration-key"}


def pdf_text(data: bytes) -> str:
    return " ".join(page.extract_text() for page in PdfReader(io.BytesIO(data)).pages)


def buy(dana, **extra):
    resp = dana.post("/api/orgs/1/purchases", json={"seats": 5, "term_years": 1, **extra})
    return resp


def add_method(dana, token="pm_card_4242"):
    resp = dana.post("/api/orgs/1/payment-methods", json={"label": "Company card", "provider_token": token})
    assert resp.status_code == 201, resp.text
    return resp.json()


# ---------------------------------------------------------------- payments (fake provider)

def test_saved_token_makes_a_chargeable_method_and_pays_an_invoice(dana, db):
    method = add_method(dana)
    assert method["chargeable"] is True and method["last4"] == "4242"
    inv = buy(dana).json()
    paid = dana.post(f"/api/invoices/{inv['invoice_id']}/pay", json={})
    assert paid.status_code == 200, paid.text
    assert paid.json()["invoice"]["status"] == "paid" and paid.json()["invoice"]["paid_at"]
    assert paid.json()["payment"]["status"] == "succeeded"
    assert dana.post(f"/api/invoices/{inv['invoice_id']}/pay", json={}).status_code == 409  # not twice
    assert "Paid on" in pdf_text(dana.get(f"/api/invoices/{inv['invoice_id']}/pdf").content)
    assert [p["status"] for p in dana.get("/api/orgs/1/payments").json()] == ["succeeded"]


def test_label_and_last4_only_methods_cannot_be_charged(dana):
    dana.post("/api/orgs/1/payment-methods", json={"kind": "card", "label": "Old", "last4": "1111"})
    inv = buy(dana).json()
    resp = dana.post(f"/api/invoices/{inv['invoice_id']}/pay", json={})
    assert resp.status_code == 422 and "can be charged" in resp.json()["detail"]


def test_declined_payment_is_recorded_and_can_be_retried(dana):
    method = add_method(dana, "pm_card_decline")
    inv = buy(dana).json()
    resp = dana.post(f"/api/invoices/{inv['invoice_id']}/pay", json={"payment_method_id": method["id"]})
    assert resp.status_code == 402
    assert [p["status"] for p in dana.get("/api/orgs/1/payments").json()] == ["failed"]
    good = add_method(dana)
    assert dana.post(f"/api/invoices/{inv['invoice_id']}/pay", json={"payment_method_id": good["id"]}).status_code == 200


def test_buying_by_card_charges_and_a_decline_buys_nothing(dana, db):
    assert buy(dana, payment="card").status_code == 422  # no method yet
    add_method(dana, "pm_card_decline")
    before = len(db.scalars(select(License)).all())
    assert buy(dana, payment="card").status_code == 402
    db.expire_all()
    assert len(db.scalars(select(License)).all()) == before  # the license was rolled back
    for m in dana.get("/api/orgs/1/billing").json()["payment_methods"]:
        dana.delete(f"/api/orgs/1/payment-methods/{m['id']}")
    add_method(dana)
    ok = buy(dana, payment="card")
    assert ok.status_code == 201 and ok.json()["invoice_status"] == "paid"


def test_only_managers_of_the_org_can_pay(dana, coach, noa):
    add_method(dana)
    inv = buy(dana).json()
    assert coach.post(f"/api/invoices/{inv['invoice_id']}/pay", json={}).status_code == 403
    assert noa.post(f"/api/invoices/{inv['invoice_id']}/pay", json={}).status_code in (403, 404)


def test_bank_debit_settles_later_through_a_signed_webhook(dana, db, anon, monkeypatch):
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test")
    add_method(dana, "pm_ach_0099")
    inv = buy(dana).json()
    result = dana.post(f"/api/invoices/{inv['invoice_id']}/pay", json={}).json()
    assert result["payment"]["status"] == "processing" and result["invoice"]["status"] == "processing"
    ref = db.scalar(select(Payment.provider_ref))
    event = json.dumps({"type": "payment_intent.succeeded", "data": {"object": {"id": ref}}}).encode()
    stamp = int(time.time())
    sig = hmac.new(b"whsec_test", f"{stamp}.".encode() + event, hashlib.sha256).hexdigest()
    bad = anon.post("/api/webhooks/stripe", content=event, headers={"stripe-signature": f"t={stamp},v1={'0' * 64}"})
    assert bad.status_code == 400
    old = anon.post("/api/webhooks/stripe", content=event,
                    headers={"stripe-signature": f"t={stamp - 4000},v1={sig}"})
    assert old.status_code == 400  # too old, so a captured request cannot be replayed later
    good = anon.post("/api/webhooks/stripe", content=event, headers={"stripe-signature": f"t={stamp},v1={sig}"})
    assert good.status_code == 200
    assert [i for i in dana.get("/api/orgs/1/invoices").json() if i["id"] == inv["invoice_id"]][0]["status"] == "paid"
    anon.post("/api/webhooks/stripe", content=event, headers={"stripe-signature": f"t={stamp},v1={sig}"})  # twice is fine


def test_a_bounced_bank_debit_reopens_the_invoice(dana, db, anon, monkeypatch):
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test")
    add_method(dana, "pm_ach_0099")
    inv = buy(dana).json()
    dana.post(f"/api/invoices/{inv['invoice_id']}/pay", json={})
    ref = db.scalar(select(Payment.provider_ref))
    event = json.dumps({"type": "payment_intent.payment_failed",
                        "data": {"object": {"id": ref, "last_payment_error": {"message": "Insufficient funds"}}}}).encode()
    stamp = int(time.time())
    sig = hmac.new(b"whsec_test", f"{stamp}.".encode() + event, hashlib.sha256).hexdigest()
    assert anon.post("/api/webhooks/stripe", content=event,
                     headers={"stripe-signature": f"t={stamp},v1={sig}"}).status_code == 200
    row = [i for i in dana.get("/api/orgs/1/invoices").json() if i["id"] == inv["invoice_id"]][0]
    assert row["status"] == "issued"
    assert dana.get("/api/orgs/1/payments").json()[0]["error"] == "Insufficient funds"


def test_webhook_without_a_secret_is_refused(anon):
    assert anon.post("/api/webhooks/stripe", content=b"{}", headers={"stripe-signature": "t=1,v1=00"}).status_code == 400


# ---------------------------------------------------------------- payments (real Stripe protocol, mocked network)

def test_stripe_provider_sends_the_right_requests(dana, monkeypatch):
    monkeypatch.setenv("PAYMENTS_PROVIDER", "stripe")
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_abc")
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.url.path, parse_qs(request.content.decode()), request.headers))
        if request.url.path == "/v1/customers":
            return httpx.Response(200, json={"id": "cus_1"})
        if request.url.path.endswith("/attach"):
            return httpx.Response(200, json={"id": "pm_real", "type": "card", "card": {"brand": "visa", "last4": "4242"}})
        if request.url.path == "/v1/payment_intents":
            return httpx.Response(200, json={"id": "pi_1", "status": "succeeded"})
        return httpx.Response(200, json={})

    monkeypatch.setattr(payments, "_transport", httpx.MockTransport(handler))
    method = add_method(dana, "pm_from_stripe_js")
    assert method["chargeable"] and method["last4"] == "4242"
    inv = buy(dana).json()
    assert dana.post(f"/api/invoices/{inv['invoice_id']}/pay", json={}).status_code == 200
    intent = [c for c in calls if c[0] == "/v1/payment_intents"][0]
    quote_total = inv["quote"]["total_due"]
    assert intent[1]["amount"] == [str(round(quote_total * 100))] and intent[1]["currency"] == ["usd"]
    assert intent[1]["off_session"] == ["true"] and intent[1]["confirm"] == ["true"]
    assert intent[1]["customer"] == ["cus_1"] and intent[1]["payment_method"] == ["pm_real"]
    assert intent[2]["authorization"].startswith("Basic ") and intent[2]["idempotency-key"]
    # removing the method also detaches it at Stripe
    dana.delete(f"/api/orgs/1/payment-methods/{method['id']}")
    assert any(c[0] == "/v1/payment_methods/pm_real/detach" for c in calls)


def test_stripe_card_decline_and_outage_are_reported_not_crashed(dana, monkeypatch):
    monkeypatch.setenv("PAYMENTS_PROVIDER", "stripe")
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_abc")
    mode = {"fail": "decline"}

    def handler(request):
        if request.url.path == "/v1/customers":
            return httpx.Response(200, json={"id": "cus_1"})
        if request.url.path.endswith("/attach"):
            return httpx.Response(200, json={"id": "pm_real", "type": "card", "card": {"brand": "visa", "last4": "0002"}})
        if mode["fail"] == "decline":
            return httpx.Response(402, json={"error": {"type": "card_error", "message": "Your card was declined."}})
        raise httpx.ConnectError("down")

    monkeypatch.setattr(payments, "_transport", httpx.MockTransport(handler))
    add_method(dana, "pm_x")
    inv = buy(dana).json()
    first = dana.post(f"/api/invoices/{inv['invoice_id']}/pay", json={})
    assert first.status_code == 402 and first.json()["detail"] == "Your card was declined."
    mode["fail"] = "outage"
    second = dana.post(f"/api/invoices/{inv['invoice_id']}/pay", json={})
    assert second.status_code == 402 and "could not be reached" in second.json()["detail"]


def test_raw_card_numbers_are_never_accepted(dana):
    resp = dana.post("/api/orgs/1/payment-methods", json={"kind": "card", "label": "x", "last4": "4242424242424242"})
    assert resp.status_code == 422
    resp = dana.post("/api/orgs/1/payment-methods", json={"label": "x", "provider_token": "4242424242424242"})
    assert resp.status_code == 422


# ---------------------------------------------------------------- automatic renewal

def due_license(db, days=3):
    for lic in db.scalars(select(License).where(License.org_id == 1)):
        lic.expiry_date = date.today() + timedelta(days=400)
    lic = db.scalars(select(License).where(License.org_id == 1, License.pending_po.is_(False))).first()
    lic.expiry_date = date.today() + timedelta(days=days)
    db.commit()
    return lic


def test_auto_renew_off_renews_nothing(db):
    lic = due_license(db)
    assert run_auto_renewals(db) == {"renewed": 0, "payment_failed": 0, "skipped": 0}
    db.refresh(lic)
    assert lic.expiry_date == date.today() + timedelta(days=3)


def test_auto_renew_extends_and_invoices_when_no_payment_method(dana, db):
    dana.patch("/api/orgs/1/billing", json={"auto_renew": True})
    lic = due_license(db)
    old_expiry, seats = lic.expiry_date, lic.seats
    assert run_auto_renewals(db)["renewed"] == 1
    db.refresh(lic)
    assert lic.expiry_date > old_expiry + timedelta(days=300) and lic.seats == seats
    inv = db.scalars(select(Invoice).where(Invoice.license_id == lic.id).order_by(Invoice.id.desc())).first()
    assert inv.kind == "renewal" and inv.status == "issued"
    assert db.scalar(select(AdminAction).where(AdminAction.action == "auto_renew")) is not None
    assert any("renewed automatically" in n["message"] for n in dana.get("/api/orgs/1/notifications").json())
    assert run_auto_renewals(db)["renewed"] == 0  # running again does not renew twice


def test_auto_renew_charges_the_saved_method(dana, db):
    add_method(dana)
    dana.patch("/api/orgs/1/billing", json={"auto_renew": True})
    lic = due_license(db)
    assert run_auto_renewals(db)["renewed"] == 1
    inv = db.scalars(select(Invoice).where(Invoice.license_id == lic.id).order_by(Invoice.id.desc())).first()
    assert inv.status == "paid"


def test_failed_charge_leaves_the_license_alone_and_tells_the_customer(dana, db):
    add_method(dana, "pm_card_decline")
    dana.patch("/api/orgs/1/billing", json={"auto_renew": True})
    lic = due_license(db)
    old = lic.expiry_date
    invoices_before = len(db.scalars(select(Invoice)).all())
    assert run_auto_renewals(db) == {"renewed": 0, "payment_failed": 1, "skipped": 0}
    db.refresh(lic)
    assert lic.expiry_date == old
    assert len(db.scalars(select(Invoice)).all()) == invoices_before
    assert any("failed" in n["message"] for n in dana.get("/api/orgs/1/notifications").json())
    run_auto_renewals(db)
    failed_notes = [n for n in db.scalars(select(Notification)) if n.dedupe_key.startswith("autorenew-failed")]
    assert len(failed_notes) == 1  # one notice a day, not one per run


def test_long_expired_licenses_are_not_renewed_by_surprise(dana, db):
    dana.patch("/api/orgs/1/billing", json={"auto_renew": True})
    lic = due_license(db, days=-90)
    assert run_auto_renewals(db)["renewed"] == 0


# ---------------------------------------------------------------- alert delivery

class FakeSMTP:
    sent: list = []

    def __init__(self, host, port, timeout=None):
        self.host = host

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self):
        pass

    def login(self, user, password):
        FakeSMTP.logged_in = (user, password)

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)


@pytest.fixture()
def channels(monkeypatch):
    """Email and Twilio switched on, with the network replaced by recorders."""
    FakeSMTP.sent = []
    texts = []

    def twilio(request: httpx.Request) -> httpx.Response:
        texts.append((str(request.url), {k: v[0] for k, v in parse_qs(request.content.decode()).items()}))
        return httpx.Response(201, json={"sid": "SM1"})

    for k, v in {"SMTP_HOST": "smtp.test", "SMTP_FROM": "hub@taal.example", "SMTP_USER": "u", "SMTP_PASSWORD": "p",
                 "TWILIO_ACCOUNT_SID": "AC1", "TWILIO_AUTH_TOKEN": "tok", "TWILIO_SMS_FROM": "+15005550006",
                 "TWILIO_WHATSAPP_FROM": "+14155238886"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(notify, "_smtp_factory", FakeSMTP)
    monkeypatch.setattr(notify, "_transport", httpx.MockTransport(twilio))
    return texts


def test_sos_reaches_every_channel_the_contact_chose(anon, dana, channels):
    worker = next(w for w in dana.get("/api/orgs/1/workers").json() if w["device_id"])
    resp = anon.post("/api/integration/ada-event", json={"device_id": worker["device_id"], "kind": "whatsapp_sos",
                                                          "detail": "Needs help at station 3"}, headers=KEY)
    assert resp.status_code == 200
    sos = resp.json()["sos"]
    assert (sos["email"], sos["sms"], sos["whatsapp"]) == (1, 1, 1)
    assert len(FakeSMTP.sent) == 1 and "station 3" in FakeSMTP.sent[0].get_content()
    assert FakeSMTP.sent[0]["To"] == "yoni.coach@golan-logistics.example"
    by_to = {body["To"]: body for _url, body in channels}
    assert set(by_to) == {"+972500000000", "whatsapp:+972500000000"}
    assert by_to["whatsapp:+972500000000"]["From"] == "whatsapp:+14155238886"
    assert "station 3" in by_to["+972500000000"]["Body"]
    log = dana.get("/api/orgs/1/deliveries").json()
    assert sorted(d["channel"] for d in log) == ["email", "sms", "whatsapp"] and all(d["status"] == "sent" for d in log)


def test_unconfigured_channels_are_logged_as_skipped_not_lost(anon, dana):
    worker = next(w for w in dana.get("/api/orgs/1/workers").json() if w["device_id"])
    resp = anon.post("/api/integration/ada-event", json={"device_id": worker["device_id"], "kind": "whatsapp_sos"}, headers=KEY)
    assert resp.status_code == 200 and resp.json()["sos"]["skipped"] == 3
    assert {d["status"] for d in dana.get("/api/orgs/1/deliveries").json()} == {"skipped"}
    assert [n for n in dana.get("/api/orgs/1/notifications").json() if n["kind"] == "sos"]  # still shown in the portal


def test_a_failing_service_does_not_break_the_request(anon, dana, channels, monkeypatch):
    monkeypatch.setattr(notify, "_transport", httpx.MockTransport(lambda r: httpx.Response(401, json={"message": "bad auth"})))
    worker = next(w for w in dana.get("/api/orgs/1/workers").json() if w["device_id"])
    resp = anon.post("/api/integration/ada-event", json={"device_id": worker["device_id"], "kind": "whatsapp_sos"}, headers=KEY)
    assert resp.status_code == 200 and resp.json()["sos"]["failed"] == 2 and resp.json()["sos"]["email"] == 1
    failed = [d for d in dana.get("/api/orgs/1/deliveries").json() if d["status"] == "failed"]
    assert failed and "401" in failed[0]["detail"]


def test_daily_alerts_are_emailed_once(admin, dana, db, channels):
    org = db.get(Organization, 1)
    for lic in db.scalars(select(License).where(License.org_id == 1)):
        lic.expiry_date = date.today() + timedelta(days=5)
    db.commit()
    first = admin.post("/api/jobs/daily-checks").json()
    assert first["created"] >= 1 and first["sent"] >= 1
    recipients = {m["To"] for m in FakeSMTP.sent}
    assert "finance@golan-logistics.example" in recipients and "dana.levi@golan-logistics.example" in recipients
    count = len(FakeSMTP.sent)
    again = admin.post("/api/jobs/daily-checks").json()
    assert again["created"] == 0 and len(FakeSMTP.sent) == count  # each alert is sent one time


def test_phone_numbers_are_normalized():
    assert notify.normalize_phone("050-123-4567") == "+972501234567"
    assert notify.normalize_phone("+1 (415) 555-2671") == "+14155552671"
    assert notify.normalize_phone("00972501234567") == "+972501234567"
    assert notify.normalize_phone("abc") is None and notify.normalize_phone("123") is None


def test_run_all_jobs_endpoint(admin, dana):
    out = admin.post("/api/jobs/run-all").json()
    assert set(out) == {"created", "renewals", "sent", "uptime_checks"}
    assert dana.post("/api/jobs/run-all").status_code == 403


# ---------------------------------------------------------------- uptime and SOC 2

def test_uptime_numbers_come_from_real_checks(admin, dana, monkeypatch):
    monkeypatch.setenv("UPTIME_TARGETS", "https://a.test/health, https://b.test/health")
    monkeypatch.setattr(uptime, "_transport", httpx.MockTransport(
        lambda r: httpx.Response(200 if r.url.host == "a.test" else 503)))
    assert dana.get("/api/orgs/1/sla").json()["uptime_monitored"] is False
    results = admin.post("/api/uptime/check").json()["results"]
    assert [r["ok"] for r in results] == [True, False]
    sla = dana.get("/api/orgs/1/sla").json()
    assert sla["uptime_monitored"] is True and sla["uptime_pct"] == 50.0 and sla["uptime"]["checks"] == 2
    assert dana.get("/api/uptime").status_code == 403 and admin.get("/api/uptime").status_code == 200


def test_unreachable_target_counts_as_down(admin, monkeypatch):
    monkeypatch.setenv("UPTIME_TARGETS", "https://c.test/")

    def boom(request):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(uptime, "_transport", httpx.MockTransport(boom))
    r = admin.post("/api/uptime/check").json()["results"][0]
    assert r["ok"] is False and r["error"] == "ConnectError"


def test_soc2_tracker_never_claims_certification(admin, dana, coach):
    data = admin.get("/api/soc2/controls").json()
    assert data["summary"]["state"] == "not started" and len(data["controls"]) >= 15
    first, second = data["controls"][0], data["controls"][1]
    assert admin.patch(f"/api/soc2/controls/{first['id']}", json={"status": "verified"}).status_code == 422  # needs evidence
    assert admin.patch(f"/api/soc2/controls/{first['id']}", json={"status": "bogus"}).status_code == 422
    assert admin.patch(f"/api/soc2/controls/{first['id']}", json={"evidence_url": "javascript:alert(1)"}).status_code == 422
    ok = admin.patch(f"/api/soc2/controls/{first['id']}", json={"status": "verified", "evidence_url": "https://docs.example/policy"})
    assert ok.status_code == 200
    admin.patch(f"/api/soc2/controls/{second['id']}", json={"status": "in_progress", "owner": "Khalid"})
    sla = dana.get("/api/orgs/1/sla").json()
    assert sla["soc2"] == "in progress" and "not a SOC 2 report" in sla["soc2_detail"]["note"]
    assert dana.get("/api/soc2/controls").status_code == 403 and coach.get("/api/soc2/controls").status_code == 403
    assert dana.patch(f"/api/soc2/controls/{first['id']}", json={"status": "not_started"}).status_code == 403


# ---------------------------------------------------------------- ADA report wording

def test_ada_report_says_draft_until_reviewed(dana, monkeypatch, tmp_path):
    assert "DRAFT WORDING" in pdf_text(dana.get("/api/orgs/1/ada-report.pdf").content)
    approved = tmp_path / "approved.txt"
    approved.write_text("Approved paragraph one.\nApproved paragraph two.", encoding="utf-8")
    monkeypatch.setenv("ADA_WORDING_REVIEWED_BY", "Cohen & Partners")
    monkeypatch.setenv("ADA_WORDING_REVIEWED_ON", "2027-02-01")
    monkeypatch.setenv("ADA_WORDING_FILE", str(approved))
    text = pdf_text(dana.get("/api/orgs/1/ada-report.pdf").content)
    assert "DRAFT" not in text and "Approved paragraph two." in text
    assert "reviewed by Cohen & Partners on 2027-02-01" in text
    assert "digital assistance events recorded" not in text  # the approved text replaces the built-in text


def test_reviewer_name_alone_is_not_enough(dana, monkeypatch):
    monkeypatch.setenv("ADA_WORDING_REVIEWED_BY", "Someone")  # no date: still a draft
    assert "DRAFT WORDING" in pdf_text(dana.get("/api/orgs/1/ada-report.pdf").content)


# ---------------------------------------------------------------- VAT certificate files

PDF_BYTES = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


@pytest.fixture()
def uploads(monkeypatch, tmp_path):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    return tmp_path / "uploads"


def upload(client, data=PDF_BYTES, name="cert.pdf", org=1):
    return client.post(f"/api/orgs/{org}/vat-certificate", files={"file": (name, data, "application/octet-stream")})


def test_vat_certificate_upload_download_replace_delete(dana, noa, admin, coach, uploads):
    resp = upload(dana, name="../../etc/Certificate 2026.pdf")
    assert resp.status_code == 201 and resp.json()["name"] == "Certificate 2026.pdf"
    billing = dana.get("/api/orgs/1/billing").json()
    assert billing["has_vat_certificate"] is True and billing["vat_certificate_name"] == "Certificate 2026.pdf"
    assert "vat_certificate_path" not in json.dumps(billing) and str(uploads) not in json.dumps(billing)
    got = dana.get("/api/orgs/1/vat-certificate")
    assert got.status_code == 200 and got.content == PDF_BYTES and got.headers["content-type"] == "application/pdf"
    assert got.headers["x-content-type-options"] == "nosniff"
    assert admin.get("/api/orgs/1/vat-certificate").content == PDF_BYTES  # TA'AL staff can check it
    assert noa.get("/api/orgs/1/vat-certificate").status_code in (403, 404)  # another customer cannot
    assert upload(coach).status_code == 403
    files = list((uploads / "vat" / "1").iterdir())
    assert len(files) == 1
    assert upload(dana, data=b"\x89PNG\r\n\x1a\n" + b"0" * 20, name="scan.png").status_code == 201
    assert len(list((uploads / "vat" / "1").iterdir())) == 1  # the old file was replaced, not piled up
    assert dana.delete("/api/orgs/1/vat-certificate").status_code == 200
    assert list((uploads / "vat" / "1").iterdir()) == []
    assert dana.get("/api/orgs/1/vat-certificate").status_code == 404
    assert dana.get("/api/orgs/1/billing").json()["has_vat_certificate"] is False


def test_vat_certificate_is_checked_by_content_and_size(dana, uploads, monkeypatch):
    assert upload(dana, data=b"<html><script>alert(1)</script></html>", name="cert.pdf").status_code == 415
    assert upload(dana, data=b"MZ\x90\x00executable", name="cert.png").status_code == 415
    assert upload(dana, data=b"").status_code == 422
    monkeypatch.setenv("MAX_UPLOAD_BYTES", "100")
    assert upload(dana, data=PDF_BYTES + b"x" * 200).status_code == 413
    assert not (uploads / "vat" / "1").exists() or list((uploads / "vat" / "1").iterdir()) == []


# ---------------------------------------------------------------- Hebrew and Arabic PDFs

HEBREW = "חברת גולן לוגיסטיקה"
ARABIC = "شركة الجولان للخدمات"


def test_pdf_embeds_a_font_and_draws_hebrew_and_arabic():
    data = make_pdf("Invoice", [f"לקוח: {HEBREW}", f"العميل: {ARABIC}", "Customer: Golan"])
    text = pdf_text(data)
    assert "?" not in text
    for ch in set(HEBREW.replace(" ", "")):
        assert ch in text
    assert any("ﹰ" <= ch <= "﻿" for ch in text)  # Arabic letters were joined into their connected forms
    assert b"DejaVuSans" in data  # the Unicode font is embedded in the file


def test_pdf_wraps_long_lines_and_paginates():
    data = make_pdf("Long", ["word " * 120] + [f"line {i}" for i in range(150)])
    assert len(PdfReader(io.BytesIO(data)).pages) >= 3
    assert "line 149" in pdf_text(data)


def test_invoice_pdf_for_a_hebrew_customer(dana, db):
    org = db.get(Organization, 1)
    org.name = HEBREW
    db.commit()
    inv = dana.get("/api/orgs/1/invoices").json()[0]
    text = pdf_text(dana.get(f"/api/invoices/{inv['id']}/pdf").content)
    assert "?" not in text and all(ch in text for ch in set(HEBREW.replace(" ", "")))


# ---------------------------------------------------------------- migrations

def test_migrations_build_exactly_the_tables_the_models_describe(tmp_path):
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from sqlalchemy import create_engine

    from app.db import Base
    from app.migrate import upgrade

    url = f"sqlite:///{tmp_path / 'migrated.db'}"
    upgrade(url)
    engine = create_engine(url)
    with engine.connect() as conn:
        drift = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert drift == [], f"models and migrations disagree: {drift}"


def test_adopt_takes_over_a_create_all_database_only_when_it_matches(tmp_path):
    from sqlalchemy import create_engine, inspect, text

    from app.db import Base
    from app import models  # noqa: F401
    from app.migrate import UnmanagedDatabase, adopt, upgrade

    url = f"sqlite:///{tmp_path / 'old.db'}"
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    with pytest.raises(UnmanagedDatabase):
        upgrade(url)                              # refuses to guess
    adopt(url)                                    # same shape as the models, so it is adopted
    assert "alembic_version" in inspect(engine).get_table_names()
    upgrade(url)                                  # and now upgrades normally (nothing to do)

    broken = f"sqlite:///{tmp_path / 'broken.db'}"
    e2 = create_engine(broken)
    Base.metadata.create_all(e2)
    with e2.begin() as c:
        c.execute(text("DROP TABLE soc2_controls"))
    with pytest.raises(RuntimeError, match="do not match"):
        adopt(broken)
    assert "alembic_version" not in inspect(e2).get_table_names()   # changed nothing


# ---------------------------------------------------------------- invite and reset emails

def test_invite_and_reset_links_are_emailed_not_printed(dana, anon, channels, monkeypatch, capsys):
    monkeypatch.setenv("APP_BASE_URL", "https://hub.taal.example/")
    anon.post("/api/auth/forgot-password", json={"email": "dana.levi@golan-logistics.example"})
    assert len(FakeSMTP.sent) == 1
    mail = FakeSMTP.sent[0]
    body = mail.get_content()
    assert mail["To"] == "dana.levi@golan-logistics.example" and "https://hub.taal.example/set-password?token=" in body
    assert "token=" not in capsys.readouterr().out  # the secret link is not also written to the log
    token = body.split("token=")[1].split()[0]
    assert anon.post("/api/auth/reset-password", json={"token": token, "password": "a-long-new-password"}).status_code == 200


def test_link_falls_back_to_the_log_when_email_fails(anon, channels, monkeypatch, capsys):
    def broken(*a, **k):
        raise OSError("smtp down")

    monkeypatch.setattr(notify, "_smtp_factory", broken)
    anon.post("/api/auth/forgot-password", json={"email": "dana.levi@golan-logistics.example"})
    out = capsys.readouterr().out
    assert "email not sent" in out and "token=" in out
