"""Scheduled work. Run from the command line:

    python -m app.jobs daily     alerts, automatic renewals, sending alerts, uptime check  (once a day)
    python -m app.jobs uptime    one uptime check                                          (every few minutes)
    python -m app.jobs loop      stays running: uptime every 5 minutes, everything else once a day

On a server, put `daily` and `uptime` in cron, or run `loop` as its own container.
"""
import sys
import time
from datetime import date

from .db import SessionLocal
from .notify import dispatch_pending
from .renewal import run_auto_renewals
from .services import run_daily_checks
from .uptime import run_uptime_checks


def run_daily(db, today: date | None = None) -> dict:
    created = run_daily_checks(db, today)
    renewals = run_auto_renewals(db, today)  # may add renewal notices, so run before sending
    sent = dispatch_pending(db)
    uptime = run_uptime_checks(db)
    return {"created": created, "renewals": renewals, "sent": sent, "uptime_checks": len(uptime)}


def main(argv: list[str]) -> int:
    command = argv[1] if len(argv) > 1 else "daily"
    if command == "daily":
        with SessionLocal() as db:
            print(run_daily(db))
        return 0
    if command == "uptime":
        with SessionLocal() as db:
            print(run_uptime_checks(db))
        return 0
    if command == "loop":
        last_daily = None
        while True:
            try:
                with SessionLocal() as db:
                    run_uptime_checks(db)
                    if last_daily != date.today():
                        print(run_daily(db), flush=True)
                        last_daily = date.today()
            except Exception as exc:  # the database may still be starting; try again next round
                print(f"[jobs] round failed: {type(exc).__name__}: {exc}", flush=True)
            time.sleep(300)
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
