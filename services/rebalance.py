from __future__ import annotations

import logging
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from crud import history as crud_history
from crud import pools as crud_pools
from crud import positions as crud_positions
from crud import sessions as crud_sessions
from crud import settings as crud_settings
from crud import trademodes as crud_trademodes
from crud import wallets as crud_wallets
from models import History
from services.admin_alerts import notify_admin
from services.liquidity import _extract_amount, _parse_decimal
from services.sdk_client import (
    fetch_pool_user_balances,
    fetch_position_txid,
    fetch_wallet_balance,
    place_liquidity,
    remove_liquidity,
)
from services.transactions import log_sdk_transaction

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _mark_session_status(db: Session, session_id: int, status: str) -> None:
    """Ставит статус сессии и время обновления."""
    session = crud_sessions.get_session_by_session_id(db, session_id)
    if not session:
        return
    session.status = status
    session.updated_at = datetime.now()
    db.commit()
    db.refresh(session)


def _mark_position_status(db: Session, position, *, status: str, closed: bool = False) -> None:
    """Обновляет статус позиции и временные метки."""
    crud_positions.update_position(
        db,
        position,
        status=status,
        updated_at=datetime.now(),
        closed_at=datetime.now() if closed else getattr(position, "closed_at", None),
    )


def _safe_int(value: Any) -> int | None:
    """Безопасное преобразование в int."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _get_last_history(db: Session, session_id: int) -> History | None:
    """Возвращает последнюю запись history по сессии."""
    return db.query(History).filter(History.session_id == session_id).order_by(History.closed_at.desc()).first()


# ---------------------------------------------------------------------------
# Основные функции ребаланса
# ---------------------------------------------------------------------------


# Вывод ликвидности перед ребалансом и закрытие позиции
def withdraw_before_rebalance(db: Session, position: Any, *, admin=None) -> dict[str, Any]:
    """Выводит ликвидность перед ребалансом и закрывает позицию."""
    logs: list[str] = []
    session_id = getattr(position, "session_id", None)
    session = crud_sessions.get_session_by_session_id(db, session_id) if session_id else None
    if not session or getattr(session, "status", None) != "on":
        logger.info(
            "[REBALANCE] session not ready session_id=%s status=%s",
            session_id,
            getattr(session, "status", None) if session else None,
        )
        return {"success": False, "logs": logs, "reason": "session_not_active"}

    _mark_session_status(db, session.session_id, "process")
    _mark_position_status(db, position, status="process")

    wallet = crud_wallets.get_wallet_by_session_id(db, session.session_id)
    if not wallet:
        logger.warning("[REBALANCE] wallet not found for session=%s", session.session_id)
        _mark_position_status(db, position, status="err_stop")
        _mark_session_status(db, session.session_id, "on")
        notify_admin(f"rebalance withdraw failed: wallet not found session={session.session_id}")
        return {"success": False, "logs": logs, "reason": "wallet_not_found"}

    payload = {
        "pool_pubkey": getattr(position, "pool_pubkey", ""),
        "user_pubkey": wallet.user_pubkey,
        "user_encrypted_key": wallet.user_encrypted_key,
        "position_pubkey": getattr(position, "position_pubkey", ""),
    }

    sdk_response: dict[str, Any] | None = None
    sdk_error: str | None = None

    for attempt in range(1, 4):
        sdk_response, sdk_error = remove_liquidity(payload)

        if sdk_response and not sdk_error:
            break

        if sdk_error == "position_not_found":
            if attempt == 1:
                _mark_position_status(db, position, status="closed", closed=True)
                try:
                    crud_sessions.close_session(db, session.session_id)
                except Exception:
                    _mark_session_status(db, session.session_id, "closed")
                notify_admin(f"rebalance withdraw: position not found session={session.session_id} position={getattr(position, 'id', None)}")
                return {"success": False, "logs": logs, "reason": "position_not_found"}

            _mark_position_status(db, position, status="closed", closed=True)
            try:
                crud_sessions.close_session(db, session.session_id)
            except Exception:
                _mark_session_status(db, session.session_id, "closed")
            return {"success": True, "logs": logs, "reason": "position_not_found_retry"}

        if sdk_error and sdk_error != "sdk_timeout":
            if attempt == 1:
                _mark_position_status(db, position, status="err_stop")
                _mark_session_status(db, session.session_id, "on")
            else:
                _mark_position_status(db, position, status="err_stop", closed=True)
                try:
                    crud_sessions.close_session(db, session.session_id)
                except Exception:
                    _mark_session_status(db, session.session_id, "closed")
            notify_admin(f"rebalance withdraw error session={session.session_id} position={getattr(position, 'id', None)} err={sdk_error}")
            return {"success": False, "logs": logs, "reason": sdk_error}

        if sdk_error == "sdk_timeout" and attempt < 3:
            logger.info(
                "[REBALANCE] withdraw attempt %s timeout session_id=%s position_id=%s",
                attempt,
                session.session_id,
                getattr(position, "id", None),
            )
            continue

    if sdk_error == "sdk_timeout" and not sdk_response:
        _mark_position_status(db, position, status="err_stop")
        _mark_session_status(db, session.session_id, "on")
        notify_admin(f"rebalance withdraw error session={session.session_id} position={getattr(position, 'id', None)} err=withdraw_timeout_3_attempts")
        return {"success": False, "logs": logs, "reason": "withdraw_timeout_3_attempts"}

    token_x_removed = _parse_decimal(sdk_response.get("token_x_removed")) or Decimal("0")
    token_y_removed = _parse_decimal(sdk_response.get("token_y_removed")) or Decimal("0")
    rate_xy_get = _parse_decimal(sdk_response.get("rate_xy")) or _parse_decimal(sdk_response.get("rate_xy_get"))
    if rate_xy_get is None:
        rate_xy_get = _parse_decimal(crud_settings.get_setting_by_key(db, "rate_sol_usd"))
    if rate_xy_get is None:
        rate_xy_get = _parse_decimal(getattr(position, "rate_xy_get", None)) or Decimal("0")

    crud_positions.update_position(
        db,
        position,
        status="closed",
        closed_at=datetime.now(),
        updated_at=datetime.now(),
        token_x_get=token_x_removed,
        token_y_get=token_y_removed,
        rate_xy_get=rate_xy_get,
    )

    txid = sdk_response.get("txid")
    log_sdk_transaction(
        db=db,
        tx_type="stop",
        gas_fee_sol=sdk_response.get("gas_fee_sol"),
        tx_signature=txid,
        user_ulid=getattr(admin, "user_ulid", None),
        session_id=session.session_id,
        position_id=getattr(position, "id", None),
    )

    history_record = None
    history_data, history_err = fetch_position_txid(txid) if txid else (None, None)
    if history_err:
        logger.warning("[REBALANCE] txid fetch error txid=%s err=%s", txid, history_err)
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
            logger.exception("[REBALANCE] failed to write history txid=%s", txid)

    _mark_session_status(db, session.session_id, "process")

    logger.info(
        "[REBALANCE] withdraw done session_id=%s position_id=%s txid=%s token_x_removed=%s token_y_removed=%s",
        session.session_id,
        getattr(position, "id", None),
        txid,
        token_x_removed,
        token_y_removed,
    )

    return {
        "success": True,
        "txid": txid,
        "history": history_record,
        "position": position,
        "session": session,
    }


# Старт новой позиции после ребаланс-триггера REB-STANDARD
def rebalance_standard(db: Session, *, session_id: int, admin=None) -> dict[str, Any]:
    """Старт новой позиции после ребаланс-триггера REB-STANDARD."""
    session = crud_sessions.get_session_by_session_id(db, session_id)
    if not session:
        return {"success": False, "reason": "session_not_found"}

    pool = crud_pools.get_pool_by_id(db, getattr(session, "pool_id", None))
    if not pool:
        return {"success": False, "reason": "pool_not_existing"}

    mode = crud_trademodes.get_by_name(db, getattr(session, "trademode", None))
    if not mode:
        return {"success": False, "reason": "mode_not_found"}

    last_history = _get_last_history(db, session.session_id)
    if not last_history:
        return {"success": False, "reason": "history_not_found"}

    binid_last = _safe_int(getattr(last_history, "binid_last", None))
    token_side = getattr(last_history, "token_side", None)
    if binid_last is None or token_side not in {"x", "y"}:
        return {"success": False, "reason": "history_invalid"}

    up_from_last = _safe_int(getattr(mode, "up_from_last_binid", None)) or 0
    down_from_last = _safe_int(getattr(mode, "down_from_last_binid", None)) or 0
    bins_up_rebalance = _safe_int(getattr(mode, "bins_up_rebalance", None)) or 0
    bins_down_rebalance = _safe_int(getattr(mode, "bins_down_rebalance", None)) or 0

    if token_side == "x":
        start_range_bin = binid_last + up_from_last
        lower_bin = start_range_bin
        upper_bin = start_range_bin + bins_up_rebalance
        vector = "up"
    else:
        start_range_bin = binid_last - down_from_last
        upper_bin = start_range_bin
        lower_bin = start_range_bin - bins_down_rebalance
        vector = "down"

    wallet = crud_wallets.get_wallet_by_session_id(db, session.session_id)
    if not wallet:
        return {"success": False, "reason": "wallet_not_found"}

    sol_reserve = _parse_decimal(crud_settings.get_setting_by_key(db, "sol_reserve")) or Decimal("0")
    extra_reserve = _parse_decimal(crud_settings.get_setting_by_key(db, "extra_sol_reserve")) or Decimal("0")
    deploy_reserve = sol_reserve + extra_reserve

    sdk_wallet_data, _ = fetch_wallet_balance(wallet.user_pubkey)
    wallet_balance = _parse_decimal((sdk_wallet_data or {}).get("user_sol_balance")) or Decimal("0")
    token_x_amount = wallet_balance - deploy_reserve
    if token_x_amount < 0:
        token_x_amount = Decimal("0")

    pool_balances_data, _ = fetch_pool_user_balances(getattr(pool, "pool_pubkey", ""), wallet.user_pubkey) if getattr(pool, "pool_pubkey", None) else (None, None)
    token_y_amount = _parse_decimal((pool_balances_data or {}).get("token_y_balance")) or Decimal("0")

    token_x_amount = token_x_amount.quantize(Decimal("0.000001"))
    token_y_amount = token_y_amount.quantize(Decimal("0.000001"))

    if token_x_amount <= 0 and token_y_amount <= 0:
        return {"success": False, "reason": "wallet_balance_low"}

    position = crud_positions.create_position(
        db,
        session_id=session.session_id,
        trademode=getattr(mode, "mode", ""),
        pool_id=getattr(pool, "id", None),
        pool_pubkey=getattr(pool, "pool_pubkey", ""),
        user_pubkey=wallet.user_pubkey,
        user_encrypted_key=wallet.user_encrypted_key,
        position_pubkey=None,
        token_x_send=str(token_x_amount),
        token_y_send=str(token_y_amount),
        rate_xy_send=_parse_decimal((pool_balances_data or {}).get("rate_xy")) or _parse_decimal(getattr(pool, "rate_in_usd", None)) or Decimal("0"),
        token_x_get=Decimal("0"),
        token_y_get=Decimal("0"),
        rate_xy_get=Decimal("0"),
        upper_binid=upper_bin,
        lower_binid=lower_bin,
        status="process",
    )

    sdk_payload = {
        "pool_pubkey": getattr(pool, "pool_pubkey", ""),
        "user_pubkey": wallet.user_pubkey,
        "user_encrypted_key": wallet.user_encrypted_key,
        "token_x_amount": float(token_x_amount),
        "token_y_amount": float(token_y_amount),
        "lower_binid": lower_bin,
        "upper_binid": upper_bin,
    }
    sdk_response, sdk_error = place_liquidity(sdk_payload)

    if sdk_error or not sdk_response:
        crud_positions.update_position(db, position, status="err_start")
        crud_sessions.set_session_status(db, session.session_id, "error")
        notify_admin(f"rebalance start failed session={session.session_id} position={getattr(position, 'id', None)} err={sdk_error or 'sdk_error'}")
        return {"success": False, "reason": sdk_error or "sdk_error"}

    token_x_placed = _parse_decimal(sdk_response.get("token_x_placed")) or Decimal("0")
    token_y_placed = _parse_decimal(sdk_response.get("token_y_placed")) or Decimal("0")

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
    session.start_bin = start_range_bin
    session.vector = vector
    session.status = "on"
    session.updated_at = datetime.now()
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
        "[REBALANCE_START] session=%s mode=%s vector=%s start=%s lower=%s upper=%s amount_x=%s amount_y=%s txid=%s",
        session.session_id,
        getattr(mode, "mode", ""),
        vector,
        start_range_bin,
        lower_bin,
        upper_bin,
        token_x_placed,
        token_y_placed,
        sdk_response.get("txid"),
    )

    return {
        "success": True,
        "session": session,
        "position": position,
        "sdk_response": sdk_response,
    }


# Старт новой позиции после ребаланс-триггера REB-BIN-LIMIT
def rebalance_binlimit(db: Session, *, session_id: int, current_binid: int, admin=None) -> dict[str, Any]:
    """Старт новой позиции после триггера REB-BIN-LIMIT."""
    session = crud_sessions.get_session_by_session_id(db, session_id)
    if not session:
        return {"success": False, "reason": "session_not_found"}

    pool = crud_pools.get_pool_by_id(db, getattr(session, "pool_id", None))
    if not pool:
        return {"success": False, "reason": "pool_not_existing"}

    mode = crud_trademodes.get_by_name(db, getattr(session, "trademode", None))
    if not mode:
        return {"success": False, "reason": "mode_not_found"}

    vector = getattr(session, "vector", None)
    if vector not in {"up", "down"}:
        return {"success": False, "reason": "vector_invalid"}

    current_bin = _safe_int(current_binid)
    if current_bin is None:
        return {"success": False, "reason": "current_bin_invalid"}

    step_up = _safe_int(getattr(mode, "step_bins_limit_up", None)) or 0
    step_down = _safe_int(getattr(mode, "step_bins_limit_down", None)) or 0
    bins_up_rebalance = _safe_int(getattr(mode, "bins_up_rebalance", None)) or 0
    bins_down_rebalance = _safe_int(getattr(mode, "bins_down_rebalance", None)) or 0

    if vector == "up":
        start_range_bin = current_bin + step_up
        lower_bin = start_range_bin
        upper_bin = start_range_bin + bins_up_rebalance
    else:
        start_range_bin = current_bin - step_down
        upper_bin = start_range_bin
        lower_bin = start_range_bin - bins_down_rebalance

    wallet = crud_wallets.get_wallet_by_session_id(db, session.session_id)
    if not wallet:
        return {"success": False, "reason": "wallet_not_found"}

    sol_reserve = _parse_decimal(crud_settings.get_setting_by_key(db, "sol_reserve")) or Decimal("0")
    extra_reserve = _parse_decimal(crud_settings.get_setting_by_key(db, "extra_sol_reserve")) or Decimal("0")
    deploy_reserve = sol_reserve + extra_reserve

    sdk_wallet_data, _ = fetch_wallet_balance(wallet.user_pubkey)
    wallet_balance = _parse_decimal((sdk_wallet_data or {}).get("user_sol_balance")) or Decimal("0")
    token_x_amount = wallet_balance - deploy_reserve
    if token_x_amount < 0:
        token_x_amount = Decimal("0")

    pool_balances_data, _ = fetch_pool_user_balances(getattr(pool, "pool_pubkey", ""), wallet.user_pubkey) if getattr(pool, "pool_pubkey", None) else (None, None)
    token_y_amount = _parse_decimal((pool_balances_data or {}).get("token_y_balance")) or Decimal("0")

    token_x_amount = token_x_amount.quantize(Decimal("0.000001"))
    token_y_amount = token_y_amount.quantize(Decimal("0.000001"))

    if token_x_amount <= 0 and token_y_amount <= 0:
        return {"success": False, "reason": "wallet_balance_low"}

    position = crud_positions.create_position(
        db,
        session_id=session.session_id,
        trademode=getattr(mode, "mode", ""),
        pool_id=getattr(pool, "id", None),
        pool_pubkey=getattr(pool, "pool_pubkey", ""),
        user_pubkey=wallet.user_pubkey,
        user_encrypted_key=wallet.user_encrypted_key,
        position_pubkey=None,
        token_x_send=str(token_x_amount),
        token_y_send=str(token_y_amount),
        rate_xy_send=_parse_decimal((pool_balances_data or {}).get("rate_xy")) or _parse_decimal(getattr(pool, "rate_in_usd", None)) or Decimal("0"),
        token_x_get=Decimal("0"),
        token_y_get=Decimal("0"),
        rate_xy_get=Decimal("0"),
        upper_binid=upper_bin,
        lower_binid=lower_bin,
        status="process",
    )

    sdk_payload = {
        "pool_pubkey": getattr(pool, "pool_pubkey", ""),
        "user_pubkey": wallet.user_pubkey,
        "user_encrypted_key": wallet.user_encrypted_key,
        "token_x_amount": float(token_x_amount),
        "token_y_amount": float(token_y_amount),
        "lower_binid": lower_bin,
        "upper_binid": upper_bin,
    }
    sdk_response, sdk_error = place_liquidity(sdk_payload)

    if sdk_error or not sdk_response:
        crud_positions.update_position(db, position, status="err_start")
        crud_sessions.set_session_status(db, session.session_id, "error")
        notify_admin(f"rebalance start failed session={session.session_id} position={getattr(position, 'id', None)} err={sdk_error or 'sdk_error'}")
        return {"success": False, "reason": sdk_error or "sdk_error"}

    token_x_placed = _parse_decimal(sdk_response.get("token_x_placed")) or Decimal("0")
    token_y_placed = _parse_decimal(sdk_response.get("token_y_placed")) or Decimal("0")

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
    session.start_bin = start_range_bin
    session.vector = vector
    session.status = "on"
    session.updated_at = datetime.now()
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
        "[REBALANCE_BINLIMIT] session=%s mode=%s vector=%s start=%s lower=%s upper=%s amount_x=%s amount_y=%s txid=%s",
        session.session_id,
        getattr(mode, "mode", ""),
        vector,
        start_range_bin,
        lower_bin,
        upper_bin,
        token_x_placed,
        token_y_placed,
        sdk_response.get("txid"),
    )

    return {
        "success": True,
        "session": session,
        "position": position,
        "sdk_response": sdk_response,
    }
