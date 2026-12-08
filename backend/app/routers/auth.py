from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..notify import send_email
from ..models import LoginAttempt, Organization, PasswordToken, TaalAccountLink, User, utcnow
from ..security import (
    COOKIE_NAME, SESSION_HOURS, create_session_token, get_current_user, hash_password, hash_token,
    new_token, require_org_manager, validate_password_rule, verify_password,
)
from ..services import log_admin
from ..taal import connector

router = APIRouter(prefix="/api", tags=["auth"])

MAX_FAILED_ATTEMPTS = 5
WINDOW_MINUTES = 15
INVITE_HOURS = 72
RESET_HOURS = 1


class LoginBody(BaseModel):
    username: str = ""  # TA'AL editor username (AUTH_MODE=taal)
    email: str = ""     # hub email (AUTH_MODE=local); also accepted as the username
    password: str


class PasswordBody(BaseModel):
    token: str
    password: str


class EmailBody(BaseModel):
    email: str


def user_json(user: User, db: Session) -> dict:
    org = db.get(Organization, user.org_id) if user.org_id else None
    return {"id": user.id, "email": user.email, "name": user.name, "role": user.role,
            "org_id": user.org_id, "org_name": org.name if org else None}


def _check_lockout(db: Session, key: str) -> None:
    window_start = utcnow() - timedelta(minutes=WINDOW_MINUTES)
    failures = db.scalars(
        select(LoginAttempt).where(LoginAttempt.email == key, LoginAttempt.succeeded.is_(False),
                                   LoginAttempt.at >= window_start).order_by(LoginAttempt.at)
    ).all()
    if len(failures) >= MAX_FAILED_ATTEMPTS:
        unlock_at = failures[-MAX_FAILED_ATTEMPTS].at + timedelta(minutes=WINDOW_MINUTES)
        minutes = max(1, int((unlock_at - utcnow()).total_seconds() // 60) + 1)
        raise HTTPException(429, f"Too many attempts. Try again in {minutes} minutes.")


def _record(db: Session, key: str, ok: bool) -> None:
    db.add(LoginAttempt(email=key, succeeded=ok))
    db.commit()


def _taal_user(db: Session, editor: dict) -> User:
    """Create or update the hub user for a TA'AL editor. TA'AL is the source of truth for name, email and role:
    ADMIN editors are TA'AL staff (see every site); other editors see the sites TA'AL assigns them (stored in
    taal_site_ids, refreshed on every sign-in), plus a hub organization if one was set up for them."""
    user = db.scalar(select(User).where(User.taal_editor_id == editor["id"]))
    if not user and editor["email"]:  # a hub user created earlier with the same email takes over this editor
        user = db.scalar(select(User).where(User.email == editor["email"], User.taal_editor_id.is_(None)))
    if user and not user.active:
        raise HTTPException(403, "This account has been deactivated in the hub. Ask TA'AL staff.")

    if editor["role"] == "ADMIN":
        role, org_id = "platform_admin", None
    else:
        org_ids = sorted(set(db.scalars(select(TaalAccountLink.org_id)
                                        .where(TaalAccountLink.taal_account_id.in_(editor["site_ids"] or [""])))))
        if user and user.org_id:  # added to an organization in the hub (Users page), or signed in before
            keep = user.org_id
        else:
            keep = org_ids[0] if org_ids else None  # no hub organization: they still see their own TA'AL sites
        role, org_id = (user.role if user and user.role in ("org_admin", "job_coach") else "org_admin"), keep

    email = editor["email"] or f"taal-editor-{editor['id']}"
    if not user:
        user = User(email=email, name=editor["name"], role=role, org_id=org_id, password_hash=None)
        db.add(user)
    elif email != user.email and db.scalar(select(User.id).where(User.email == email, User.id != user.id)):
        email = user.email  # another hub user already has that email; keep the old one rather than clash
    user.taal_editor_id, user.name, user.email, user.role, user.org_id = editor["id"], editor["name"], email, role, org_id
    user.taal_site_ids = editor["site_ids"]
    db.commit()
    return user


@router.get("/auth/config")
def auth_config():
    """Public: tells the sign-in page which kind of account to ask for."""
    return {"mode": get_settings().auth_mode}


@router.post("/auth/login")
def login(body: LoginBody, response: Response, db: Session = Depends(get_db)):
    if get_settings().auth_mode == "taal":
        name = (body.username or body.email).strip()
        key = "taal:" + name.lower()
        _check_lockout(db, key)
        try:
            editor = connector.editor_login(name, body.password) if name and body.password else None
        except connector.EditorRejected:
            editor = None
        except connector.TaalUnavailable as exc:
            raise HTTPException(503, str(exc))
        _record(db, key, bool(editor))
        if not editor:
            raise HTTPException(401, "TA'AL username or password is incorrect.")
        user = _taal_user(db, editor)
    else:
        email = (body.email or body.username).strip().lower()
        _check_lockout(db, email)
        user = db.scalar(select(User).where(User.email == email))
        ok = bool(user and user.active and verify_password(body.password, user.password_hash))
        _record(db, email, ok)
        if not ok:
            raise HTTPException(401, "Email or password is incorrect.")

    token = create_session_token(user)
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax",
                        secure=get_settings().cookie_secure, max_age=SESSION_HOURS * 3600, path="/")
    return {"user": user_json(user, db)}


@router.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/auth/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return user_json(user, db)


def issue_token(db: Session, user: User, purpose: str) -> str:
    """Store only a hash of the token. The raw value is emailed to the user. If email is not set up (or fails),
    the link is printed in the server log instead so an admin can pass it on."""
    token = new_token()
    hours = INVITE_HOURS if purpose == "invite" else RESET_HOURS
    db.add(PasswordToken(user_id=user.id, token_hash=hash_token(token), purpose=purpose,
                         expires_at=utcnow() + timedelta(hours=hours)))
    db.commit()
    link = f"{get_settings().app_base_url}/set-password?token={token}"
    if purpose == "invite":
        subject, intro = "You are invited to TA'AL License Hub", "You have been invited to TA'AL License Hub. Choose a password here:"
    else:
        subject, intro = "Reset your TA'AL License Hub password", "Someone asked to reset your password. If it was you, choose a new one here:"
    outcome = send_email(user.email, subject,
                         f"Hello {user.name},\n\n{intro}\n{link}\n\nThis link works for {hours} hours and can be used once.\n")
    if outcome.status != "sent":
        print(f"[email not sent: {outcome.detail}] {purpose} link for {user.email}: {link}", flush=True)
    return token


def use_token(db: Session, raw: str, purposes: tuple[str, ...], password: str) -> User:
    validate_password_rule(password)
    row = db.scalar(select(PasswordToken).where(PasswordToken.token_hash == hash_token(raw)))
    if not row or row.purpose not in purposes or row.used_at is not None or row.expires_at < utcnow():
        raise HTTPException(400, "This link is invalid or has expired.")
    user = db.get(User, row.user_id)
    user.password_hash = hash_password(password)
    row.used_at = utcnow()
    db.commit()
    return user


@router.post("/auth/accept-invite")
def accept_invite(body: PasswordBody, db: Session = Depends(get_db)):
    use_token(db, body.token, ("invite",), body.password)
    return {"ok": True}


@router.post("/auth/reset-password")
def reset_password(body: PasswordBody, db: Session = Depends(get_db)):
    use_token(db, body.token, ("reset",), body.password)
    return {"ok": True}


@router.post("/auth/forgot-password")
def forgot_password(body: EmailBody, db: Session = Depends(get_db)):
    if get_settings().auth_mode == "taal":
        raise HTTPException(400, "Passwords are managed in TA'AL. Reset yours in the TA'AL editor app.")
    user = db.scalar(select(User).where(User.email == body.email.strip().lower(), User.active.is_(True)))
    if user:
        issue_token(db, user, "reset")
    # Same answer either way, so nobody can test which emails have accounts.
    return {"message": "If that email exists, we sent a link."}


@router.post("/users/{user_id}/resend-invite")
def resend_invite(user_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if not target or target.org_id is None:
        raise HTTPException(404, "Not found.")
    require_org_manager(user, target.org_id)
    if get_settings().auth_mode == "taal":
        raise HTTPException(400, "People sign in with their TA'AL editor account; there is no invite to resend.")
    issue_token(db, target, "invite")
    log_admin(db, user, target.org_id, "resend_invite", target.email)
    db.commit()
    return {"ok": True}
