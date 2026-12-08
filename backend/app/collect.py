"""Charging an invoice to a saved payment method, and recording what happened."""
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import payments
from .models import Invoice, Organization, Payment, PaymentMethod, utcnow


def chargeable_default(db: Session, org_id: int) -> PaymentMethod | None:
    """The default method if it can be charged, otherwise any chargeable method."""
    methods = db.scalars(select(PaymentMethod).where(
        PaymentMethod.org_id == org_id, PaymentMethod.provider_ref.is_not(None))
        .order_by(PaymentMethod.is_default.desc(), PaymentMethod.id)).all()
    return methods[0] if methods else None


def charge_invoice(db: Session, org: Organization, inv: Invoice, method: PaymentMethod) -> Payment:
    """Try to charge the invoice. Adds a Payment row and updates the invoice. The caller commits."""
    provider = payments.get_provider()
    try:
        org.payment_customer_id = provider.ensure_customer(org.id, org.name, org.payment_customer_id)
        result = provider.charge(
            org.payment_customer_id, method.provider_ref, payments.to_cents(inv.total), inv.currency,
            f"Invoice {inv.number}", idempotency_key=f"invoice-{inv.id}-{uuid.uuid4().hex}")
    except payments.PaymentError as exc:
        result = payments.ChargeResult("failed", None, str(exc))
    pay = Payment(org_id=org.id, invoice_id=inv.id, payment_method_id=method.id, amount=inv.total,
                  currency=inv.currency, provider=provider.name, provider_ref=result.ref, status=result.status,
                  error=(result.error or None) and result.error[:300])
    db.add(pay)
    if result.status == "succeeded":
        inv.status, inv.paid_at = "paid", utcnow()
    elif result.status == "processing":
        inv.status = "processing"
    db.flush()
    return pay


def settle_from_webhook(db: Session, provider_ref: str, succeeded: bool, error: str | None = None) -> bool:
    """A delayed result (a bank debit settling or bouncing). Returns False if we do not know the payment."""
    pay = db.scalar(select(Payment).where(Payment.provider_ref == provider_ref))
    if not pay:
        return False
    inv = db.get(Invoice, pay.invoice_id)
    if pay.status == "succeeded":
        return True  # already settled; webhooks can arrive twice
    pay.status = "succeeded" if succeeded else "failed"
    pay.error = None if succeeded else (error or "The payment failed.")[:300]
    if inv:
        if succeeded:
            inv.status, inv.paid_at = "paid", utcnow()
        elif inv.status == "processing":
            inv.status = "issued"
    return True
