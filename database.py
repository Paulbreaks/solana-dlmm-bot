# database.py
# Настройка SQLAlchemy. Переменные из .env берём через config.py

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from config import settings

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_recycle=3600,
    echo=getattr(settings, "sqlalchemy_echo", False),
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, future=True)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def db_session_scope() -> Iterator[Session]:
    """Контекстный менеджер для безопасной работы с SessionLocal."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
