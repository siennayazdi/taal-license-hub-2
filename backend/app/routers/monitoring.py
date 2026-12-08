"""Dashboard (Screen 1), utilization (4), audit log and SLA (7), alert rules (8), admin log, daily job
and the integration endpoints the client's developer calls."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import ada_text
from ..db import get_db
from ..notify import dispatch_pending, send_sos
from ..models import (
    ActivityEvent, AdaEvent, AdminAction, AlertRule, Department, License, Notification, NotificationDelivery, SeatAssignment,
    SosContact, User, Worker, utcnow,
)
from ..pdf import make_pdf
from ..security import (
    check_org_access, get_current_user, require_integration_key, require_org_manager, require_platform_admin,
)
from ..services import (
    get_org_or_404, idle_threshold, is_idle, license_status, log_admin, log_ada, record_activity,
    run_daily_checks, seats_used,
)

router = APIRouter(prefix="/api", tags=["monitoring"])


# ---- Screen 1: portfolio dashboard ----

@router.get("/orgs/{org_id}/portfolio")
def portfolio(org_id: int, department_id: int | None = None, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    check_org_access(user, org_id)
    query = select(License).where(License.org_id == org_id).order_by(License.expiry_date)
    if department_id:
        query = query.where(License.department_id == department_id)
    licenses = db.scalars(query).all()
    depts = {d.id: d.name for d in db.scalars(select(Department).where(Department.org_id == org_id))}
    today = date.today()

    rows, total, assigned, annual, soonest = [], 0, 0, 0.0, None
    for lic in licenses:
        status = license_status(lic, today)
        used = seats_used(db, lic.id)
        rows.append({"id": lic.id, "contract_key": lic.contract_key, "department": depts.get(lic.department_id),
                     "department_id": lic.department_id, "tier": lic.tier, "seats": lic.seats, "seats_used": used,
                     "expiry_date": lic.expiry_date.isoformat(), "status": status})
        if status in ("active", "expiring"):
            total += lic.seats
            assigned += used
            annual += lic.seats * lic.price_per_seat_month * 12
            days = (lic.expiry_date - today).days
            soonest = days if soonest is None else min(soonest, days)
    return {
        "kpis": {"total_seats": total, "assigned_seats": assigned, "buffer_seats": total - assigned,
                 "days_to_expiration": soonest, "annual_recurring_investment": round(annual, 2), "currency": "USD"},
        "licenses": rows,
    }


# ---- Screen 4: utilization ----

@router.get("/orgs/{org_id}/utilization")
def utilization(org_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_org_access(user, org_id)
    threshold = idle_threshold(db, org_id)
    licenses = {l.id: l for l in db.scalars(select(License).where(License.org_id == org_id))}
    live_ids = {i for i, l in licenses.items() if license_status(l) in ("active", "expiring")}
    total = sum(licenses[i].seats for i in live_ids)

    rows = db.execute(
        select(SeatAssignment, Worker).join(Worker, Worker.id == SeatAssignment.worker_id)
        .where(Worker.org_id == org_id, SeatAssignment.revoked_at.is_(None))
    ).all()
    assigned = idle_rows = 0
    idle_list = []
    for seat, worker in rows:
        if seat.license_id not in live_ids:
            continue
        assigned += 1
        if is_idle(worker, seat.assigned_at, threshold):
            idle_rows += 1
            last = worker.last_active_at or seat.assigned_at
            idle_list.append({"seat_id": seat.id, "worker_id": worker.id, "worker": worker.name,
                              "job_role": worker.job_role, "contract_key": licenses[seat.license_id].contract_key,
                              "last_active_at": worker.last_active_at.isoformat() if worker.last_active_at else None,
                              "days_idle": (utcnow() - last).days})
    idle_list.sort(key=lambda r: -r["days_idle"])
    active = assigned - idle_rows

    now = utcnow()
    start = (now - timedelta(hours=23)).replace(minute=0, second=0, microsecond=0)
    buckets = [{"hour": (start + timedelta(hours=i)).isoformat(), "logins": 0, "steps": 0} for i in range(24)]
    depts = {d.id: d.name for d in db.scalars(select(Department).where(Department.org_id == org_id))}
    workers = {w.id: w for w in db.scalars(select(Worker).where(Worker.org_id == org_id))}
    by_dept: dict[str, set] = {}
    for ev in db.scalars(select(ActivityEvent).where(ActivityEvent.org_id == org_id, ActivityEvent.at >= start)):
        idx = int((ev.at - start).total_seconds() // 3600)
        if 0 <= idx < 24:
            buckets[idx]["logins" if ev.kind == "login" else "steps"] += 1
        w = workers.get(ev.worker_id)
        name = depts.get(w.department_id) if w else None
        by_dept.setdefault(name or "No department", set()).add(ev.worker_id)

    return {
        "total_seats": total, "assigned_seats": assigned, "active_seats": active, "idle_seats": idle_rows,
        "utilization_pct": round(active * 100 / total) if total else 0, "idle_days": threshold,
        "idle_seats_list": idle_list, "timeline": buckets,
        "by_department": [{"department": k, "active_workers": len(v)} for k, v in sorted(by_dept.items())],
    }


# ---- Screen 7: ADA audit log and SLA ----

def _ada_json(e: AdaEvent, worker_names: dict) -> dict:
    return {"id": e.id, "kind": e.kind, "detail": e.detail, "at": e.at.isoformat(), "sample": e.sample,
            "worker": worker_names.get(e.worker_id)}


@router.get("/orgs/{org_id}/ada-events")
def ada_events(org_id: int, limit: int = 200, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_org_access(user, org_id)
    names = {w.id: w.name for w in db.scalars(select(Worker).where(Worker.org_id == org_id))}
    rows = db.scalars(select(AdaEvent).where(AdaEvent.org_id == org_id).order_by(AdaEvent.at.desc())
                      .limit(min(max(limit, 1), 1000)))
    return [_ada_json(e, names) for e in rows]


@router.get("/orgs/{org_id}/ada-report.pdf")
def ada_report(org_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """A record of assistance events. The wording carries a draft notice until a lawyer has approved it (app/ada_text.py)."""
    check_org_access(user, org_id)
    org = get_org_or_404(db, org_id)
    names = {w.id: w.name for w in db.scalars(select(Worker).where(Worker.org_id == org_id))}
    events = db.scalars(select(AdaEvent).where(AdaEvent.org_id == org_id).order_by(AdaEvent.at)).all()
    text = ada_text.wording()
    lines = [f"Organization: {org.name}", f"Generated: {utcnow():%Y-%m-%d %H:%M} UTC",
             f"Events listed: {len(events)}", "", *text["paragraphs"], text["status_line"], ""]
    if any(e.sample for e in events):
        lines += ["SAMPLE DATA: events marked [sample] are demonstration data, not real worker activity.", ""]
    for e in events:
        tag = " [sample]" if e.sample else ""
        lines.append(f"{e.at:%Y-%m-%d %H:%M}  {e.kind}  {names.get(e.worker_id, '-')}{tag}  {e.detail}"[:110])
    return Response(make_pdf("Assistance event report", lines), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="assistance-report.pdf"'})


# ---- Screen 8: alert rules ----

class RulePatch(BaseModel):
    id: int
    enabled: bool | None = None
    threshold: int | None = None
    email: bool | None = None
    in_app: bool | None = None
    sms: bool | None = None
    whatsapp: bool | None = None


class SosBody(BaseModel):
    name: str
    email: str | None = None
    phone: str | None = None
    via_sms: bool = True
    via_email: bool = True
    via_whatsapp: bool = True


class RulesBody(BaseModel):
    rules: list[RulePatch] = []
    sos_contacts: list[SosBody] | None = None


def _rule_json(r: AlertRule) -> dict:
    return {"id": r.id, "kind": r.kind, "threshold": r.threshold, "enabled": r.enabled,
            "email": r.email, "in_app": r.in_app, "sms": r.sms, "whatsapp": r.whatsapp}


@router.get("/orgs/{org_id}/alert-rules")
def alert_rules(org_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_org_access(user, org_id)
    rules = db.scalars(select(AlertRule).where(AlertRule.org_id == org_id).order_by(AlertRule.kind, AlertRule.id.desc()))
    contacts = db.scalars(select(SosContact).where(SosContact.org_id == org_id))
    return {"rules": [_rule_json(r) for r in rules],
            "sos_contacts": [{"id": c.id, "name": c.name, "email": c.email, "phone": c.phone, "via_sms": c.via_sms,
                              "via_email": c.via_email, "via_whatsapp": c.via_whatsapp} for c in contacts],
            "delivery_note": "Alerts are shown here and also sent by email, SMS and WhatsApp when those services are set up."}


@router.put("/orgs/{org_id}/alert-rules")
def save_alert_rules(org_id: int, body: RulesBody, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    require_org_manager(user, org_id)
    for patch in body.rules:
        rule = db.get(AlertRule, patch.id)
        if not rule or rule.org_id != org_id:
            raise HTTPException(404, "Not found.")
        if patch.threshold is not None:
            if patch.threshold < 1 or (rule.kind == "capacity" and patch.threshold > 100):
                raise HTTPException(422, "Threshold is out of range.")
            rule.threshold = patch.threshold
        for field in ("enabled", "email", "in_app", "sms", "whatsapp"):
            value = getattr(patch, field)
            if value is not None:
                setattr(rule, field, value)
    if body.sos_contacts is not None:
        for old in db.scalars(select(SosContact).where(SosContact.org_id == org_id)):
            db.delete(old)
        for c in body.sos_contacts:
            db.add(SosContact(org_id=org_id, **c.model_dump()))
    log_admin(db, user, org_id, "alert_rules_change", "alert rules")
    db.commit()
    return alert_rules(org_id, user, db)


@router.get("/orgs/{org_id}/notifications")
def notifications(org_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_org_access(user, org_id)
    rows = db.scalars(select(Notification).where(Notification.org_id == org_id)
                      .order_by(Notification.created_at.desc(), Notification.id.desc()).limit(100))
    return [{"id": n.id, "kind": n.kind, "message": n.message, "channels": n.channels,
             "created_at": n.created_at.isoformat(), "read": n.read} for n in rows]


@router.post("/notifications/{notification_id}/read")
def mark_read(notification_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.get(Notification, notification_id)
    if not n:
        raise HTTPException(404, "Not found.")
    check_org_access(user, n.org_id)
    n.read = True
    db.commit()
    return {"ok": True}


@router.post("/jobs/daily-checks")
def daily_checks(user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    created = run_daily_checks(db)
    return {"created": created, "sent": dispatch_pending(db)}


@router.post("/jobs/run-all")
def run_all_jobs(user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    """Everything the daily scheduler does: alerts, automatic renewals, sending alerts, an uptime check."""
    from ..jobs import run_daily
    return run_daily(db)


@router.get("/orgs/{org_id}/deliveries")
def deliveries(org_id: int, limit: int = 100, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """What was sent (or skipped, or failed) on each channel."""
    require_org_manager(user, org_id)
    rows = db.scalars(select(NotificationDelivery).where(NotificationDelivery.org_id == org_id)
                      .order_by(NotificationDelivery.id.desc()).limit(min(max(limit, 1), 500)))
    return [{"id": d.id, "notification_id": d.notification_id, "channel": d.channel, "recipient": d.recipient,
             "status": d.status, "detail": d.detail, "at": d.at.isoformat()} for d in rows]


# ---- Admin activity log ----

@router.get("/orgs/{org_id}/admin-log")
def admin_log(org_id: int, limit: int = 200, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_org_manager(user, org_id)
    rows = db.scalars(select(AdminAction).where(AdminAction.org_id == org_id).order_by(AdminAction.id.desc())
                      .limit(min(max(limit, 1), 1000)))
    return [{"id": a.id, "at": a.at.isoformat(), "user": a.user_email, "action": a.action, "target": a.target,
             "details": a.details} for a in rows]


# ---- Integration hooks for the client's developer (use X-Integration-Key) ----

def _find_worker(db: Session, worker_id: int | None, device_id: str | None) -> Worker:
    worker = None
    if worker_id:
        worker = db.get(Worker, worker_id)
    elif device_id:
        worker = db.scalar(select(Worker).where(Worker.device_id == device_id))
    if not worker:
        raise HTTPException(404, "Worker not found.")
    return worker


@router.get("/integration/entitlement", dependencies=[Depends(require_integration_key)])
def entitlement(worker_id: int | None = None, device_id: str | None = None, db: Session = Depends(get_db)):
    """Does this worker have an active seat? An expired license gives a read-only view."""
    worker = _find_worker(db, worker_id, device_id)
    seat = db.scalar(select(SeatAssignment).where(SeatAssignment.worker_id == worker.id,
                                                  SeatAssignment.revoked_at.is_(None)))
    if not seat:
        return {"has_active_seat": False, "read_only": False, "reason": "no_seat"}
    lic = db.get(License, seat.license_id)
    status = license_status(lic)
    return {"has_active_seat": status in ("active", "expiring"), "read_only": status == "expired",
            "license_status": status, "contract_key": lic.contract_key, "expiry_date": lic.expiry_date.isoformat()}


class ActivityBody(BaseModel):
    worker_id: int | None = None
    device_id: str | None = None
    kind: str = "login"  # login | step_completed


@router.post("/integration/activity", dependencies=[Depends(require_integration_key)])
def activity(body: ActivityBody, db: Session = Depends(get_db)):
    if body.kind not in ("login", "step_completed"):
        raise HTTPException(422, "Kind must be login or step_completed.")
    worker = _find_worker(db, body.worker_id, body.device_id)
    record_activity(db, worker, body.kind)
    db.commit()
    return {"ok": True}


class AdaBody(BaseModel):
    worker_id: int | None = None
    device_id: str | None = None
    kind: str  # step_guidance | ai_pacing | whatsapp_sos
    detail: str = ""


@router.post("/integration/ada-event", dependencies=[Depends(require_integration_key)])
def ada_event(body: AdaBody, db: Session = Depends(get_db)):
    if body.kind not in ("step_guidance", "ai_pacing", "whatsapp_sos"):
        raise HTTPException(422, "Unknown event kind.")
    worker = _find_worker(db, body.worker_id, body.device_id)
    log_ada(db, worker.org_id, body.kind, worker.id, body.detail)
    sent = None
    if body.kind == "whatsapp_sos":
        org = get_org_or_404(db, worker.org_id)
        sent = send_sos(db, org, worker.name, body.detail or None)
    db.commit()
    return {"ok": True, **({"sos": sent} if sent else {})}
