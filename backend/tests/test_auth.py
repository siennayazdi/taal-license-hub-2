import pytest
from sqlalchemy import select

from app.config import check_production_settings
from app.models import PasswordToken, User
from app.routers import auth as auth_router

from .conftest import ADMIN, DANA, DEMO_PASSWORD, login_client


def test_login_sets_httponly_cookie_and_me_works(anon):
    resp = anon.post("/api/auth/login", json={"email": DANA, "password": DEMO_PASSWORD})
    assert resp.status_code == 200
    cookie = resp.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    me = anon.get("/api/auth/me")  # refresh keeps you signed in: the cookie alone is enough
    assert me.status_code == 200 and me.json()["email"] == DANA


def test_logout_clears_session(dana):
    assert dana.get("/api/auth/me").status_code == 200
    dana.post("/api/auth/logout")
    dana.cookies.clear()
    assert dana.get("/api/auth/me").status_code == 401


def test_wrong_password_is_refused(anon):
    resp = anon.post("/api/auth/login", json={"email": DANA, "password": "nope"})
    assert resp.status_code == 401


def test_sixth_failed_login_is_refused_with_429(anon):
    for _ in range(5):
        assert anon.post("/api/auth/login", json={"email": DANA, "password": "bad"}).status_code == 401
    resp = anon.post("/api/auth/login", json={"email": DANA, "password": DEMO_PASSWORD})
    assert resp.status_code == 429
    assert "Try again in" in resp.json()["detail"]


def test_dev_header_is_off_by_default(anon):
    assert anon.get("/api/auth/me", headers={"X-Dev-User": DANA}).status_code == 401


def test_invite_then_set_password_then_sign_in(dana, anon, db, capsys):
    resp = dana.post("/api/orgs/1/users", json={"email": "new.coach@golan-logistics.example", "name": "New Coach"})
    assert resp.status_code == 201
    printed = capsys.readouterr().out
    token = printed.split("token=")[1].split()[0]
    assert anon.post("/api/auth/login", json={"email": "new.coach@golan-logistics.example",
                                              "password": "whatever-long-1"}).status_code == 401
    assert anon.post("/api/auth/accept-invite", json={"token": token, "password": "a-long-password"}).status_code == 200
    ok = anon.post("/api/auth/login", json={"email": "new.coach@golan-logistics.example", "password": "a-long-password"})
    assert ok.status_code == 200
    # only a hash is stored
    row = db.scalar(select(PasswordToken))
    assert row.token_hash != token and len(row.token_hash) == 64


def test_used_token_is_refused(dana, anon, capsys):
    dana.post("/api/orgs/1/users", json={"email": "x.coach@golan-logistics.example", "name": "X"})
    token = capsys.readouterr().out.split("token=")[1].split()[0]
    assert anon.post("/api/auth/accept-invite", json={"token": token, "password": "a-long-password"}).status_code == 200
    assert anon.post("/api/auth/accept-invite", json={"token": token, "password": "another-long-pass"}).status_code == 400


def test_expired_token_is_refused(dana, anon, db, capsys):
    from datetime import timedelta
    dana.post("/api/orgs/1/users", json={"email": "y.coach@golan-logistics.example", "name": "Y"})
    token = capsys.readouterr().out.split("token=")[1].split()[0]
    row = db.scalar(select(PasswordToken))
    row.expires_at = row.expires_at - timedelta(days=10)
    db.commit()
    assert anon.post("/api/auth/accept-invite", json={"token": token, "password": "a-long-password"}).status_code == 400


def test_short_password_is_refused(dana, anon, capsys):
    dana.post("/api/orgs/1/users", json={"email": "z.coach@golan-logistics.example", "name": "Z"})
    token = capsys.readouterr().out.split("token=")[1].split()[0]
    resp = anon.post("/api/auth/accept-invite", json={"token": token, "password": "short"})
    assert resp.status_code == 422 and "at least 10" in resp.json()["detail"]


def test_forgot_password_answers_the_same_for_unknown_email(anon):
    known = anon.post("/api/auth/forgot-password", json={"email": DANA})
    unknown = anon.post("/api/auth/forgot-password", json={"email": "nobody@nowhere.example"})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()


def test_reset_password_flow(anon, capsys):
    anon.post("/api/auth/forgot-password", json={"email": DANA})
    token = capsys.readouterr().out.split("token=")[1].split()[0]
    assert anon.post("/api/auth/reset-password", json={"token": token, "password": "brand-new-password"}).status_code == 200
    assert anon.post("/api/auth/login", json={"email": DANA, "password": "brand-new-password"}).status_code == 200


def test_invite_token_cannot_be_used_to_reset(dana, anon, capsys):
    dana.post("/api/orgs/1/users", json={"email": "w.coach@golan-logistics.example", "name": "W"})
    token = capsys.readouterr().out.split("token=")[1].split()[0]
    assert anon.post("/api/auth/reset-password", json={"token": token, "password": "a-long-password"}).status_code == 400


def test_production_refuses_unsafe_settings(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(RuntimeError) as err:
        check_production_settings()
    assert "JWT_SECRET" in str(err.value)
    monkeypatch.setenv("JWT_SECRET", "x" * 40)
    monkeypatch.setenv("INTEGRATION_API_KEY", "a-real-key")
    monkeypatch.setenv("ALLOW_DEV_HEADER", "true")
    with pytest.raises(RuntimeError) as err:
        check_production_settings()
    assert "ALLOW_DEV_HEADER" in str(err.value)
    monkeypatch.setenv("ALLOW_DEV_HEADER", "false")
    monkeypatch.setenv("AUTH_MODE", "taal")
    with pytest.raises(RuntimeError) as err:
        check_production_settings()
    assert "PAYMENTS_PROVIDER" in str(err.value)  # the fake provider never charges anyone
    monkeypatch.setenv("PAYMENTS_PROVIDER", "stripe")
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_placeholder")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_placeholder")
    check_production_settings()  # safe now


def test_resend_invite_requires_manager(coach, dana, db):
    user = db.scalar(select(User).where(User.email == "yoni.coach@golan-logistics.example"))
    assert coach.post(f"/api/users/{user.id}/resend-invite").status_code == 403
    assert dana.post(f"/api/users/{user.id}/resend-invite").status_code == 200


def test_other_org_cannot_see_users(noa):
    assert noa.get("/api/orgs/1/users").status_code == 404
