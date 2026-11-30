from __future__ import annotations

import secrets
from decimal import Decimal, InvalidOperation

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from models import Pool, SessionModel, Wallet

ACTIVE_SESSION_STATUSES = {"on", "process", "error"}


# ------------------------------- READ -----------------------------------------


def get_all_sessions(db: Session) -> list[SessionModel]:
    """Все сессии по дате создания (новые сверху)."""
    return db.query(SessionModel).order_by(SessionModel.created_at.desc()).all()


def get_active_sessions(db: Session) -> list[SessionModel]:
    """Только активные сессии."""
    return db.query(SessionModel).filter(SessionModel.status.in_(ACTIVE_SESSION_STATUSES)).order_by(SessionModel.created_at.desc()).all()


def get_session_by_session_id(db: Session, session_id: int) -> SessionModel | None:
    """Поиск сессии по внешнему идентификатору session_id."""
    return db.query(SessionModel).filter(SessionModel.session_id == session_id).first()


# ------------------------------- CREATE ---------------------------------------


def create_session(
    db: Session,
    *,
    actor_ulid: str,
    pool_id: int,
    wallet_pubkey: str,
    token_x_amount: str | Decimal | None,
    token_y_amount: str | Decimal | None,
    trade_mode: str = "mode1",
    start_bin: int | None = None,
    vector: str | None = None,
    priority: str = "none",
    status: str = "on",
) -> SessionModel:
    """
    Создать запись о сессии и привязать кошелёк.
    Валидирует значения и обновляет статус кошелька.
    Исключения:
      - ValueError(<code>) для ожидаемых ошибок
      - RuntimeError('db_error') для ошибок БД
    """
    pool = db.query(Pool).filter(Pool.id == pool_id).first()
    if not pool:
        raise ValueError("pool_not_existing")

    wallet = db.query(Wallet).filter(Wallet.user_pubkey == wallet_pubkey).first()
    if not wallet:
        raise ValueError("wallet_not_found")
    if wallet.status != "free" or wallet.session_id is not None:
        raise ValueError("wallet_taken")

    amount_x = _parse_amount(token_x_amount)
    amount_y = _parse_amount(token_y_amount)
    if amount_x is None and amount_y is None:
        raise ValueError("amounts_empty")
    if (amount_x or Decimal("0")) <= 0 and (amount_y or Decimal("0")) <= 0:
        raise ValueError("amount_invalid")

    session_identifier = _generate_session_id(db)

    vector_value = (vector or "").strip().lower() or None
    if vector_value not in {"up", "down"}:
        vector_value = None

    start_bin_int = None
    if start_bin is not None:
        try:
            start_bin_int = int(start_bin)
        except (TypeError, ValueError) as exc:
            raise ValueError("start_bin_invalid") from exc

    priority_value = (priority or "none").strip().lower()
    if priority_value not in {"none", "x", "y"}:
        priority_value = "none"

    session = SessionModel(
        user_ulid=actor_ulid,
        session_id=session_identifier,
        trademode=trade_mode or "mode1",
        pool_id=pool_id,
        token_x_amount=amount_x or Decimal("0"),
        token_y_amount=amount_y or Decimal("0"),
        start_bin=start_bin_int,
        vector=vector_value,
        priority=priority_value,
        status=status or "on",
    )

    wallet.status = "taken"
    wallet.session_id = session_identifier

    try:
        db.add(session)
        db.commit()
        db.refresh(session)
        return session
    except SQLAlchemyError as exc:
        db.rollback()
        raise RuntimeError("db_error") from exc


# ------------------------------- UPDATE ---------------------------------------


def close_session(db: Session, session_id: int) -> SessionModel:
    """
    Закрыть сессию и освободить кошелёк.
    Возвращает обновлённую запись.
    """
    session = get_session_by_session_id(db, session_id)
    if not session:
        raise ValueError("session_not_found")
    if session.status == "closed":
        raise ValueError("session_already_closed")

    session.status = "closed"
    session.closed_at = func.current_timestamp()
    session.updated_at = func.current_timestamp()

    wallet = db.query(Wallet).filter(Wallet.session_id == session.session_id).first()
    if wallet:
        wallet.status = "free"
        wallet.session_id = None

    try:
        db.commit()
        db.refresh(session)
        return session
    except SQLAlchemyError as exc:
        db.rollback()
        raise RuntimeError("db_error") from exc


def update_priority(db: Session, session_id: int, priority: str) -> SessionModel:
    """
    Обновить приоритет активной сессии.
    Разрешены только none/x/y для статусов on/process.
    """
    session = get_session_by_session_id(db, session_id)
    if not session:
        raise ValueError("session_not_found")
    if getattr(session, "status", None) not in ACTIVE_SESSION_STATUSES:
        raise ValueError("session_not_on")

    priority_value = (priority or "none").strip().lower()
    if priority_value not in {"none", "x", "y"}:
        raise ValueError("priority_invalid")

    session.priority = priority_value
    session.updated_at = func.current_timestamp()

    try:
        db.commit()
        db.refresh(session)
        return session
    except SQLAlchemyError as exc:
        db.rollback()
        raise RuntimeError("db_error") from exc


# ------------------------------- HELPERS --------------------------------------


def _generate_session_id(db: Session) -> int:
    """Возвращает уникальный 9-значный идентификатор сессии."""
    for _ in range(10):
        candidate = secrets.randbelow(900_000_000) + 100_000_000
        if not get_session_by_session_id(db, candidate):
            return candidate
    max_existing = db.query(func.max(SessionModel.session_id)).scalar() or 100_000_000
    return int(max_existing) + 1


def _parse_amount(value: str | Decimal | None) -> Decimal | None:
    """Безопасно превращает строку в Decimal. Пустые значения → None."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    value_str = str(value).strip()
    if value_str == "":
        return None
    try:
        amount = Decimal(value_str)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("amount_invalid") from exc
    if not amount.is_finite():
        raise ValueError("amount_invalid")
    return amount


__all__ = [
    "ACTIVE_SESSION_STATUSES",
    "get_all_sessions",
    "get_active_sessions",
    "get_session_by_session_id",
    "create_session",
    "close_session",
    "update_priority",
    "set_session_status",
]


# ------------------------------- UPDATE HELPERS ------------------------------


def set_session_status(db: Session, session_id: int, status: str) -> SessionModel | None:
    session = get_session_by_session_id(db, session_id)
    if not session:
        return None
    session.status = status
    try:
        db.commit()
        db.refresh(session)
        return session
    except SQLAlchemyError:
        db.rollback()
        return None
