import os

# Must be set before the app is imported.
# Set TEST_DATABASE_URL=postgresql+psycopg://... to run the whole suite on Postgres.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "sqlite://")
os.environ["APP_ENV"] = "development"
os.environ["TAAL_API_BASE_URL"] = "https://taal.example/api"  # never reached: httpx is faked below
os.environ["TAAL_API_TOKEN"] = "test-token"
os.environ["TAAL_LOGIN_NAME"] = ""
os.environ["TAAL_LOGIN_PASSWORD"] = ""
os.environ["ALLOW_DEV_HEADER"] = "false"
os.environ["AUTH_MODE"] = "local"  # most tests use the seeded hub accounts; TA'AL sign-in tests switch it
os.environ["ENV_FILE"] = ""  # never read a developer's backend/.env (it may hold live TA'AL credentials)

import httpx
import pytest
from fastapi.testclient import TestClient

from app.db import Base, SessionLocal, engine
from app.main import app
from tests.demo_seed import DEMO_PASSWORD, seed
from app.taal import connector

ADMIN = "admin@taal.example"
DANA = "dana.levi@golan-logistics.example"
COACH = "yoni.coach@golan-logistics.example"
NOA = "noa.admin@negev-services.example"


def fake_taal(url, headers=None, timeout=None, **kw):
    """A stand-in for TA'AL's API in tests, in its real response shapes (see docs/taal-connector.md)."""
    if url.endswith("/sites"):
        return httpx.Response(200, json=[{"id": f"acc-{n}", "name": f"Test site {n}", "students": []}
                                         for n in (1001, 1002, 1003, 2001, 2002, 2003)])
    if url.endswith("/students"):
        return httpx.Response(200, json=[{"id": "stu-1", "sites": [{"id": "acc-1001"}]}])
    if "/task-performance" in url:
        return httpx.Response(200, json={})
    return httpx.Response(404)


@pytest.fixture(autouse=True)
def no_real_network(monkeypatch):
    monkeypatch.setattr(httpx, "get", fake_taal)
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(403))


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db)
    connector.clear_cache()
    yield


@pytest.fixture()
def db():
    with SessionLocal() as session:
        yield session


def login_client(email: str, password: str = DEMO_PASSWORD) -> TestClient:
    client = TestClient(app)
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return client


@pytest.fixture()
def admin():
    return login_client(ADMIN)


@pytest.fixture()
def dana():
    return login_client(DANA)


@pytest.fixture()
def coach():
    return login_client(COACH)


@pytest.fixture()
def noa():
    return login_client(NOA)


@pytest.fixture()
def anon():
    return TestClient(app)
