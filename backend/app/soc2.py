"""A checklist of SOC 2 controls to work through and keep evidence for.

This tracks TA'AL's own progress. Only an independent auditor can issue a SOC 2 report, so nothing here
ever says "certified" or "compliant"; the best state it reports is "all controls verified internally".
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Soc2Control

STATUSES = ("not_started", "in_progress", "implemented", "verified")

CONTROLS = [
    ("CC1.1", "Control environment", "Security responsibilities are assigned to named people"),
    ("CC1.2", "Control environment", "New staff are screened and sign a confidentiality agreement"),
    ("CC2.1", "Communication", "Security policies are written and shared with staff"),
    ("CC3.1", "Risk assessment", "A risk assessment is done and reviewed every year"),
    ("CC4.1", "Monitoring", "Controls are reviewed on a schedule and findings are tracked"),
    ("CC5.1", "Control activities", "Changes to code go through review before release"),
    ("CC6.1", "Access control", "Access is by individual account with the least access needed"),
    ("CC6.2", "Access control", "Starters and leavers are added and removed within one working day"),
    ("CC6.3", "Access control", "Multi-factor sign-in is required for staff and admin accounts"),
    ("CC6.6", "Access control", "Traffic to the service is encrypted and the network is restricted"),
    ("CC6.7", "Access control", "Data is encrypted at rest, and keys are stored securely"),
    ("CC7.1", "System operations", "Servers and dependencies are scanned for known weaknesses"),
    ("CC7.2", "System operations", "Security events and errors are logged and alerts are set up"),
    ("CC7.3", "System operations", "An incident response plan exists and has been practiced"),
    ("CC8.1", "Change management", "Releases are tested, approved and can be rolled back"),
    ("CC9.1", "Risk mitigation", "Vendors that handle customer data are reviewed"),
    ("A1.1", "Availability", "Uptime is monitored and capacity is reviewed"),
    ("A1.2", "Availability", "Backups run daily and a restore has been tested"),
    ("C1.1", "Confidentiality", "Customer data is classified, and retention and deletion rules are followed"),
    ("P1.1", "Privacy", "A privacy notice is published and data requests have an owner"),
]


def ensure_controls(db: Session) -> None:
    have = set(db.scalars(select(Soc2Control.code)))
    for code, category, title in CONTROLS:
        if code not in have:
            db.add(Soc2Control(code=code, category=category, title=title))
    db.commit()


def summarize(db: Session) -> dict:
    ensure_controls(db)
    rows = db.scalars(select(Soc2Control)).all()
    counts = {s: 0 for s in STATUSES}
    for r in rows:
        counts[r.status] = counts.get(r.status, 0) + 1
    total = len(rows)
    done = counts["implemented"] + counts["verified"]
    if counts["verified"] == total:
        state = "all controls verified internally"
    elif counts["in_progress"] or done:
        state = "in progress"
    else:
        state = "not started"
    return {"state": state, "total": total, "counts": counts, "implemented_or_verified": done,
            "note": "This tracks internal progress. It is not a SOC 2 report; only an independent auditor can issue one."}
