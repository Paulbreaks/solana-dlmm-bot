from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.orm import Session

from crud import settings as crud_settings
from crud import transactions as crud_transactions
from utils.math_utils import calc_gas_fee_usd

logger = logging.getLogger(__name__)


def log_sdk_transaction(
    db: Session,
    *,
    tx_type: str,
    gas_fee_sol: Any,
    tx_signature: str | None,
    user_ulid: str | None = None,
    session_id: int | None = None,
    position_id: int | None = None,
):
    """
    Конвертирует gas_fee_sol в USD по курсу из settings и сохраняет запись о транзакции.
    Возвращает рассчитанную стоимость в USD (Decimal) или None.
    """
    rate_sol_usd = crud_settings.get_setting_by_key(db, "rate_sol_usd")
    gas_fee_usd = calc_gas_fee_usd(gas_fee_sol, rate_sol_usd)

    try:
        crud_transactions.create_transaction(
            db=db,
            tx_type=tx_type,
            user_ulid=user_ulid,
            session_id=session_id,
            position_id=position_id,
            gas_fee_usd=gas_fee_usd,
            tx_signature=tx_signature,
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("[TX LOG] failed to persist %s tx log: %s", tx_type, exc)

    return gas_fee_usd
