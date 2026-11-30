from __future__ import annotations

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from models import History

__all__ = ["create_history", "get_history"]


def create_history(db: Session, **kwargs) -> History:
    history = History(**kwargs)
    try:
        db.add(history)
        db.commit()
        db.refresh(history)
        return history
    except SQLAlchemyError as exc:
        db.rollback()
        raise RuntimeError("db_error") from exc


def get_history(db: Session, session_id: int | None = None) -> list[History]:
    """Возвращает историю закрытий, опционально отфильтрованную по session_id."""
    query = db.query(History)
    if session_id is not None:
        query = query.filter(History.session_id == session_id)
    return query.order_by(History.closed_at.desc()).all()
