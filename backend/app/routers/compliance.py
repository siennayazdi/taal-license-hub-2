"""Uptime and SOC 2 status (Screen 7), the SOC 2 checklist, and VAT certificate files (Screen 5)."""
import re
import uuid
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import ada_text, soc2, uptime
from ..config import get_settings
from ..db import get_db
from ..models import Soc2Control, UptimeCheck, User, utcnow
from ..security import check_org_access, get_current_user, require_org_manager, require_platform_admin
from ..services import get_org_or_404, log_admin

router = APIRouter(prefix="/api", tags=["compliance"])


@router.get("/orgs/{org_id}/sla")
def sla(org_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Real uptime numbers when monitoring is running, and honest SOC 2 progress. Never claims a certification."""
    check_org_access(user, org_id)
    up = uptime.uptime_summary(db)
    controls = soc2.summarize(db)
    return {
        "uptime_monitored": up["monitored"], "uptime_pct": up["uptime_pct"], "uptime": up,
        "soc2": controls["state"], "soc2_detail": controls,
        "ada_wording": {k: v for k, v in ada_text.wording().items() if k != "paragraphs"},
        "note": ("Uptime is the share of checks that succeeded over the last 30 days; the number of checks is shown with it."
                 if up["monitored"] else "Uptime monitoring has no results yet, so no availability figure is shown.")
                + " " + controls["note"],
    }


@router.get("/uptime")
def uptime_detail(days: int = 30, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    days = min(max(days, 1), 120)
    recent = db.scalars(select(UptimeCheck).order_by(UptimeCheck.at.desc(), UptimeCheck.id.desc()).limit(50)).all()
    return {"summary": uptime.uptime_summary(db, days), "targets": uptime.targets(),
            "recent": [{"target": c.target, "ok": c.ok, "status_code": c.status_code, "latency_ms": c.latency_ms,
                        "error": c.error, "at": c.at.isoformat()} for c in recent]}


@router.post("/uptime/check")
def uptime_check_now(user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    return {"results": uptime.run_uptime_checks(db)}


def _control_json(c: Soc2Control) -> dict:
    return {"id": c.id, "code": c.code, "category": c.category, "title": c.title, "status": c.status,
            "owner": c.owner, "evidence_url": c.evidence_url, "notes": c.notes, "updated_at": c.updated_at.isoformat()}


@router.get("/soc2/controls")
def soc2_controls(user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    summary = soc2.summarize(db)
    rows = db.scalars(select(Soc2Control).order_by(Soc2Control.id)).all()
    return {"summary": summary, "controls": [_control_json(c) for c in rows]}


class ControlPatch(BaseModel):
    status: str | None = None
    owner: str | None = None
    evidence_url: str | None = None
    notes: str | None = None


@router.patch("/soc2/controls/{control_id}")
def soc2_update(control_id: int, body: ControlPatch, user: User = Depends(require_platform_admin),
                db: Session = Depends(get_db)):
    soc2.ensure_controls(db)
    c = db.get(Soc2Control, control_id)
    if not c:
        raise HTTPException(404, "Not found.")
    if body.status is not None:
        if body.status not in soc2.STATUSES:
            raise HTTPException(422, f"Status must be one of: {', '.join(soc2.STATUSES)}.")
        c.status = body.status
    if body.evidence_url is not None:
        if body.evidence_url and not re.match(r"^https?://", body.evidence_url):
            raise HTTPException(422, "Evidence must be a web link starting with http:// or https://.")
        c.evidence_url = body.evidence_url or None
    if body.owner is not None:
        c.owner = body.owner.strip()[:200] or None
    if body.notes is not None:
        c.notes = body.notes.strip() or None
    if c.status == "verified" and not c.evidence_url:
        raise HTTPException(422, "A control can only be marked verified when an evidence link is attached.")
    c.updated_at = utcnow()
    log_admin(db, user, None, "soc2_control", c.code, c.status)
    db.commit()
    return _control_json(c)


# ---- VAT exemption certificate files ----

_MAGIC = ((b"%PDF-", ".pdf", "application/pdf"), (b"\x89PNG\r\n\x1a\n", ".png", "image/png"),
          (b"\xff\xd8\xff", ".jpg", "image/jpeg"))


def _vat_dir(org_id: int) -> Path:
    return Path(get_settings().upload_dir).resolve() / "vat" / str(org_id)


def _clean_name(name: str | None) -> str:
    base = re.sub(r"[\x00-\x1f\\/]", "", (name or "certificate").split("/")[-1].split("\\")[-1]).strip()
    return base[:200] or "certificate"


@router.post("/orgs/{org_id}/vat-certificate", status_code=201)
async def upload_vat_certificate(org_id: int, file: UploadFile, user: User = Depends(get_current_user),
                                 db: Session = Depends(get_db)):
    require_org_manager(user, org_id)
    org = get_org_or_404(db, org_id)
    limit = get_settings().max_upload_bytes
    data = await file.read(limit + 1)
    if not data:
        raise HTTPException(422, "The file is empty.")
    if len(data) > limit:
        raise HTTPException(413, f"The file is too large. The limit is {limit // (1024 * 1024)} MB.")
    kind = next(((ext, mime) for magic, ext, mime in _MAGIC if data.startswith(magic)), None)
    if not kind:
        raise HTTPException(415, "Upload a PDF, PNG or JPG file.")  # judged by content, not by the file name
    folder = _vat_dir(org_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}{kind[0]}"
    path.write_bytes(data)
    old = org.vat_certificate_path
    org.vat_certificate_path = str(path)
    org.vat_certificate_name = _clean_name(file.filename)
    if old and Path(old).is_file() and Path(old).resolve().parent == folder:
        Path(old).unlink()
    log_admin(db, user, org_id, "upload_vat_certificate", org.vat_certificate_name, f"{len(data)} bytes")
    db.commit()
    return {"name": org.vat_certificate_name, "size": len(data), "type": kind[1]}


def _stored_certificate(org_id: int, db: Session):
    org = get_org_or_404(db, org_id)
    path = Path(org.vat_certificate_path) if org.vat_certificate_path else None
    if not path or not path.is_file() or path.resolve().parent != _vat_dir(org_id):
        raise HTTPException(404, "No certificate file has been uploaded.")
    return org, path


@router.get("/orgs/{org_id}/vat-certificate")
def download_vat_certificate(org_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_org_access(user, org_id)
    org, path = _stored_certificate(org_id, db)
    data = path.read_bytes()
    mime = next((m for magic, _e, m in _MAGIC if data.startswith(magic)), "application/octet-stream")
    return Response(data, media_type=mime, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(org.vat_certificate_name or 'certificate')}",
        "X-Content-Type-Options": "nosniff"})


@router.delete("/orgs/{org_id}/vat-certificate")
def delete_vat_certificate(org_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_org_manager(user, org_id)
    org = get_org_or_404(db, org_id)
    if org.vat_certificate_path and Path(org.vat_certificate_path).is_file():
        Path(org.vat_certificate_path).unlink()
    org.vat_certificate_path = None
    org.vat_certificate_name = None
    log_admin(db, user, org_id, "delete_vat_certificate", org.name)
    db.commit()
    return {"ok": True}
