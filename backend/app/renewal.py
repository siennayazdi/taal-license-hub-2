"""Automatic renewal: renews licenses of organizations that turned on auto-renew, shortly before expiry."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import pricing
from .collect import charge_invoice, chargeable_default
from .config import get_settings
from .models import AdminAction, License, Notification, Organization, PurchaseOrder
from .routers.commerce import _make_invoice, vat_rate_for
from .services import seats_used

GRACE_DAYS_AFTER_EXPIRY = 30  # after this, a person has to renew by hand


def _note(db: Session, org_id: int, key: str, kind: str, message: str) -> None:
    if not db.scalar(select(Notification.id).where(Notification.org_id == org_id, Notification.dedupe_key == key)):
        db.add(Notification(org_id=org_id, kind=kind, message=message, channels=["email", "in_app"], dedupe_key=key))


def run_auto_renewals(db: Session, today: date | None = None) -> dict:
    """Renew every license that is due. Returns counts: renewed, payment_failed, skipped.

    A license is due when its organization has auto-renew on and it expires within AUTO_RENEW_DAYS_BEFORE days
    (or expired less than 30 days ago). The same seats and term are renewed. If the organization has a saved
    payment method that can be charged, the charge must succeed first; if it fails, nothing is renewed and the
    organization is told. Without a payment method, the license is renewed and an invoice is issued.
    """
    today = today or date.today()
    window = get_settings().auto_renew_days_before
    result = {"renewed": 0, "payment_failed": 0, "skipped": 0}
    orgs = db.scalars(select(Organization).where(Organization.auto_renew.is_(True))).all()
    for org in orgs:
        licenses = db.scalars(select(License).where(License.org_id == org.id, License.pending_po.is_(False))).all()
        for lic in licenses:
            days_left = (lic.expiry_date - today).days
            if days_left > window or days_left < -GRACE_DAYS_AFTER_EXPIRY:
                continue
            if db.scalar(select(PurchaseOrder.id).where(PurchaseOrder.license_id == lic.id,
                                                       PurchaseOrder.status == "pending")):
                result["skipped"] += 1  # a purchase order is already waiting for approval
                continue
            seats = max(lic.seats, seats_used(db, lic.id))
            q = pricing.quote(seats, lic.term_years, lic.addons, include_setup=False, vat_rate=vat_rate_for(org))
            method = chargeable_default(db, org.id)
            start = max(lic.expiry_date, today)
            new_expiry = pricing.add_years(start, lic.term_years)
            lines = [{"description": f"Automatic renewal: {seats} seats x ${q['price_per_seat_month']:.0f}/month x "
                                     f"{12 * lic.term_years} months", "amount": q["saas_term_total"]}]
            # Work inside a savepoint so a failed payment leaves the license untouched.
            savepoint = db.begin_nested()
            old_expiry = lic.expiry_date
            lic.expiry_date, lic.seats, lic.tier = new_expiry, seats, q["tier"]
            inv = _make_invoice(db, org, lic, "renewal", q, "issued", lines)
            if method:
                pay = charge_invoice(db, org, inv, method)
                if pay.status == "failed":
                    savepoint.rollback()
                    db.refresh(lic)
                    result["payment_failed"] += 1
                    _note(db, org.id, f"autorenew-failed:{lic.id}:{today.isoformat()}", "renewal",
                          f"Automatic renewal of {lic.contract_key} failed: {pay.error or 'payment declined'}. "
                          f"Update your payment method or renew by hand before {old_expiry}.")
                    db.add(AdminAction(org_id=org.id, user_email="system", action="auto_renew_failed",
                                       target=lic.contract_key, details=(pay.error or "")[:200]))
                    continue
            db.add(AdminAction(org_id=org.id, user_email="system", action="auto_renew", target=lic.contract_key,
                               details=f"{seats} seats, {lic.term_years}y, invoice {inv.number}, "
                                       f"{'charged' if method else 'invoiced'}"))
            savepoint.commit()
            _note(db, org.id, f"autorenew:{lic.id}:{new_expiry.isoformat()}", "renewal",
                  f"{lic.contract_key} was renewed automatically until {new_expiry} (invoice {inv.number}).")
            result["renewed"] += 1
    db.commit()
    return result
