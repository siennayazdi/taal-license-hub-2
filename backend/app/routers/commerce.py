"""Purchasing wizard (Screen 2), billing and POs (Screen 5) and renewals (Screen 6).

Customers can pay by invoice, by purchase order (TA'AL approves it), or by card or bank debit through the
payment provider (see app/payments.py). Card and bank numbers never touch this server.
"""
import json
import re
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import payments, pricing
from ..collect import charge_invoice, chargeable_default, settle_from_webhook
from ..config import get_settings
from ..db import get_db
from ..models import Department, Invoice, License, Organization, Payment, PaymentMethod, PurchaseOrder, User, utcnow
from ..pdf import make_pdf
from ..security import check_org_access, get_current_user, require_org_manager, require_platform_admin
from ..services import get_org_or_404, license_status, log_admin, seats_used

router = APIRouter(prefix="/api", tags=["commerce"])
MAX_SEATS = 10_000


class PurchaseBody(BaseModel):
    seats: int
    term_years: int = 1
    addons: list[str] = []
    department_id: int | None = None
    payment: str = "invoice"  # invoice | po | card
    po_number: str | None = None
    budget_code: str | None = None


class RenewBody(BaseModel):
    term_years: int = 1
    seats: int | None = None
    signature_name: str
    po_number: str | None = None
    budget_code: str | None = None


class BillingPatch(BaseModel):
    billing_contact_name: str | None = None
    billing_contact_email: str | None = None
    tax_id: str | None = None
    vat_certificate_name: str | None = None
    vat_exempt: bool | None = None
    auto_renew: bool | None = None


class PaymentMethodBody(BaseModel):
    label: str
    kind: str | None = None  # card | ach (only needed without a provider_token)
    last4: str | None = None
    provider_token: str | None = None  # "pm_..." from Stripe.js; makes the method chargeable


class PayBody(BaseModel):
    payment_method_id: int | None = None


def vat_rate_for(org: Organization) -> float:
    return get_settings().vat_rate if org.country == "IL" and not org.vat_exempt else 0.0


def _quote(seats, term, addons, include_setup, vat):
    if seats > MAX_SEATS:
        raise HTTPException(422, f"Contact TA'AL for more than {MAX_SEATS} seats.")
    try:
        return pricing.quote(seats, term, addons, include_setup=include_setup, vat_rate=vat)
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@router.get("/payments/config")
def payments_config(user: User = Depends(get_current_user)):
    """What the browser needs to collect a card. The publishable key is meant to be public; the secret key never leaves the server."""
    s = get_settings()
    return {"provider": s.payments_provider,
            "publishable_key": s.stripe_publishable_key if s.payments_provider == "stripe" else None}


@router.get("/pricing/tiers")
def tiers():
    return {"tiers": pricing.TIERS, "addons": pricing.ADDONS, "term_discounts": pricing.TERM_DISCOUNTS,
            "price_per_seat_month": pricing.PRICE_PER_SEAT_MONTH, "currency": "USD"}


