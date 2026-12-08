"""Uptime monitoring: ping the addresses in UPTIME_TARGETS and keep the results.

Run `python -m app.jobs uptime` every minute or five from a scheduler (the jobs loop does this too).
The reported percentage is simply the share of checks that succeeded in the window, and the number of
checks is always shown with it, so a figure based on a few checks is not mistaken for a long record.
"""
import time
from datetime import timedelta

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import UptimeCheck, utcnow

_transport: httpx.BaseTransport | None = None  # tests replace this
KEEP_DAYS = 120


def targets() -> list[str]:
    return [t.strip() for t in get_settings().uptime_targets.split(",") if t.strip()]


def run_uptime_checks(db: Session) -> list[dict]:
    results = []
    for url in targets():
        started = time.monotonic()
        status, error = None, None
        try:
            with httpx.Client(transport=_transport, timeout=10.0, follow_redirects=True) as client:
                status = client.get(url).status_code
        except httpx.HTTPError as exc:
            error = type(exc).__name__
        ms = int((time.monotonic() - started) * 1000)
        ok = status is not None and status < 400
        db.add(UptimeCheck(target=url[:300], ok=ok, status_code=status, latency_ms=ms, error=error))
        results.append({"target": url, "ok": ok, "status_code": status, "latency_ms": ms, "error": error})
    db.execute(delete(UptimeCheck).where(UptimeCheck.at < utcnow() - timedelta(days=KEEP_DAYS)))
    db.commit()
    return results


def uptime_summary(db: Session, days: int = 30) -> dict:
    since = utcnow() - timedelta(days=days)
    total = db.scalar(select(func.count()).select_from(UptimeCheck).where(UptimeCheck.at >= since)) or 0
    if not total:
        return {"monitored": False, "uptime_pct": None, "checks": 0, "window_days": days, "since": None,
                "last_check_at": None, "last_ok": None}
    ok = db.scalar(select(func.count()).select_from(UptimeCheck).where(UptimeCheck.at >= since, UptimeCheck.ok.is_(True))) or 0
    first = db.scalar(select(func.min(UptimeCheck.at)).where(UptimeCheck.at >= since))
    last = db.scalar(select(UptimeCheck).order_by(UptimeCheck.at.desc(), UptimeCheck.id.desc()).limit(1))
    return {"monitored": True, "uptime_pct": round(ok * 100 / total, 2), "checks": total, "window_days": days,
            "since": first.isoformat(), "last_check_at": last.at.isoformat(), "last_ok": last.ok}
