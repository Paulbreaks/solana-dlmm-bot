from __future__ import annotations

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from models import Transaction

DEFAULT_LIMIT = 100


# ------------------------------- READ -----------------------------------------


def get_transactions(
    db: Session,
    *,
    tx_type: str | None = None,
    session_id: int | None = None,
    position_id: int | None = None,
    limit: int = DEFAULT_LIMIT,
    offset: int = 0,
) -> list[Transaction]:
    """Вернуть список транзакций по убыванию даты создания."""
    query = db.query(Transaction).order_by(Transaction.created_at.desc())
    if tx_type:
        query = query.filter(Transaction.type == tx_type)
    if session_id is not None:
        query = query.filter(Transaction.session_id == session_id)
    if position_id is not None:
        query = query.filter(Transaction.position_id == position_id)

    limit = max(1, min(int(limit or DEFAULT_LIMIT), 1000))
    offset = max(0, int(offset or 0))
    if offset:
        query = query.offset(offset)
    return query.limit(limit).all()


# ------------------------------- CREATE ---------------------------------------


def create_transaction(
    db: Session,
    *,
    tx_type: str,
    user_ulid: str | None = None,
    session_id: int | None = None,
    position_id: int | None = None,
    gas_fee_usd: float | str | None = None,
    tx_signature: str | None = None,
) -> Transaction:
    """
    Создать запись о транзакции.
    gas_fee_usd и tx_signature являются опциональными; пустые значения игнорируются.
    """
    tx = Transaction(
        type=tx_type,
        user_ulid=user_ulid,
        session_id=session_id,
        position_id=position_id,
        gas_fee_usd=str(gas_fee_usd) if gas_fee_usd is not None else None,
        tx_signature=tx_signature,
    )
    try:
        db.add(tx)
        db.commit()
        db.refresh(tx)
        return tx
    except SQLAlchemyError as exc:
        db.rollback()
        raise RuntimeError("db_error") from exc


__all__ = [
    "DEFAULT_LIMIT",
    "get_transactions",
    "create_transaction",
]
