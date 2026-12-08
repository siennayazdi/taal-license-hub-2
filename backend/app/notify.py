"""Sending alerts by email, SMS and WhatsApp.

Email goes through any SMTP server (SMTP_HOST...). SMS and WhatsApp go through Twilio (TWILIO_...).
A channel that is not configured is recorded as "skipped" in the delivery log, so nothing is lost silently.
Every attempt, sent or not, is written to notification_deliveries so an admin can see what happened.
"""
import re
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import (
    Notification, NotificationDelivery, Organization, SosContact, User,
)

_transport: httpx.BaseTransport | None = None  # tests replace these two
_smtp_factory = smtplib.SMTP


@dataclass
class Outcome:
    status: str  # sent | failed | skipped
    detail: str = ""


def normalize_phone(raw: str | None) -> str | None:
    """Return +<digits> (E.164) or None. A leading 0 is read as an Israeli number."""
    if not raw:
        return None
    digits = re.sub(r"[^\d+]", "", raw.strip())
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    if digits.startswith("0") and not digits.startswith("00"):
        digits = "+972" + digits[1:]
    if not digits.startswith("+"):
        digits = "+" + digits
    return digits if re.fullmatch(r"\+\d{8,15}", digits) else None


def send_email(to: str, subject: str, body: str) -> Outcome:
    s = get_settings()
    if not (s.smtp_host and s.smtp_from):
        return Outcome("skipped", "email is not configured (SMTP_HOST, SMTP_FROM)")
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.smtp_from, to, subject
    msg.set_content(body)  # UTF-8, so Hebrew and Arabic are fine
    try:
        with _smtp_factory(s.smtp_host, s.smtp_port, timeout=15) as smtp:
            if s.smtp_starttls:
                smtp.starttls()
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException) as exc:
        return Outcome("failed", f"email error: {type(exc).__name__}")
    return Outcome("sent")


def _twilio(to: str, body: str, sender: str) -> Outcome:
    s = get_settings()
    url = f"{s.twilio_api_base.rstrip('/')}/2010-04-01/Accounts/{s.twilio_account_sid}/Messages.json"
    try:
        with httpx.Client(transport=_transport, timeout=15.0) as client:
            resp = client.post(url, data={"To": to, "From": sender, "Body": body},
                               auth=(s.twilio_account_sid, s.twilio_auth_token))
    except httpx.HTTPError:
        return Outcome("failed", "could not reach Twilio")
    if resp.status_code in (200, 201):
        return Outcome("sent")
    try:
        msg = resp.json().get("message", "")
    except ValueError:
        msg = ""
    return Outcome("failed", f"Twilio {resp.status_code}: {msg}"[:200])


def send_sms(to: str, body: str) -> Outcome:
    s = get_settings()
    if not (s.twilio_account_sid and s.twilio_auth_token and s.twilio_sms_from):
        return Outcome("skipped", "SMS is not configured (TWILIO_*)")
    number = normalize_phone(to)
    return _twilio(number, body, s.twilio_sms_from) if number else Outcome("failed", "invalid phone number")


def send_whatsapp(to: str, body: str) -> Outcome:
    s = get_settings()
    if not (s.twilio_account_sid and s.twilio_auth_token and s.twilio_whatsapp_from):
        return Outcome("skipped", "WhatsApp is not configured (TWILIO_*)")
    number = normalize_phone(to)
    if not number:
        return Outcome("failed", "invalid phone number")
    sender = s.twilio_whatsapp_from if s.twilio_whatsapp_from.startswith("whatsapp:") else "whatsapp:" + s.twilio_whatsapp_from
    return _twilio("whatsapp:" + number, body, sender)


def _log(db: Session, org_id: int, notification_id: int | None, channel: str, recipient: str, out: Outcome) -> None:
    db.add(NotificationDelivery(org_id=org_id, notification_id=notification_id, channel=channel,
                                recipient=recipient[:200], status=out.status, detail=out.detail[:300] or None))


def alert_recipients(db: Session, org: Organization) -> dict[str, list[str]]:
    """Who gets an alert: email goes to the billing contact and the organization's admins;
    SMS and WhatsApp go to the SOS and alert contacts who have those channels turned on."""
    emails: list[str] = []
    for addr in [org.billing_contact_email] + [u.email for u in db.scalars(
            select(User).where(User.org_id == org.id, User.role == "org_admin", User.active.is_(True)))]:
        if addr and addr.lower() not in [e.lower() for e in emails]:
            emails.append(addr)
    contacts = db.scalars(select(SosContact).where(SosContact.org_id == org.id)).all()
    return {
        "email": emails,
        "sms": [c.phone for c in contacts if c.phone and c.via_sms],
        "whatsapp": [c.phone for c in contacts if c.phone and c.via_whatsapp],
    }


def _send(channel: str, to: str, subject: str, body: str) -> Outcome:
    if channel == "email":
        return send_email(to, subject, body)
    if channel == "sms":
        return send_sms(to, f"{subject}: {body}")
    return send_whatsapp(to, f"{subject}: {body}")


def dispatch_notification(db: Session, n: Notification) -> int:
    """Send one notification on the channels its rule asked for. Returns how many were sent."""
    org = db.get(Organization, n.org_id)
    recipients = alert_recipients(db, org)
    sent = 0
    subject = f"TA'AL License Hub: {n.kind} alert for {org.name}"
    for channel in ("email", "sms", "whatsapp"):
        if channel not in (n.channels or []):
            continue
        targets = recipients[channel]
        if not targets:
            _log(db, org.id, n.id, channel, "-", Outcome("skipped", "no recipient set up for this channel"))
            continue
        for to in targets:
            out = _send(channel, to, subject, n.message)
            _log(db, org.id, n.id, channel, to, out)
            sent += out.status == "sent"
    n.dispatched = True
    return sent


def dispatch_pending(db: Session) -> int:
    """Send every notification that has not been tried yet. Safe to run often; each is tried once."""
    sent = 0
    for n in db.scalars(select(Notification).where(Notification.dispatched.is_(False)).order_by(Notification.id)):
        sent += dispatch_notification(db, n)
    db.commit()
    return sent


def send_sos(db: Session, org: Organization, worker_name: str | None, message: str | None) -> dict:
    """A worker pressed SOS. Tell every contact on every channel they have turned on, right away."""
    who = worker_name or "A worker"
    text = (message or "").strip() or f"{who} needs help."
    if worker_name and message:
        text = f"{who}: {text}"
    n = Notification(org_id=org.id, kind="sos", message=text, channels=["email", "sms", "whatsapp", "in_app"],
                     dedupe_key="sos:new", read=False, dispatched=False)
    db.add(n)
    db.flush()
    n.dedupe_key = f"sos:{n.id}"
    contacts = db.scalars(select(SosContact).where(SosContact.org_id == org.id)).all()
    results = {"email": 0, "sms": 0, "whatsapp": 0, "failed": 0, "skipped": 0}
    for c in contacts:
        for channel, wanted, to in (("email", c.via_email, c.email), ("sms", c.via_sms, c.phone),
                                    ("whatsapp", c.via_whatsapp, c.phone)):
            if not wanted or not to:
                continue
            out = _send(channel, to, "SOS", text)
            _log(db, org.id, n.id, channel, to, out)
            if out.status == "sent":
                results[channel] += 1
            else:
                results[out.status] += 1
    n.dispatched = True
    return {"notification_id": n.id, "contacts": len(contacts), **results}
