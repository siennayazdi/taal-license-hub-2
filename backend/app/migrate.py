"""Database migrations.

    python -m app.migrate            apply every pending migration (also done automatically when the app starts in production)
    python -m app.migrate adopt      take over a database that was built earlier by create_all (no migration history)

`adopt` first checks that the tables, columns and indexes match the models exactly. Only then does it record
the database as being at the latest migration. If anything differs it changes nothing and lists the differences.
"""
import sys
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from .config import get_settings

ROOT = Path(__file__).resolve().parent.parent


class UnmanagedDatabase(RuntimeError):
    """The database has tables but no migration history."""


def _config(url: str | None) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    if url:
        cfg.attributes["url"] = url
    return cfg


def _state(url: str) -> tuple[bool, bool]:
    """(has_tables, has_history) for the database."""
    engine = create_engine(url)
    try:
        names = set(inspect(engine).get_table_names())
    finally:
        engine.dispose()
    return bool(names - {"alembic_version"}), "alembic_version" in names


def upgrade(url: str | None = None) -> None:
    target = url or get_settings().database_url
    has_tables, has_history = _state(target)
    if has_tables and not has_history:
        raise UnmanagedDatabase(
            "This database already has tables but no migration history, so it was not built by the migrations. "
            "Back it up, then run `python -m app.migrate adopt` once. It checks the tables match, then takes over."
        )
    command.upgrade(_config(url), "head")


def adopt(url: str | None = None) -> None:
    from . import models  # noqa: F401  (registers the tables)
    from .db import Base

    target = url or get_settings().database_url
    has_tables, has_history = _state(target)
    if has_history:
        raise RuntimeError("This database already has migration history; nothing to adopt. Run `python -m app.migrate`.")
    if not has_tables:
        raise RuntimeError("This database is empty; run `python -m app.migrate` to build it.")
    engine = create_engine(target)
    try:
        with engine.connect() as conn:
            drift = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    finally:
        engine.dispose()
    if drift:
        lines = "\n".join(f"  - {d}" for d in drift[:30])
        raise RuntimeError(f"The tables do not match the current models, so nothing was changed. Differences:\n{lines}")
    command.stamp(_config(url), "head")


if __name__ == "__main__":
    if sys.argv[1:] == ["adopt"]:
        adopt()
        print("Database adopted. It is now managed by migrations.")
    elif len(sys.argv) == 1:
        upgrade()
        print("Database is up to date.")
    else:
        sys.exit("usage: python -m app.migrate [adopt]")
