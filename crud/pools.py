from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from models import Pool, Token

STABLE_TICKERS = {"USDC", "USDT"}
VALID_POOL_STATUSES = {"on", "off", "inactive"}
PROTECTED_POOL_IDS = {1}


# ------------------------------- READ ---------------------------------------


def get_all_pools(db: Session) -> list[Pool]:
    return db.query(Pool).order_by(Pool.id.asc()).all()


def get_pool_by_id(db: Session, pool_id: int) -> Pool | None:
    return db.query(Pool).filter(Pool.id == pool_id).first()


def get_pool_by_address(db: Session, pool_address: str) -> Pool | None:
    return db.query(Pool).filter(Pool.pool_address == pool_address).first()


def get_all_active_pools(db: Session) -> list[Pool]:
    return db.query(Pool).filter(Pool.status == "on").all()


# ------------------------------- CREATE --------------------------------------


def create_pool(
    db: Session,
    *,
    pool_address: str,
    pair: str,
    bin_step: int,
    base_fee_percentage: float,
    token_x_pubkey: str | None,
    token_y_pubkey: str | None,
) -> Pool:
    if get_pool_by_address(db, pool_address):
        raise ValueError("pool_already_exists")

    token_y = db.query(Token).filter(Token.token_pubkey == token_y_pubkey).first()
    if not token_y:
        raise ValueError("token_not_found")
    if token_y.symbol not in STABLE_TICKERS:
        raise ValueError("pool_second_must_be_stable")

    pool = Pool(
        pool_address=pool_address,
        pair=pair,
        bin_step=bin_step,
        base_fee_percentage=base_fee_percentage,
        token_x_pubkey=token_x_pubkey,
        token_y_pubkey=token_y_pubkey,
    )
    try:
        db.add(pool)
        db.commit()
        db.refresh(pool)
        return pool
    except SQLAlchemyError as exc:
        db.rollback()
        raise RuntimeError("db_error") from exc


# ------------------------------- UPDATE --------------------------------------


def set_pool_status(db: Session, pool_id: int, status_value: str) -> Pool:
    if status_value not in VALID_POOL_STATUSES:
        raise ValueError("pool_invalid")

    pool = get_pool_by_id(db, pool_id)
    if not pool:
        raise ValueError("pool_not_found")

    if pool.status == status_value:
        return pool

    pool.status = status_value
    pool.updated_at = func.current_timestamp()
    try:
        db.commit()
        db.refresh(pool)
        return pool
    except SQLAlchemyError as exc:
        db.rollback()
        raise RuntimeError("db_error") from exc


# -------------------------- METRICS / SDK UPDATE -----------------------------


def update_pool_metrics(
    db: Session,
    *,
    pool: Pool,
    rate_in_usd: float,
    current_binid: int,
) -> Pool:
    pool.rate_in_usd = float(rate_in_usd)
    pool.current_binid = int(current_binid)
    pool.updated_at = func.current_timestamp()
    try:
        db.commit()
        db.refresh(pool)
        return pool
    except SQLAlchemyError as exc:
        db.rollback()
        raise RuntimeError("db_error") from exc


# ------------------------------- DELETE --------------------------------------


def delete_pool(db: Session, pool: Pool) -> None:
    if pool.id in PROTECTED_POOL_IDS:
        raise ValueError("pool_delete_forbidden")
    if pool.status == "on":
        raise ValueError("pool_delete_forbidden_is_on")

    try:
        db.delete(pool)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise RuntimeError("db_error") from exc
