"""SQLite database engine, session management, and schema initialization."""

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

BACKEND_DIR = Path(__file__).resolve().parents[2]


def resolve_sqlite_path(db_path: str) -> Path:
    """Resolve SQLite database path relative to backend root when not absolute."""
    path = Path(db_path)
    return path if path.is_absolute() else (BACKEND_DIR / path).resolve()


class Base(DeclarativeBase):
    """Declarative base class for all SQLAlchemy ORM models."""


def create_sqlite_engine(db_path: str | None = None) -> Engine:
    """Create a SQLite engine with foreign key enforcement enabled."""
    target_path = resolve_sqlite_path(db_path or settings.SQLITE_DB_PATH)
    target_path.parent.mkdir(parents=True, exist_ok=True)

    sqlite_engine = create_engine(
        f"sqlite:///{target_path.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(sqlite_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return sqlite_engine


engine = create_sqlite_engine()
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


def init_db(target_engine: Engine | None = None) -> None:
    """Initialize SQLite tables if they do not exist."""
    from app.db import models  # noqa: F401

    Base.metadata.create_all(bind=target_engine or engine)


def get_db() -> Generator[Session, None, None]:
    """Provide a transactional database session per FastAPI request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
