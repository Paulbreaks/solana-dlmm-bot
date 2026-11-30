from __future__ import annotations

import logging
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy.orm import Session

from crud import history as crud_history
from crud import pools as crud_pools
from crud import positions as crud_positions
from crud import sessions as crud_sessions
from crud import settings as crud_settings
from crud import trademodes as crud_trademodes
from crud import wallets as crud_wallets
from services.sdk_client import (
    fetch_pool_user_balances,
    fetch_position_txid,
    fetch_wallet_balance,
    place_liquidity,
    remove_liquidity,
)
from services.transactions import log_sdk_transaction

logger = logging.getLogger(__name__)


# --------------------------- helpers -----------------------------------------


def _parse_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _corridor_bounds(start_bin_int: int, mode, vector: str | None) -> tuple[int, int] | None:
    try:
        bin_buffer = int(getattr(mode, "bin_buffer", 0) or 0)
        span = int(getattr(mode, "bins_start_range", 0) or 0)
    except (TypeError, ValueError):
        return None
    if span <= 0:
        return None
    direction = (vector or "").strip().lower()
    if direction == "down":
        upper_val = start_bin_int - bin_buffer
        lower_val = upper_val - span
    else:  # default/up
        lower_val = start_bin_int + bin_buffer
        upper_val = lower_val + span
    return lower_val, upper_val


def _extract_amount(items, target_pubkey):
    if not target_pubkey or not items:
        return Decimal("0")
    for item in items:
        if str(item.get("token_pubkey", "")) == str(target_pubkey):
            value = _parse_decimal(item.get("token_amount"))
            return value if value is not None else Decimal("0")
    return Decimal("0")


# --------------------------- public API -------------------------------------


