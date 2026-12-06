"""Database engine and session management supporting traditional pooling and serverless NullPool."""

from collections.abc import Generator
from typing import Any

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool, StaticPool

from app.core.config import get_settings


def build_engine(database_url: str | None = None, *, serverless_override: bool | None = None) -> Engine:
    """Create SQLAlchemy engine configured for serverless NullPool, PostgreSQL pooling, or test SQLite."""
    settings = get_settings()
    url = database_url or settings.DATABASE_URL
    is_serverless = settings.SERVERLESS_MODE if serverless_override is None else serverless_override

    if url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
        kwargs: dict[str, Any] = {"connect_args": connect_args}
        if ":memory:" in url:
            kwargs["poolclass"] = StaticPool
        engine = create_engine(url, **kwargs)

        @event.listens_for(engine, "connect")
        def _enable_sqlite_fks(dbapi_connection, _connection_record) -> None:  # type: ignore[no-untyped-def]
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine

    # Disable psycopg server-side prepared statements when connecting via PgBouncer/Neon pooler or serverless
    pg_connect_args: dict[str, Any] = {}
    if is_serverless or "-pooler." in url:
        pg_connect_args["prepare_threshold"] = None

    if is_serverless:
        return create_engine(
            url,
            poolclass=NullPool,
            connect_args=pg_connect_args,
            pool_pre_ping=True,
        )

    return create_engine(
        url,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args=pg_connect_args,
    )


engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """Yield a transactional database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
