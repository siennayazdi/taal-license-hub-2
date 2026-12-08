"""Charging cards and bank accounts through a payment provider.

Full card or bank numbers never reach this server. The browser sends them straight to the provider
(Stripe.js or Stripe Elements) and hands us a token such as "pm_..."; we attach it to the organization's
customer and keep only the provider's id, the brand and the last four digits.

Two providers exist:
  * "stripe": the real thing, talking to Stripe's REST API.
  * "fake": for tests and demos. It never moves money. Tokens ending in "_decline" are declined,
    tokens ending in "_processing" behave like a bank debit that takes days to settle.
"""
import hashlib
import hmac
import time
from dataclasses import dataclass

import httpx

from .config import get_settings

_transport: httpx.BaseTransport | None = None  # tests replace this to avoid real network calls


class PaymentError(Exception):
    """The provider refused or could not be reached. The message is safe to show to the customer."""


@dataclass
class MethodDetails:
    ref: str
    kind: str  # card | ach
    brand: str
    last4: str


@dataclass
class ChargeResult:
    status: str  # succeeded | processing | failed
    ref: str | None
    error: str | None = None


def _client() -> httpx.Client:
    return httpx.Client(transport=_transport, timeout=20.0)


class FakeProvider:
    name = "fake"

    def ensure_customer(self, org_id: int, org_name: str, existing: str | None) -> str:
        return existing or f"cus_fake_{org_id}"

    def attach_method(self, customer_id: str, token: str) -> MethodDetails:
        if not token.startswith("pm_"):
            raise PaymentError("That payment token is not valid.")
        kind = "ach" if token.startswith("pm_ach") else "card"
        digits = "".join(c for c in token if c.isdigit())
        return MethodDetails(ref=token, kind=kind, brand="visa" if kind == "card" else "bank", last4=(digits[-4:] or "4242").rjust(4, "0"))

    def detach_method(self, ref: str) -> None:
        return None

    def charge(self, customer_id: str, method_ref: str, cents: int, currency: str, description: str,
               idempotency_key: str) -> ChargeResult:
        if method_ref.endswith("_decline"):
            return ChargeResult("failed", None, "Your card was declined.")
        ref = "pi_fake_" + hashlib.sha1(idempotency_key.encode()).hexdigest()[:12]
        if method_ref.endswith("_processing") or method_ref.startswith("pm_ach"):
            return ChargeResult("processing", ref)
        return ChargeResult("succeeded", ref)


class StripeProvider:
    name = "stripe"

    def __init__(self) -> None:
        s = get_settings()
        if not s.stripe_secret_key:
            raise PaymentError("Payments are not configured (missing STRIPE_SECRET_KEY).")
        self._base = s.stripe_api_base.rstrip("/")
        self._auth = (s.stripe_secret_key, "")

    def _post(self, path: str, data: dict, idempotency_key: str | None = None) -> dict:
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
        try:
            with _client() as client:
                resp = client.post(self._base + path, data=data, auth=self._auth, headers=headers)
        except httpx.HTTPError:
            raise PaymentError("The payment service could not be reached. Please try again.")
        try:
            body = resp.json()
        except ValueError:
            raise PaymentError("The payment service sent an unexpected reply.")
        if resp.status_code >= 400:
            err = body.get("error", {}) if isinstance(body, dict) else {}
            if resp.status_code == 402 or err.get("type") == "card_error":
                raise PaymentError(err.get("message") or "The payment was declined.")
            raise PaymentError("The payment service refused the request.")
        return body

    def ensure_customer(self, org_id: int, org_name: str, existing: str | None) -> str:
        if existing:
            return existing
        body = self._post("/v1/customers", {"name": org_name, "metadata[org_id]": str(org_id)},
                          idempotency_key=f"customer-org-{org_id}")
        return body["id"]

    def attach_method(self, customer_id: str, token: str) -> MethodDetails:
        if not token.startswith("pm_"):
            raise PaymentError("That payment token is not valid.")
        body = self._post(f"/v1/payment_methods/{token}/attach", {"customer": customer_id})
        if body.get("type") == "us_bank_account":
            detail = body.get("us_bank_account", {})
            return MethodDetails(body["id"], "ach", detail.get("bank_name") or "bank", detail.get("last4", "0000"))
        detail = body.get("card", {})
        return MethodDetails(body["id"], "card", detail.get("brand", "card"), detail.get("last4", "0000"))

    def detach_method(self, ref: str) -> None:
        self._post(f"/v1/payment_methods/{ref}/detach", {})

    def charge(self, customer_id: str, method_ref: str, cents: int, currency: str, description: str,
               idempotency_key: str) -> ChargeResult:
        data = {"amount": str(cents), "currency": currency.lower(), "customer": customer_id,
                "payment_method": method_ref, "off_session": "true", "confirm": "true",
                "description": description}
        try:
            body = self._post("/v1/payment_intents", data, idempotency_key=idempotency_key)
        except PaymentError as exc:
            return ChargeResult("failed", None, str(exc))
        status = body.get("status")
        if status == "succeeded":
            return ChargeResult("succeeded", body["id"])
        if status == "processing":  # bank debits settle in a few days; the webhook finishes the job
            return ChargeResult("processing", body["id"])
        return ChargeResult("failed", body.get("id"), "The payment needs extra confirmation from the customer.")


def get_provider():
    name = get_settings().payments_provider
    if name == "stripe":
        return StripeProvider()
    if name == "fake":
        return FakeProvider()
    raise PaymentError(f"Unknown payments provider: {name}")


def to_cents(amount: float) -> int:
    return int(round(amount * 100))


def verify_stripe_signature(payload: bytes, header: str, secret: str, tolerance: int = 300,
                            now: float | None = None) -> bool:
    """Check Stripe's 'Stripe-Signature' header: t=<unix>,v1=<hex hmac of "t.payload">."""
    if not secret or not header:
        return False
    parts = dict(p.split("=", 1) for p in header.split(",") if "=" in p)
    try:
        stamp = int(parts.get("t", ""))
    except ValueError:
        return False
    if abs((now or time.time()) - stamp) > tolerance:
        return False
    expected = hmac.new(secret.encode(), f"{stamp}.".encode() + payload, hashlib.sha256).hexdigest()
    candidates = [v for k, v in (p.split("=", 1) for p in header.split(",") if "=" in p) if k == "v1"]
    return any(hmac.compare_digest(expected, c) for c in candidates)