def start_liquidity(
    db: Session,
    *,
    admin,
    pool_id: int,
    wallet: str,
    trade_mode_id: int,
    priority: str = "none",
) -> dict[str, Any]:
    pool = crud_pools.get_pool_by_id(db, pool_id)
    if not pool:
        raise ValueError("pool_not_existing")

    wallet_obj = crud_wallets.get_wallet_by_pubkey(db, wallet)
    if not wallet_obj:
        raise ValueError("wallet_not_found")
    if wallet_obj.status != "free" or wallet_obj.session_id is not None:
        raise ValueError("wallet_taken")

    mode = crud_trademodes.get_by_id(db, trade_mode_id)
    if not mode:
        raise ValueError("mode_not_found")

    sol_reserve = _parse_decimal(crud_settings.get_setting_by_key(db, "sol_reserve"))
    extra_reserve = _parse_decimal(crud_settings.get_setting_by_key(db, "extra_sol_reserve"))
    if sol_reserve is None or extra_reserve is None:
        raise ValueError("reserve_not_set")

    sdk_wallet_data, _ = fetch_wallet_balance(wallet)
    wallet_balance = _parse_decimal((sdk_wallet_data or {}).get("user_sol_balance")) or Decimal("0")
    deployable = wallet_balance - (sol_reserve + extra_reserve)
    if deployable <= 0:
        raise ValueError("wallet_balance_low")

    start_bin = getattr(pool, "current_binid", None)
    if start_bin is None:
        raise ValueError("pool_bin_unavailable")
    try:
        start_bin_int = int(start_bin)
    except (TypeError, ValueError) as exc:
        raise ValueError("pool_bin_unavailable") from exc

    pool_balances_data, _ = fetch_pool_user_balances(pool.pool_pubkey, wallet) if getattr(pool, "pool_pubkey", None) else (None, None)
    token_x_bal = _parse_decimal((pool_balances_data or {}).get("token_x_balance")) or Decimal("0")
    token_y_bal = _parse_decimal((pool_balances_data or {}).get("token_y_balance")) or Decimal("0")
    vector = None
    if token_x_bal > token_y_bal:
        vector = "up"
    elif token_y_bal > token_x_bal:
        vector = "down"

    bounds = _corridor_bounds(start_bin_int, mode, vector)
    if not bounds:
        raise ValueError("bins_invalid")
    lower_bin, upper_bin = bounds

    amount_x = deployable.quantize(Decimal("0.000001"))
    amount_y = max(token_y_bal, Decimal("0")).quantize(Decimal("0.000001"))

    session = crud_sessions.create_session(
        db,
        actor_ulid=getattr(admin, "user_ulid", ""),
        pool_id=pool_id,
        wallet_pubkey=wallet,
        token_x_amount=str(amount_x),
        token_y_amount=str(amount_y),
        trade_mode=mode.mode,
        start_bin=start_bin,
        vector=vector,
        priority=priority,
        status="process",
    )

    try:
        position = crud_positions.create_position(
            db,
            session_id=session.session_id,
            trademode=mode.mode,
            pool_id=pool.id,
            pool_pubkey=getattr(pool, "pool_pubkey", ""),
            user_pubkey=wallet_obj.user_pubkey,
            user_encrypted_key=wallet_obj.user_encrypted_key,
            position_pubkey=None,
            token_x_send=str(amount_x),
            token_y_send=str(amount_y),
            rate_xy_send=_parse_decimal((pool_balances_data or {}).get("rate_xy")) or _parse_decimal(getattr(pool, "rate_in_usd", None)) or Decimal("0"),
            token_x_get=Decimal("0"),
            token_y_get=Decimal("0"),
            rate_xy_get=Decimal("0"),
            upper_binid=upper_bin,
            lower_binid=lower_bin,
            status="process",
        )
    except RuntimeError:
        crud_sessions.set_session_status(db, session.session_id, "error")
        wallet_obj.status = "free"
        wallet_obj.session_id = None
        db.commit()
        raise

    sdk_payload = {
        "pool_pubkey": getattr(pool, "pool_pubkey", ""),
        "user_pubkey": wallet_obj.user_pubkey,
        "user_encrypted_key": wallet_obj.user_encrypted_key,
        "token_x_amount": float(amount_x),
        "token_y_amount": float(amount_y),
        "lower_binid": lower_bin,
        "upper_binid": upper_bin,
    }
    sdk_response, sdk_error = place_liquidity(sdk_payload)

    if sdk_error or not sdk_response:
        crud_positions.update_position(db, position, status="err_start")
        crud_sessions.set_session_status(db, session.session_id, "error")
        wallet_obj.status = "free"
        wallet_obj.session_id = None
        db.commit()
        logger.warning("[SESSION_OPEN] SDK error pool=%s wallet=%s err=%s", pool_id, wallet, sdk_error)
        raise ValueError(str(sdk_error or "sdk_error"))

    token_x_placed = _parse_decimal(sdk_response.get("token_x_placed"))
    token_y_placed = _parse_decimal(sdk_response.get("token_y_placed"))
    if token_x_placed is None:
        token_x_placed = Decimal("0")
    if token_y_placed is None:
        token_y_placed = Decimal("0")

    crud_positions.update_position(
        db,
        position,
        status="on",
        position_pubkey=sdk_response.get("position_pubkey"),
        upper_binid=sdk_response.get("upper_binid", upper_bin),
        lower_binid=sdk_response.get("lower_binid", lower_bin),
        token_x_send=token_x_placed,
        token_y_send=token_y_placed,
    )
    session.token_x_amount = token_x_placed
    session.token_y_amount = token_y_placed
    session.status = "on"
    db.commit()
    db.refresh(session)

    log_sdk_transaction(
        db=db,
        tx_type="start",
        gas_fee_sol=sdk_response.get("gas_fee_sol"),
        tx_signature=sdk_response.get("txid"),
        user_ulid=getattr(admin, "user_ulid", None),
        session_id=session.session_id,
        position_id=position.id,
    )

    logger.info(
        "[SESSION_OPEN] pool=%s wallet=%s mode=%s start_bin=%s vector=%s lower=%s upper=%s amount_x=%s amount_y=%s position=%s txid=%s",
        pool_id,
        wallet,
        mode.mode,
        start_bin,
        vector,
        lower_bin,
        upper_bin,
        token_x_placed,
        token_y_placed,
        sdk_response.get("position_pubkey"),
        sdk_response.get("txid"),
    )
    return {
        "session": session,
        "position": position,
        "sdk_response": sdk_response,
    }


