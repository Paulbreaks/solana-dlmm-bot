from __future__ import annotations

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from models import Wallet

# ------------------------------- READ -----------------------------------------


def get_all_wallets(db: Session) -> list[Wallet]:
    """Все кошельки по возрастанию id."""
    return db.query(Wallet).order_by(Wallet.id.asc()).all()


def get_wallet_by_id(db: Session, wallet_id: int) -> Wallet | None:
    """Кошелёк по числовому id."""
    return db.query(Wallet).filter(Wallet.id == wallet_id).first()


def get_wallet_by_pubkey(db: Session, user_pubkey: str) -> Wallet | None:
    """Кошелёк по публичному ключу."""
    return db.query(Wallet).filter(Wallet.user_pubkey == user_pubkey).first()


def get_wallet_by_session_id(db: Session, session_id: int) -> Wallet | None:
    """Кошелёк, закреплённый за session_id."""
    return db.query(Wallet).filter(Wallet.session_id == session_id).first()


def get_wallets_by_status(
    db: Session, *, status: str = "free", wallet_type: str | None = None
) -> list[Wallet]:
    """
    Список кошельков по статусу. По умолчанию только free.
    """
    query = db.query(Wallet).filter(Wallet.status == status)
    if wallet_type:
        query = query.filter(Wallet.type == wallet_type)
    return query.order_by(Wallet.id.asc()).all()


# ------------------------------- CREATE --------------------------------


def create_wallet(
    db: Session,
    *,
    wallet_type: str,
    user_ulid: str,
    user_pubkey: str,
    user_encrypted_key: str,
) -> Wallet:
    """
    Создать кошелёк.
    Исключения:
      - ValueError('wallet_exists') — конфликт уникальности pubkey
      - RuntimeError('db_error: ...') — иные ошибки БД
    """
    try:
        new_wallet = Wallet(
            type=wallet_type,
            user_ulid=user_ulid,
            user_pubkey=user_pubkey,
            user_encrypted_key=user_encrypted_key,
        )
        db.add(new_wallet)
        db.commit()
        db.refresh(new_wallet)
        return new_wallet
    except IntegrityError:
        db.rollback()
        raise ValueError("wallet_exists") from None
    except SQLAlchemyError as exc:
        db.rollback()
        raise RuntimeError(f"db_error: {exc}") from exc


# ------------------------------- DELETE --------------------------------


def delete_wallet(db: Session, wallet: Wallet) -> None:
    """
    Удалить кошелёк.
    Исключения:
      - RuntimeError('db_error: ...') — ошибка БД
    """
    try:
        db.delete(wallet)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise RuntimeError(f"db_error: {exc}") from exc