@router.get("/orgs/{org_id}/quote")
def purchase_quote(org_id: int, seats: int, term_years: int = 1, addons: str = "",
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Dynamic seat and cost calculator."""
    check_org_access(user, org_id)
    org = get_org_or_404(db, org_id)
    keys = [a for a in addons.split(",") if a]
    return _quote(seats, term_years, keys, True, vat_rate_for(org))


def _next_contract_key(db: Session, tier_code: str) -> str:
    n = (db.scalar(select(func.count()).select_from(License)) or 0) + 1
    while True:
        key = f"TLV-{tier_code}-{n:03d}"
        if not db.scalar(select(License.id).where(License.contract_key == key)):
            return key
        n += 1


def _make_invoice(db: Session, org: Organization, lic: License, kind: str, q: dict, status: str, lines: list) -> Invoice:
    inv = Invoice(org_id=org.id, license_id=lic.id, number="pending", kind=kind, subtotal=q["subtotal"],
                  vat=q["vat"], total=q["total_due"], currency="USD", status=status, lines=lines)
    db.add(inv)
    db.flush()
    inv.number = f"INV-{utcnow().year}-{inv.id:05d}"
    return inv


@router.post("/orgs/{org_id}/purchases", status_code=201)
def purchase(org_id: int, body: PurchaseBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_org_manager(user, org_id)
    org = get_org_or_404(db, org_id)
    q = _quote(body.seats, body.term_years, body.addons, True, vat_rate_for(org))
    if body.department_id:
        dept = db.get(Department, body.department_id)
        if not dept or dept.org_id != org_id:
            raise HTTPException(404, "Not found.")
    if body.payment not in ("invoice", "po", "card"):
        raise HTTPException(422, "Payment must be 'invoice', 'po' or 'card'.")
    by_po = body.payment == "po"
    card_method = None
    if body.payment == "card":
        card_method = chargeable_default(db, org_id)
        if not card_method:
            raise HTTPException(422, "Add a card or bank account first, then choose pay by card.")
    if by_po and not (body.po_number or "").strip():
        raise HTTPException(422, "Enter the purchase order number.")

    tier = next(t for t in pricing.TIERS if t["key"] == q["tier"])
    today = date.today()
    lic = License(org_id=org_id, department_id=body.department_id, contract_key=_next_contract_key(db, tier["code"]),
                  tier=q["tier"], seats=body.seats, start_date=today, expiry_date=pricing.add_years(today, body.term_years),
                  term_years=body.term_years, price_per_seat_month=pricing.PRICE_PER_SEAT_MONTH,
                  setup_fee=q["setup_fee"], addons=body.addons, pending_po=by_po)
    db.add(lic)
    db.flush()
    lines = [
        {"description": f"{q['seats']} seats x ${q['price_per_seat_month']:.0f}/month x {12 * q['term_years']} months"
                        + (f" (term discount {q['term_discount_pct']}%)" if q["term_discount_pct"] else ""),
         "amount": q["saas_term_total"]},
        {"description": f"One-time setup ({q['tier_name']})", "amount": q["setup_fee"]},
    ]
    inv = _make_invoice(db, org, lic, "purchase", q, "pending_po" if by_po else "issued", lines)
    if by_po:
        db.add(PurchaseOrder(org_id=org_id, license_id=lic.id, invoice_id=inv.id, po_number=body.po_number.strip(),
                             budget_code=body.budget_code, amount=q["total_due"]))
    if card_method:
        pay = charge_invoice(db, org, inv, card_method)
        if pay.status == "failed":
            db.rollback()  # nothing is bought when the payment fails
            raise HTTPException(402, pay.error or "The payment failed.")
    log_admin(db, user, org_id, "purchase", lic.contract_key, f"{body.seats} seats, {body.term_years}y, total ${q['total_due']}")
    db.commit()
    return {"license_id": lic.id, "contract_key": lic.contract_key, "invoice_id": inv.id,
            "invoice_number": inv.number, "invoice_status": inv.status, "status": license_status(lic), "quote": q}


# ---- Renewals (Screen 6) ----

def _renewal_context(db: Session, user: User, license_id: int) -> tuple[License, Organization]:
    lic = db.get(License, license_id)
    if not lic:
        raise HTTPException(404, "Not found.")
    check_org_access(user, lic.org_id)
    return lic, get_org_or_404(db, lic.org_id)


@router.get("/licenses/{license_id}/renewal-quote")
def renewal_quote(license_id: int, term_years: int = 1, seats: int | None = None,
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lic, org = _renewal_context(db, user, license_id)
    new_seats = seats or lic.seats
    in_use = seats_used(db, lic.id)
    if new_seats < in_use:
        raise HTTPException(422, f"Seats cannot go below the {in_use} already in use.")
    q = _quote(new_seats, term_years, lic.addons, False, vat_rate_for(org))
    days = (lic.expiry_date - date.today()).days
    q.update({"current_seats": lic.seats, "days_remaining": days, "expiry_date": lic.expiry_date.isoformat(),
              "status": license_status(lic), "contract_key": lic.contract_key})
    return q


@router.post("/licenses/{license_id}/renew")
def renew(license_id: int, body: RenewBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lic, org = _renewal_context(db, user, license_id)
    require_org_manager(user, lic.org_id)
    if lic.pending_po:
        raise HTTPException(409, "This license is waiting for purchase order approval.")
    if not body.signature_name.strip():
        raise HTTPException(422, "Type your full name to sign the renewal.")
    new_seats = body.seats or lic.seats
    if new_seats < seats_used(db, lic.id):
        raise HTTPException(422, "Seats cannot go below the number already in use.")
    q = _quote(new_seats, body.term_years, lic.addons, False, vat_rate_for(org))

    start = max(lic.expiry_date, date.today())  # an early renewal adds time on top of the current term
    lic.expiry_date = pricing.add_years(start, body.term_years)
    lic.seats = new_seats
    lic.tier = q["tier"]
    lic.term_years = body.term_years
    by_po = bool((body.po_number or "").strip())
    lines = [{"description": f"Renewal: {new_seats} seats x ${q['price_per_seat_month']:.0f}/month x "
                             f"{12 * body.term_years} months", "amount": q["saas_term_total"]}]
    inv = _make_invoice(db, org, lic, "renewal", q, "pending_po" if by_po else "issued", lines)
    if by_po:
        db.add(PurchaseOrder(org_id=org.id, license_id=lic.id, invoice_id=inv.id, po_number=body.po_number.strip(),
                             budget_code=body.budget_code, amount=q["total_due"]))
    log_admin(db, user, lic.org_id, "renew", lic.contract_key,
              f"{new_seats} seats, {body.term_years}y, signed by {body.signature_name.strip()}")
    db.commit()
    return {"contract_key": lic.contract_key, "expiry_date": lic.expiry_date.isoformat(), "seats": lic.seats,
            "invoice_number": inv.number, "quote": q}


# ---- Billing and POs (Screen 5) ----

def _method_json(m: PaymentMethod) -> dict:
    return {"id": m.id, "kind": m.kind, "label": m.label, "last4": m.last4, "is_default": m.is_default,
            "chargeable": bool(m.provider_ref)}


@router.get("/orgs/{org_id}/billing")
def billing(org_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_org_access(user, org_id)
    org = get_org_or_404(db, org_id)
    methods = db.scalars(select(PaymentMethod).where(PaymentMethod.org_id == org_id)).all()
    return {
        "billing_contact_name": org.billing_contact_name, "billing_contact_email": org.billing_contact_email,
        "tax_id": org.tax_id, "vat_exempt": org.vat_exempt, "vat_certificate_name": org.vat_certificate_name,
        "auto_renew": org.auto_renew, "vat_rate": vat_rate_for(org),
        "has_vat_certificate": bool(org.vat_certificate_path),
        "payment_methods": [_method_json(m) for m in methods],
        "payments_provider": get_settings().payments_provider,
        "note": "Pay by invoice, purchase order, or card or bank debit with a saved payment method.",
    }


@router.patch("/orgs/{org_id}/billing")
def update_billing(org_id: int, body: BillingPatch, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    require_org_manager(user, org_id)
    org = get_org_or_404(db, org_id)
    changed = []
    for field in ("billing_contact_name", "billing_contact_email", "tax_id", "vat_certificate_name", "auto_renew"):
        value = getattr(body, field)
        if value is not None:
            setattr(org, field, value)
            changed.append(field)
    if body.vat_exempt is not None:
        if user.role != "platform_admin":
            raise HTTPException(403, "Only TA'AL staff can confirm a VAT exemption after checking the certificate.")
        org.vat_exempt = body.vat_exempt
        changed.append("vat_exempt")
    log_admin(db, user, org_id, "billing_change", org.name, ", ".join(changed))
    db.commit()
    return {"ok": True}


@router.post("/orgs/{org_id}/payment-methods", status_code=201)
def add_payment_method(org_id: int, body: PaymentMethodBody, user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    """Save a way to pay. With a provider_token (from Stripe.js) it can be charged. Without one, only a
    label and the last four digits are kept, for display. Full card or bank numbers are never accepted."""
    require_org_manager(user, org_id)
    org = get_org_or_404(db, org_id)
    provider_ref = None
    if body.provider_token:
        try:
            provider = payments.get_provider()
            org.payment_customer_id = provider.ensure_customer(org.id, org.name, org.payment_customer_id)
            details = provider.attach_method(org.payment_customer_id, body.provider_token)
        except payments.PaymentError as exc:
            raise HTTPException(422, str(exc))
        kind, last4, provider_ref = details.kind, details.last4, details.ref
    else:
        if body.kind not in ("card", "ach"):
            raise HTTPException(422, "Kind must be card or ach. Purchase orders are added when you buy.")
        if not body.last4 or not re.fullmatch(r"\d{4}", body.last4):
            raise HTTPException(422, "Enter only the last 4 digits. Full card or account numbers are not accepted.")
        kind, last4 = body.kind, body.last4
    first = not db.scalar(select(PaymentMethod.id).where(PaymentMethod.org_id == org_id))
    method = PaymentMethod(org_id=org_id, kind=kind, label=body.label.strip()[:120], last4=last4,
                           is_default=first, provider_ref=provider_ref)
    db.add(method)
    log_admin(db, user, org_id, "add_payment_method", f"{kind} ending {last4}")
    db.commit()
    return _method_json(method)


@router.delete("/orgs/{org_id}/payment-methods/{method_id}")
def remove_payment_method(org_id: int, method_id: int, user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)):
    require_org_manager(user, org_id)
    method = db.get(PaymentMethod, method_id)
    if not method or method.org_id != org_id:
        raise HTTPException(404, "Not found.")
    if method.provider_ref:
        try:
            payments.get_provider().detach_method(method.provider_ref)
        except payments.PaymentError:
            pass  # removing it here is what matters; it can no longer be chosen
    in_use = db.scalars(select(Payment).where(Payment.payment_method_id == method.id)).all()
    for pay in in_use:  # keep the payment history; just forget which method it used
        pay.payment_method_id = None
    db.delete(method)
    log_admin(db, user, org_id, "remove_payment_method", f"{method.kind} ending {method.last4}")
    db.commit()
    return {"ok": True}


def _invoice_json(inv: Invoice) -> dict:
    return {"id": inv.id, "number": inv.number, "kind": inv.kind, "subtotal": inv.subtotal, "vat": inv.vat,
            "total": inv.total, "currency": inv.currency, "status": inv.status, "issued_at": inv.issued_at.isoformat(),
            "paid_at": inv.paid_at.isoformat() if inv.paid_at else None}


@router.get("/orgs/{org_id}/invoices")
def invoices(org_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_org_access(user, org_id)
    rows = db.scalars(select(Invoice).where(Invoice.org_id == org_id).order_by(Invoice.issued_at.desc(), Invoice.id.desc()))
    return [_invoice_json(i) for i in rows]


@router.get("/invoices/{invoice_id}/pdf")
def invoice_pdf(invoice_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    inv = db.get(Invoice, invoice_id)
    if not inv:
        raise HTTPException(404, "Not found.")
    check_org_access(user, inv.org_id)
    org = get_org_or_404(db, inv.org_id)
    lic = db.get(License, inv.license_id) if inv.license_id else None
    lines = [
        "TA'AL Edtech Ltd.", "",
        f"Invoice: {inv.number}", f"Date: {inv.issued_at.date()}", f"Status: {inv.status}",
        f"Customer: {org.name}", f"Tax ID: {org.tax_id or '-'}",
        f"Contract: {lic.contract_key if lic else '-'}", "",
    ]
    for line in inv.lines:
        lines.append(f"{line['description']}: ${line['amount']:,.2f}")
    lines += ["", f"Subtotal: ${inv.subtotal:,.2f}", f"VAT: ${inv.vat:,.2f}", f"Total ({inv.currency}): ${inv.total:,.2f}", ""]
    lines.append(f"Paid on {inv.paid_at:%Y-%m-%d}." if inv.paid_at
                 else "Payment is by invoice, purchase order, or the saved card or bank account.")
    return Response(make_pdf(f"Invoice {inv.number}", lines), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{inv.number}.pdf"'})


def _po_json(po: PurchaseOrder) -> dict:
    return {"id": po.id, "po_number": po.po_number, "budget_code": po.budget_code, "amount": po.amount,
            "status": po.status, "created_at": po.created_at.isoformat(), "license_id": po.license_id}


@router.get("/orgs/{org_id}/purchase-orders")
def purchase_orders(org_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_org_access(user, org_id)
    rows = db.scalars(select(PurchaseOrder).where(PurchaseOrder.org_id == org_id).order_by(PurchaseOrder.id.desc()))
    return [_po_json(p) for p in rows]


@router.get("/purchase-orders/pending")
def pending_purchase_orders(user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    rows = db.scalars(select(PurchaseOrder).where(PurchaseOrder.status == "pending").order_by(PurchaseOrder.id))
    return [{**_po_json(p), "org_id": p.org_id} for p in rows]


def _decide_po(po_id: int, approve: bool, user: User, db: Session) -> dict:
    po = db.get(PurchaseOrder, po_id)
    if not po:
        raise HTTPException(404, "Not found.")
    if po.status != "pending":
        raise HTTPException(409, f"This purchase order is already {po.status}.")
    po.status = "approved" if approve else "rejected"
    po.decided_by = user.email
    lic = db.get(License, po.license_id) if po.license_id else None
    inv = db.get(Invoice, po.invoice_id) if po.invoice_id else None
    if approve:
        if lic:
            lic.pending_po = False
        if inv:
            inv.status = "issued"
    else:
        if inv:
            inv.status = "void"
        if lic and lic.pending_po:  # a rejected new purchase never becomes active
            lic.pending_po = False
            lic.expiry_date = lic.start_date - timedelta(days=1)
    log_admin(db, user, po.org_id, "approve_po" if approve else "reject_po", po.po_number)
    db.commit()
    return _po_json(po)


@router.post("/purchase-orders/{po_id}/approve")
def approve_po(po_id: int, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    return _decide_po(po_id, True, user, db)


@router.post("/purchase-orders/{po_id}/reject")
def reject_po(po_id: int, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    return _decide_po(po_id, False, user, db)


# ---- Paying an invoice, and the provider's delayed results ----

@router.post("/invoices/{invoice_id}/pay")
def pay_invoice(invoice_id: int, body: PayBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    inv = db.get(Invoice, invoice_id)
    if not inv:
        raise HTTPException(404, "Not found.")
    check_org_access(user, inv.org_id)
    require_org_manager(user, inv.org_id)
    org = get_org_or_404(db, inv.org_id)
    if inv.status == "paid":
        raise HTTPException(409, "This invoice is already paid.")
    if inv.status != "issued":
        raise HTTPException(409, f"This invoice is {inv.status.replace('_', ' ')} and cannot be paid now.")
    if body.payment_method_id:
        method = db.get(PaymentMethod, body.payment_method_id)
        if not method or method.org_id != inv.org_id:
            raise HTTPException(404, "Not found.")
    else:
        method = chargeable_default(db, inv.org_id)
    if not method or not method.provider_ref:
        raise HTTPException(422, "Choose a saved card or bank account that can be charged.")
    pay = charge_invoice(db, org, inv, method)
    log_admin(db, user, inv.org_id, "pay_invoice", inv.number, f"{pay.status} via {method.kind} ending {method.last4}")
    result = _payment_json(pay)
    db.commit()
    if pay.status == "failed":
        raise HTTPException(402, pay.error or "The payment failed.")
    return {"payment": result, "invoice": _invoice_json(inv)}


def _payment_json(p: Payment) -> dict:
    return {"id": p.id, "invoice_id": p.invoice_id, "amount": p.amount, "currency": p.currency, "status": p.status,
            "error": p.error, "created_at": p.created_at.isoformat() if p.created_at else None}


@router.get("/orgs/{org_id}/payments")
def list_payments(org_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_org_access(user, org_id)
    rows = db.scalars(select(Payment).where(Payment.org_id == org_id).order_by(Payment.id.desc()))
    return [_payment_json(p) for p in rows]


@router.post("/webhooks/stripe", include_in_schema=False)
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    """Stripe tells us when a bank debit settles or bounces. The signature proves the call is from Stripe."""
    payload = await request.body()
    secret = get_settings().stripe_webhook_secret
    if not payments.verify_stripe_signature(payload, request.headers.get("stripe-signature", ""), secret):
        raise HTTPException(400, "Bad signature.")
    try:
        event = json.loads(payload)
        kind = event["type"]
        obj = event["data"]["object"]
    except (ValueError, KeyError, TypeError):
        raise HTTPException(400, "Bad event.")
    if kind in ("payment_intent.succeeded", "payment_intent.payment_failed"):
        err = (obj.get("last_payment_error") or {}).get("message")
        settle_from_webhook(db, obj.get("id", ""), kind.endswith("succeeded"), err)
        db.commit()
    return {"received": True}
