import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse

from . import models  # noqa: F401  (registers the tables)
from .config import check_production_settings, get_settings
from .db import Base, engine
from .routers import auth, commerce, compliance, monitoring, orgs, taal


def _add_missing_columns() -> None:
    """create_all makes new tables but never adds columns to existing ones; patch the few added since v1."""
    from sqlalchemy import inspect, text
    cols = {c["name"] for c in inspect(engine).get_columns("users")}
    if "taal_editor_id" not in cols:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE users ADD COLUMN taal_editor_id VARCHAR(64)"))
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_taal_editor_id ON users (taal_editor_id)"))
    if "taal_site_ids" not in cols:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE users ADD COLUMN taal_site_ids JSON"))


def create_app() -> FastAPI:
    check_production_settings()  # refuses to start with unsafe production settings
    if get_settings().is_production:
        from .migrate import upgrade
        upgrade()  # production databases are only ever changed by migrations
    else:
        Base.metadata.create_all(engine)  # development and tests build the tables directly
        _add_missing_columns()

    app = FastAPI(title="TA'AL License Hub", version="1.0.0")
    for module in (auth, orgs, commerce, compliance, monitoring, taal):
        app.include_router(module.router)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    # Optional: serve the built dashboard from the same address as the API, so there is one site.
    dist = Path(os.environ.get("FRONTEND_DIST", "")) if os.environ.get("FRONTEND_DIST") else None
    if dist and (dist / "index.html").exists():
        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path.startswith("api/"):
                return JSONResponse({"detail": "Not found."}, status_code=404)
            candidate = (dist / path).resolve()
            if path and candidate.is_file() and dist.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(dist / "index.html")

    return app


app = create_app()
