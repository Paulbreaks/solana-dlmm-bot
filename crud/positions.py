from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from models import Position


def count_by_session_ids(db: Session, session_ids: Iterable[int]) -> dict[int, int]:
    """Возвращает количество позиций по session_id."""
    ids = {int(sid) for sid in session_ids if sid is not None}
    if not ids:
        return {}
    rows = db.query(Position.session_id, func.count(Position.id)).filter(Position.session_id.in_(ids)).group_by(Position.session_id).all()
    return {session_id: count for session_id, count in rows}


def create_position(db: Session, **kwargs) -> Position:
    position = Position(**kwargs)
    try:
        db.add(position)
        db.commit()
        db.refresh(position)
        return position
    except SQLAlchemyError as exc:
        db.rollback()
        raise RuntimeError("db_error") from exc


def update_position(db: Session, position: Position, **kwargs) -> Position:
    for key, value in kwargs.items():
        setattr(position, key, value)
    try:
        db.commit()
        db.refresh(position)
        return position
    except SQLAlchemyError as exc:
        db.rollback()
        raise RuntimeError("db_error") from exc


def get_positions(db: Session, *, session_id: int | None = None, position_id: int | None = None) -> list[Position]:
    query = db.query(Position)
    if position_id is not None:
        query = query.filter(Position.id == position_id)
    if session_id is not None:
        query = query.filter(Position.session_id == session_id)
    return query.order_by(Position.created_at.desc()).all()


__all__ = [
    "count_by_session_ids",
    "create_position",
    "update_position",
    "get_positions",
    "get_latest_by_session",
    "get_closed_positions_for_metrics",
]


def get_latest_by_session(db: Session, session_id: int) -> Position | None:
    """Вернуть последнюю позицию по session_id (новые сверху)."""
    return db.query(Position).filter(Position.session_id == session_id).order_by(Position.created_at.desc()).first()


def get_closed_positions_for_metrics(db: Session, *, session_ids: Iterable[int] | None = None) -> list[Position]:
    """Возвращает закрытые позиции, пригодные для расчёта метрик.

    Условия отбора:
    - status == "closed"
    - token_x_send + token_y_send > 0
    - token_x_get + token_y_get > 0
    Опционально фильтрует по session_id.
    """
    query = db.query(Position).filter(Position.status == "closed")

    if session_ids is not None:
        ids = {int(sid) for sid in session_ids if sid is not None}
        if not ids:
            return []
        query = query.filter(Position.session_id.in_(ids))

    send_positive = (Position.token_x_send + Position.token_y_send) > 0
    get_positive = (Position.token_x_get + Position.token_y_get) > 0

    query = query.filter(send_positive, get_positive)
    return query.order_by(Position.session_id.asc(), Position.created_at.asc()).all()