def stop_liquidity(
    db: Session,
    *,
    admin,
    session_id: int,
) -> dict[str, Any]:
    session = crud_sessions.get_session_by_session_id(db, session_id)
    if not session:
        raise ValueError("session_not_found")
    if getattr(session, "status", None) == "closed":
        raise ValueError("session_already_closed")

    position = crud_positions.get_latest_by_session(db, session_id)
    if not position or getattr(position, "status", None) in {"closed", "err_start"}:
        crud_sessions.close_session(db, session_id)
        return {"txid": None, "history": None}

    wallet_obj = crud_wallets.get_wallet_by_session_id(db, session.session_id)
    if not wallet_obj:
        crud_positions.update_position(db, position, status="err_stop")
        raise ValueError("wallet_not_found")

    if not getattr(position, "position_pubkey", None):
        crud_positions.update_position(db, position, status="err_stop")
        raise ValueError("invalid_input")

    sdk_payload = {
        "pool_pubkey": getattr(position, "pool_pubkey", ""),
        "user_pubkey": wallet_obj.user_pubkey,
        "user_encrypted_key": wallet_obj.user_encrypted_key,
        "position_pubkey": position.position_pubkey,
    }
    sdk_response, sdk_error = remove_liquidity(sdk_payload)

    if sdk_error or not sdk_response:
        if sdk_error == "position_not_found":
            crud_positions.update_position(db, position, status="closed", closed_at=datetime.now())
            crud_sessions.close_session(db, session_id)
            return {"txid": None, "history": None}

        crud_positions.update_position(db, position, status="err_stop")
        raise ValueError(str(sdk_error or "sdk_error"))

    token_x_removed = _parse_decimal(sdk_response.get("token_x_removed"))
    token_y_removed = _parse_decimal(sdk_response.get("token_y_removed"))
    if token_x_removed is None:
        token_x_removed = Decimal("0")
    if token_y_removed is None:
        token_y_removed = Decimal("0")
    rate_xy_get = _parse_decimal(sdk_response.get("rate_xy")) or _parse_decimal(sdk_response.get("rate_xy_get"))
    if rate_xy_get is None:
        rate_xy_get = _parse_decimal(crud_settings.get_setting_by_key(db, "rate_sol_usd"))
    if rate_xy_get is None:
        rate_xy_get = _parse_decimal(getattr(position, "rate_xy_get", None))

    crud_positions.update_position(
        db,
        position,
        status="closed",
        closed_at=datetime.now(),
        token_x_get=token_x_removed,
        token_y_get=token_y_removed,
        rate_xy_get=rate_xy_get if rate_xy_get is not None else Decimal("0"),
    )

    crud_sessions.close_session(db, session_id)

    txid = sdk_response.get("txid")
    log_sdk_transaction(
        db=db,
        tx_type="stop",
        gas_fee_sol=sdk_response.get("gas_fee_sol"),
        tx_signature=txid,
        user_ulid=getattr(admin, "user_ulid", None),
        session_id=session.session_id,
        position_id=position.id,
    )

    history_record = None
    history_data, history_err = fetch_position_txid(txid) if txid else (None, None)
    if history_err:
        logger.warning("[SESSION_CLOSE] txid fetch error txid=%s err=%s", txid, history_err)
    if history_data and history_data.get("success") and history_data.get("it_is_position", True):
        pool = crud_pools.get_pool_by_id(db, getattr(position, "pool_id", None))
        token_x_pubkey = getattr(pool, "token_x_pubkey", None) if pool else None
        token_y_pubkey = getattr(pool, "token_y_pubkey", None) if pool else None
        rate_sol_usd = _parse_decimal(crud_settings.get_setting_by_key(db, "rate_sol_usd")) or Decimal("0")

        tokens = history_data.get("tokens") or []
        claim_fees = history_data.get("claim_fees") or []

        hx_amount = _extract_amount(tokens, token_x_pubkey)
        hy_amount = _extract_amount(tokens, token_y_pubkey)
        fee_x_amount = _extract_amount(claim_fees, token_x_pubkey)
        fee_y_amount = _extract_amount(claim_fees, token_y_pubkey)

        token_x_usd = hx_amount * rate_sol_usd
        token_y_usd = hy_amount
        total_xy_usd = token_x_usd + token_y_usd

        total_fee_usd = fee_x_amount * rate_sol_usd + fee_y_amount

        token_side = "xy"
        if token_x_usd > token_y_usd:
            token_side = "x"
        elif token_y_usd > token_x_usd:
            token_side = "y"

        binid_last = getattr(pool, "current_binid", None) or getattr(position, "upper_binid", None) or 0

        try:
            history_record = crud_history.create_history(
                db,
                session_id=session.session_id,
                position_id=position.id,
                trademode=getattr(position, "trademode", ""),
                binid_last=int(binid_last) if binid_last is not None else 0,
                rate_sol_usd=rate_sol_usd,
                token_x_amount=hx_amount,
                token_y_amount=hy_amount,
                total_xy_usd=total_xy_usd,
                fee_x_amount=fee_x_amount,
                fee_y_amount=fee_y_amount,
                total_fee_usd=total_fee_usd,
                token_side=token_side,
                total_usd=total_xy_usd + total_fee_usd,
                closed_at=datetime.now(),
            )
        except Exception:
            logger.exception("[SESSION_CLOSE] failed to write history txid=%s", txid)

    logger.info(
        "[SESSION_CLOSE] session_id=%s position_id=%s txid=%s token_x_removed=%s token_y_removed=%s",
        session_id,
        position.id,
        txid,
        token_x_removed,
        token_y_removed,
    )

    return {"txid": txid, "history": history_record, "position": position, "session": session}
