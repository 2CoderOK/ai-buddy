"""
AI Buddy — database layer (SQLModel + SQLAlchemy).

ActivityLog is the single source of truth for the schema; SQLModel generates
the CREATE TABLE statement automatically via SQLModel.metadata.create_all().

The engine is created once at import time with WAL mode enabled, making it
safe for concurrent reads (buddy thread) and writes (tracker thread).

Public write API  (used by tracker.py):
    insert_activity(app_name, window_title, now) -> int
    update_heartbeat(row_id, now)

Public read API  (used by buddy.py and the CLI):
    get_summary(since) -> List[Tuple[str, str, int]]
    get_stats(since)   -> List[Tuple[str, str, int]]   (alias)
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy import event, text
from sqlmodel import Field, Session, SQLModel, create_engine

import config


# ---------------------------------------------------------------------------
# Model — single source of truth for the schema
# ---------------------------------------------------------------------------


class ActivityLog(SQLModel, table=True):
    __tablename__ = "activity_log"  # type: ignore[assignment]

    id: Optional[int] = Field(default=None, primary_key=True)
    app_name: str = Field(nullable=False, index=True)
    window_title: str = Field(nullable=False)
    start_time: datetime = Field(nullable=False, index=True)
    last_update: datetime = Field(nullable=False)


# ---------------------------------------------------------------------------
# Engine — module-level singleton; WAL mode set on every new connection
# ---------------------------------------------------------------------------


def _make_engine():
    # Ensure the data/ directory exists before SQLite tries to open the file
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(
        f"sqlite:///{config.DB_PATH}",
        # Allow the engine to be shared across threads (WAL makes it safe)
        connect_args={"check_same_thread": False},
        echo=False,
    )

    @event.listens_for(engine, "connect")
    def _set_wal_mode(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.close()

    return engine


_engine = _make_engine()


# ---------------------------------------------------------------------------
# Public API — schema initialisation
# ---------------------------------------------------------------------------


def init_db() -> None:
    """Create all tables if they do not already exist."""
    SQLModel.metadata.create_all(_engine)


# ---------------------------------------------------------------------------
# Public API — writes  (each call is its own unit-of-work session)
# ---------------------------------------------------------------------------


def insert_activity(app_name: str, window_title: str, now: datetime) -> int:
    """Insert a new activity row. Returns the auto-generated row id."""
    entry = ActivityLog(
        app_name=app_name,
        window_title=window_title,
        start_time=now,
        last_update=now,
    )
    with Session(_engine) as session:
        session.add(entry)
        session.commit()
        session.refresh(entry)
        return entry.id  # type: ignore[return-value]


def update_heartbeat(row_id: int, now: datetime) -> None:
    """Stamp last_update on an existing row (same window, new poll cycle)."""
    with Session(_engine) as session:
        entry = session.get(ActivityLog, row_id)
        if entry is not None:
            entry.last_update = now
            session.commit()


# ---------------------------------------------------------------------------
# Public API — reads
# ---------------------------------------------------------------------------


def get_summary(since: datetime) -> List[Tuple[str, str, int]]:
    """
    Return aggregated screen-time since *since*.

    Rows that span the boundary are clipped so only the time *after* `since`
    is counted.  Results are sorted by total duration descending.

    Returns:
        List of (app_name, window_title, duration_seconds).
    """
    since_str = since.strftime("%Y-%m-%d %H:%M:%S")
    with Session(_engine) as session:
        result = session.execute(
            text("""
                SELECT
                    app_name,
                    window_title,
                    SUM(
                        strftime('%s', last_update) -
                        strftime('%s',
                            CASE WHEN start_time < :since THEN :since
                                 ELSE start_time
                            END
                        )
                    ) AS duration_seconds
                FROM  activity_log
                WHERE last_update >= :since
                GROUP BY app_name, window_title
                HAVING duration_seconds > 0
                ORDER BY duration_seconds DESC
            """),
            {"since": since_str},
        )
        rows = result.mappings().all()

    return [
        (r["app_name"], r["window_title"], int(r["duration_seconds"])) for r in rows
    ]


def get_stats(since: datetime) -> List[Tuple[str, str, int]]:
    """Alias for get_summary; used by the CLI stats command."""
    return get_summary(since)
