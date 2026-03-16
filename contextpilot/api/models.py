"""SQLAlchemy ORM models and database session management."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, relationship, sessionmaker, Session

# ---------------------------------------------------------------------------
# Database setup
# ---------------------------------------------------------------------------

_DB_URL = os.environ.get(
    "CONTEXTPILOT_DATABASE_URL",
    f"sqlite:///{os.path.expanduser('~/.contextpilot/contextpilot.db')}",
)


class Base(DeclarativeBase):
    """Shared declarative base for all ORM models."""


def _make_engine(url: str = _DB_URL):
    """Create a SQLAlchemy engine with sensible SQLite defaults.

    Args:
        url: Database connection URL.

    Returns:
        Configured SQLAlchemy engine.
    """
    connect_args = {}
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False

    return create_engine(
        url,
        connect_args=connect_args,
        echo=os.environ.get("CONTEXTPILOT_SQL_ECHO", "").lower() in {"1", "true"},
    )


engine = _make_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db() -> None:
    """Create all tables if they do not already exist."""
    # Ensure the parent directory for the SQLite file exists
    if _DB_URL.startswith("sqlite:///"):
        db_path = _DB_URL.replace("sqlite:///", "")
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)

    Base.metadata.create_all(bind=engine)


def get_db() -> Session:  # type: ignore[return]
    """FastAPI dependency that yields a database session and closes it on exit.

    Yields:
        Active :class:`sqlalchemy.orm.Session`.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------------------------------------------------------------------------
# ORM Models
# ---------------------------------------------------------------------------


class Scan(Base):
    """A single repository scan run."""

    __tablename__ = "scans"

    id = Column(Integer, primary_key=True, index=True)
    """Auto-incremented primary key."""

    repository_path = Column(String(2048), nullable=False, index=True)
    """Absolute path to the scanned repository root."""

    task = Column(Text, nullable=False)
    """Natural-language task description provided by the user."""

    scorer_model = Column(String(128), nullable=True)
    """Claude model used for scoring (``None`` when offline/heuristic)."""

    total_files = Column(Integer, default=0, nullable=False)
    """Number of files discovered in the repository."""

    included_full = Column(Integer, default=0, nullable=False)
    """Number of files included with full content."""

    included_summary = Column(Integer, default=0, nullable=False)
    """Number of files included as one-line summaries."""

    dropped = Column(Integer, default=0, nullable=False)
    """Number of files excluded from the bundle."""

    total_tokens = Column(Integer, default=0, nullable=False)
    """Estimated token count of the compressed output bundle."""

    output_path = Column(String(2048), nullable=True)
    """Path to the generated context bundle file."""

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(tz=timezone.utc),
        nullable=False,
    )
    """Timestamp when the scan was created."""

    files = relationship("FileScore", back_populates="scan", cascade="all, delete-orphan")
    """All file scoring records associated with this scan."""


class FileScore(Base):
    """Relevance score for a single file within a scan."""

    __tablename__ = "file_scores"

    id = Column(Integer, primary_key=True, index=True)
    """Auto-incremented primary key."""

    scan_id = Column(Integer, ForeignKey("scans.id", ondelete="CASCADE"), nullable=False, index=True)
    """Foreign key back to the parent :class:`Scan`."""

    rel_path = Column(String(2048), nullable=False)
    """Path relative to the repository root."""

    extension = Column(String(32), nullable=True)
    """File extension (e.g. ``'.py'``)."""

    token_count = Column(Integer, default=0, nullable=False)
    """Token count of the raw file content."""

    relevance_score = Column(Float, default=0.0, nullable=False)
    """Relevance score in [0.0, 1.0]."""

    summary = Column(Text, nullable=True)
    """Optional one-sentence summary for compressed output."""

    scan = relationship("Scan", back_populates="files")
    """Parent scan record."""


class Settings(Base):
    """User-level settings stored as key-value pairs."""

    __tablename__ = "settings"

    key = Column(String(256), primary_key=True)
    """Setting key."""

    value = Column(Text, nullable=True)
    """Setting value (always stored as text; callers handle type conversion)."""

    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(tz=timezone.utc),
        onupdate=lambda: datetime.now(tz=timezone.utc),
        nullable=False,
    )
    """Timestamp when this setting was last updated."""
