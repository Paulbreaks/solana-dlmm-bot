import logging
from decimal import ROUND_DOWN, Decimal

import requests
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from config import settings
from constants.endpoints import SDK_URL, SWAP_EXPRESS
from constants.tokens import NATIVE_SOL_MINT
from crud import settings as crud_settings
from crud import wallets as crud_wallets
from database import get_db
from schemas.exchange import SwapRequest
from services.transactions import log_sdk_transaction
from utils.auth import require_power

router = APIRouter(prefix="/exchange", tags=["exchange"])
logger = logging.getLogger(__name__)
WRITE_TIMEOUT = settings.write_request_timeout
_ASSET_OPERATOR_ROLES = ("boss",)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _load_wallet(db: Session, wallet_pubkey: str):
    """Возвращает кошелёк и проверяет наличие ключа подписи."""
    wallet = crud_wallets.get_wallet_by_pubkey(db, wallet_pubkey)
    if not wallet or not wallet.user_encrypted_key:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="wallet_not_found")
    return wallet


def _floor_decimal(value: Decimal, decimals: int) -> Decimal:
    """Округляет по количеству знаков, всегда вниз."""
    if decimals < 0:
        raise ValueError("amount_invalid")
    if decimals == 0:
        return value.to_integral_value(rounding=ROUND_DOWN)
    quantum = Decimal(1).scaleb(-decimals)
    return value.quantize(quantum, rounding=ROUND_DOWN)


def _amount_to_raw(amount: Decimal, decimals: int) -> int:
    """Переводит human-amount в raw, проверяя знак."""
    if decimals < 0:
        raise ValueError("amount_invalid")
    scale = Decimal(10) ** decimals
    raw = (amount * scale).to_integral_value(rounding=ROUND_DOWN)
    if raw <= 0:
        raise ValueError("amount_invalid")
    return int(raw)


# ---------------------------------------------------------------------------
# JSON API
# ---------------------------------------------------------------------------


# -------------------------- SWAP TOKENS ------------------------------------
@router.post("/swap")
def swap_tokens(
    payload: SwapRequest,
    db: Session = Depends(get_db),
    admin=Depends(require_power(*_ASSET_OPERATOR_ROLES)),
):
    is_sol_give = payload.token_mint_give == NATIVE_SOL_MINT
    is_sol_get = payload.token_mint_get == NATIVE_SOL_MINT

    if is_sol_give and is_sol_get:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid_input")

    wallet = _load_wallet(db, payload.wallet_pubkey)

    try:
        amount_decimal = Decimal(str(payload.amount))
    except (ArithmeticError, ValueError, TypeError):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="amount_invalid") from None

    if amount_decimal <= 0:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="amount_invalid")

    decimals_for_raw = payload.decimals
    if is_sol_give:
        amount_decimal = _floor_decimal(amount_decimal, 4)
        decimals_for_raw = 9
    elif decimals_for_raw >= 0:
        amount_decimal = _floor_decimal(amount_decimal, decimals_for_raw)

    try:
        amount_raw = _amount_to_raw(amount_decimal, max(decimals_for_raw, 0))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="amount_invalid") from exc

    sdk_payload = {
        "user_pubkey": wallet.user_pubkey,
        "user_encrypted_key": wallet.user_encrypted_key,
        "token_pubkey_send": payload.token_mint_give,
        "token_pubkey_get": payload.token_mint_get,
        "amount_raw_send": str(amount_raw),
    }

    if payload.slippage_prc is not None:
        sdk_payload["slippage_prc"] = payload.slippage_prc

    priority_fee_sol_value = None
    if payload.priority_fee_lamports is not None:
        priority_fee_sol_value = float(Decimal(payload.priority_fee_lamports) / Decimal(1_000_000_000))
    else:
        default_priority = crud_settings.get_setting_by_key(db, "priority_fee_sol")
        if default_priority:
            try:
                default_decimal = Decimal(str(default_priority))
                if default_decimal > 0:
                    priority_fee_sol_value = float(default_decimal)
            except (ArithmeticError, ValueError):
                logger.warning("[SWAP] invalid priority_fee_sol setting: %s", default_priority)

    if priority_fee_sol_value is not None:
        sdk_payload["priority_fee_sol"] = priority_fee_sol_value

    if is_sol_give or is_sol_get:
        pass  # SDK сам обрабатывает wrap/unwarp для SOL

    sdk_url = f"{SDK_URL}{SWAP_EXPRESS}"
    logger.info("[SWAP] SDK POST %s wallet=%s amount_raw=%s", sdk_url, wallet.user_pubkey, amount_raw)

    try:
        response = requests.post(sdk_url, json=sdk_payload, timeout=WRITE_TIMEOUT)
        response.raise_for_status()
    except requests.Timeout as exc:
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail="sdk_timeout") from exc
    except requests.RequestException as exc:
        logger.exception("[SWAP] SDK request failed")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="sdk_unavailable") from exc

    try:
        data = response.json()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="sdk_invalid_response") from exc

    if not data.get("success"):
        message = data.get("error") or data.get("message") or "sdk_error"
        return JSONResponse({"success": False, "error": message}, status_code=status.HTTP_400_BAD_REQUEST)

    logger.info(
        "[SWAP] SDK response success txid=%s gas_fee_sol=%s",
        data.get("txid"),
        data.get("gas_fee_sol"),
    )

    tx_signature = data.get("txid")
    log_sdk_transaction(
        db=db,
        tx_type="swap",
        user_ulid=getattr(admin, "user_ulid", None),
        gas_fee_sol=data.get("gas_fee_sol"),
        tx_signature=tx_signature,
    )

    return JSONResponse({"success": True, "txid": tx_signature})
