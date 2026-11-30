from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any

import requests
from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy.orm import Session

from config import settings
from constants.endpoints import (
    SDK_URL,
    WALLET_BALANCE,
    WALLET_CREATE,
    WALLET_TRANSFER,
)
from constants.tokens import NATIVE_SOL_MINT, STABLE_TOKEN_SYMBOLS
from crud import settings as crud_settings
from crud import tokens as crud_tokens
from crud import wallets as crud_wallets
from database import get_db
from schemas.wallets import WalletCreate, WalletRead
from services.transactions import log_sdk_transaction
from utils.auth import get_current_user, require_power
from utils.math_utils import round_2dp, round_6dp, to_decimal
from utils.messages import resolve_error_message
from utils.templates import templates

router = APIRouter(prefix="/wallets", tags=["wallets"])
logger = logging.getLogger(__name__)

READ_TIMEOUT = settings.read_request_timeout
WRITE_TIMEOUT = settings.write_request_timeout

_POWER_ROLES = ("boss",)


# ------------------------------------------------------------------------------
# HELPERS
# ------------------------------------------------------------------------------


def _as_int(value: Any) -> int:
    """Безопасно приводит значение к int, возвращая 0 при ошибке."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _to_decimal(value: Any, default: Decimal = Decimal("0")) -> Decimal:
    """Безопасно приводит значение к Decimal, возвращая default при ошибке."""
    try:
        return to_decimal(value)
    except ValueError:
        return default


def _fetch_wallet_state(user_pubkey: str) -> tuple[dict[str, Any] | None, str | None]:
    """Читает состояние кошелька через SDK, возвращая (данные, код_ошибки)."""
    url = f"{SDK_URL}{WALLET_BALANCE}"
    try:
        response = requests.post(
            url,
            json={"user_pubkey": user_pubkey},
            timeout=READ_TIMEOUT,
        )
        response.raise_for_status()
    except requests.Timeout:
        return None, "sdk_timeout"
    except requests.RequestException:
        logger.exception("[WALLET SDK] request error")
        return None, "sdk_unavailable"

    try:
        data = response.json()
    except ValueError:
        return None, "sdk_invalid_response"

    if not isinstance(data, dict):
        return None, "sdk_invalid_response"

    if not data.get("success"):
        message = data.get("error") or data.get("message") or "sdk_error"
        return None, str(message)

    return data, None


def _load_wallet_display_tokens(db: Session) -> list:
    """Возвращает токены из whitelist, исключая нативную SOL."""
    native_lower = NATIVE_SOL_MINT.lower()
    tokens = []
    for token in crud_tokens.get_all(db):
        mint = (token.token_pubkey or "").strip()
        if not mint:
            continue
        if mint.lower() == native_lower:
            continue
        tokens.append(token)
    return tokens


# ---------------------------------------------------------------------------
# HTML PAGE HANDLERS
# ---------------------------------------------------------------------------


# ------------------------------ LIST WALLETs -------------------------------
@router.get("", response_class=HTMLResponse)
def list_wallets(
    request: Request,
    db: Session = Depends(get_db),
    admin=Depends(get_current_user),
):
    """Страница списка кошельков."""
    wallets = crud_wallets.get_all_wallets(db)
    tokens = _load_wallet_display_tokens(db)
    return templates.TemplateResponse(
        "admin/wallets/list.html",
        {
            "request": request,
            "wallets": wallets,
            "tokens": tokens,
            "admin": admin,
        },
    )


# ------------------------------ FRAGMENTS -------------------------------------
@router.get("/fragment", response_class=HTMLResponse)
def wallets_fragment(
    request: Request,
    db: Session = Depends(get_db),
    _: object = Depends(get_current_user),
):
    """Фрагмент таблицы кошельков для AJAX-обновлений."""
    wallets = crud_wallets.get_all_wallets(db)
    tokens = _load_wallet_display_tokens(db)
    return templates.TemplateResponse(
        "admin/wallets/_table_body.html",
        {
            "request": request,
            "wallets": wallets,
            "tokens": tokens,
        },
    )


# ---------------------------- WALLET EXCHANGE ----------------------------------
@router.get("/{wallet_id}/exchange", response_class=HTMLResponse)
def wallet_exchange(
    request: Request,
    wallet_id: int,
    db: Session = Depends(get_db),
    admin=Depends(get_current_user),
):
    """Страница обмена и вывода средств из кошелька."""
    wallet = crud_wallets.get_wallet_by_id(db, wallet_id)
    if not wallet:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="wallet_not_found")

    sdk_state, error = _fetch_wallet_state(wallet.user_pubkey)
    if not sdk_state:
        logger.warning("[WALLET] failed to fetch balance: %s", error)
        sdk_state = {}

    sol_balance = _to_decimal(sdk_state.get("user_sol_balance"))

    settings_rate = crud_settings.get_setting_by_key(db, "rate_sol_usd")
    sol_price_usd = _to_decimal(settings_rate)

    min_sol_left_raw = crud_settings.get_setting_by_key(db, "min_sol_left")
    min_sol_left = _to_decimal(min_sol_left_raw, Decimal("0.01"))

    sdk_tokens: dict[str, dict[str, Any]] = {}
    for entry in sdk_state.get("tokens") or []:
        mint = (entry.get("token_pubkey") or "").strip().lower()
        if not mint:
            continue
        sdk_tokens[mint] = entry

    tokens_data: list[dict[str, Any]] = []
    for token in _load_wallet_display_tokens(db):
        token_mint = (token.token_pubkey or "").strip()
        if not token_mint:
            continue
        entry = sdk_tokens.get(token_mint.lower(), {})
        amount = _to_decimal(entry.get("token_amount"))
        decimals_from_sdk = _as_int(entry.get("token_decimals"))
        decimals = decimals_from_sdk or getattr(token, "token_decimal", 0) or 0
        has_balance = amount > Decimal("0")
        if token.symbol in STABLE_TOKEN_SYMBOLS:
            amount_display = str(round_2dp(amount))
        else:
            amount_display = str(round_6dp(amount))
        tokens_data.append(
            {
                "mint": token_mint,
                "symbol": token.symbol,
                "amount": amount_display,
                "decimals": decimals,
                "can_exchange": has_balance,
            }
        )

    error_text = None
    if error:
        error_text = resolve_error_message(error) or str(error)

    return templates.TemplateResponse(
        "admin/wallets/exchange.html",
        {
            "request": request,
            "admin": admin,
            "admin_wallets": ((admin.wallets or "").split() if getattr(admin, "wallets", None) else []),
            "wallet": wallet,
            "tokens": tokens_data,
            "sol_balance": str(round_6dp(sol_balance)),
            "sol_price_usd": str(round_2dp(sol_price_usd)),
            "sol_mint": NATIVE_SOL_MINT,
            "min_sol_left": str(round_6dp(min_sol_left)),
            "error": error_text,
        },
    )


# ------------------------------------------------------------------------------
# API HANDLERS
# ------------------------------------------------------------------------------


# ------------------------------ CREATE WALLET ---------------------------------
@router.post("", response_model=WalletRead, status_code=status.HTTP_201_CREATED)
def create_wallet(
    payload: WalletCreate,
    db: Session = Depends(get_db),
    admin=Depends(require_power(*_POWER_ROLES)),
) -> WalletRead:
    """Создать кошелёк через SDK и сохранить его в БД."""
    url = f"{SDK_URL}{WALLET_CREATE}"

    try:
        response = requests.post(url, json={}, timeout=WRITE_TIMEOUT)
        response.raise_for_status()
    except requests.Timeout as exc:
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail="sdk_timeout") from exc
    except requests.RequestException as exc:
        logger.exception("[WALLET SDK] http error")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="sdk_unavailable") from exc

    try:
        data = response.json()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="sdk_invalid_response") from exc

    if not isinstance(data, dict) or not data.get("success"):
        message = ""
        if isinstance(data, dict):
            message = str(data.get("error") or data.get("message") or "")
        detail = message or "sdk_error"
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=detail)

    user_pubkey = data.get("user_pubkey")
    user_encrypted_key = data.get("user_encrypted_key")
    if not user_pubkey or not user_encrypted_key:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="wallet_creation_failed")

    try:
        wallet = crud_wallets.create_wallet(
            db=db,
            wallet_type=payload.wallet_type,
            user_ulid=admin.user_ulid,
            user_pubkey=user_pubkey,
            user_encrypted_key=user_encrypted_key,
        )
    except ValueError as exc:
        code = str(exc)
        if code == "wallet_exists":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="wallet_taken") from exc
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="wallet_creation_failed") from exc
    except RuntimeError as exc:
        logger.exception("[WALLET] db error on create")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="server_error") from exc

    return WalletRead.model_validate(wallet)


# ------------------------------ DELETE WALLET ---------------------------------
@router.delete("/{wallet_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_wallet(
    wallet_id: int,
    db: Session = Depends(get_db),
    _: object = Depends(require_power(*_POWER_ROLES)),
) -> None:
    """Удалить кошелёк, если он свободен."""
    wallet = crud_wallets.get_wallet_by_id(db, wallet_id)
    if not wallet:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="wallet_not_found")

    if (wallet.status or "").lower() != "free":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="wallet_delete_impossible",
        )

    try:
        crud_wallets.delete_wallet(db, wallet)
    except RuntimeError as exc:
        logger.exception("[WALLET] db error on delete")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="server_error") from exc


# ------------------------------ GET WALLET BALANCE -----------------------------
@router.get("/balance/{pubkey}")
def get_wallet_balance(
    pubkey: str,
    db: Session = Depends(get_db),
    _: object = Depends(get_current_user),
):
    """Вернуть балансы кошелька через SDK."""
    data, error = _fetch_wallet_state(pubkey)
    if error or not data:
        status_code = status.HTTP_502_BAD_GATEWAY
        if error == "sdk_timeout":
            status_code = status.HTTP_504_GATEWAY_TIMEOUT
        return JSONResponse({"error": str(error)}, status_code=status_code)

    sol_balance = _to_decimal(data.get("user_sol_balance"))
    tokens_raw = data.get("tokens") or []
    sdk_tokens: dict[str, dict[str, Any]] = {}
    for entry in tokens_raw:
        mint = (entry.get("token_pubkey") or "").strip().lower()
        if not mint:
            continue
        sdk_tokens[mint] = entry

    tokens_response: list[dict[str, Any]] = []
    for token in _load_wallet_display_tokens(db):
        mint = (token.token_pubkey or "").strip()
        if not mint:
            continue
        entry = sdk_tokens.get(mint.lower(), {})
        amount = _to_decimal(entry.get("token_amount"))
        if token.symbol in STABLE_TOKEN_SYMBOLS:
            amount_str = str(round_2dp(amount))
        else:
            amount_str = str(round_6dp(amount))
        tokens_response.append({"symbol": token.symbol, "amount": amount_str})

    return JSONResponse(
        {
            "sol": str(round_6dp(sol_balance)),
            "tokens": tokens_response,
        }
    )


# -------------------------- TRANSFER TOKENS FROM WALLET --------------------------
@router.post("/transfer")
def transfer_token_from_wallet(
    request: Request,
    wallet_pubkey: str = Form(...),
    token_mint: str = Form(...),
    amount: str = Form(...),
    recipient_pubkey: str = Form(...),
    native_sol: str = Form(...),
    db: Session = Depends(get_db),
    admin=Depends(require_power(*_POWER_ROLES)),
):
    """Перевод токенов или SOL с кошелька."""
    wallet = crud_wallets.get_wallet_by_pubkey(db, wallet_pubkey)
    if not wallet or not wallet.user_encrypted_key:
        return JSONResponse(
            content={"error": "wallet_not_found"},
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    raw_amount = amount.replace(",", ".") if isinstance(amount, str) else amount
    amount_dec = _to_decimal(raw_amount)

    if amount_dec <= 0:
        return JSONResponse(
            content={"error": "amount_invalid"},
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    is_native = isinstance(native_sol, str) and native_sol.lower() == "true"

    # Проверка привязанных кошельков администратора (если список задан)
    admin_wallets_raw = getattr(admin, "wallets", "") or ""
    admin_wallets = {w.strip() for w in admin_wallets_raw.split() if w.strip()}
    if admin_wallets and recipient_pubkey not in admin_wallets:
        return JSONResponse(
            content={"error": "recipient_not_allowed"},
            status_code=status.HTTP_403_FORBIDDEN,
        )
    payload = {
        "user_pubkey": wallet.user_pubkey,
        "user_encrypted_key": wallet.user_encrypted_key,
        "recipient_pubkey": recipient_pubkey,
        "token_amount": str(amount_dec),
    }
    if not is_native:
        payload["token_pubkey"] = token_mint

    url = f"{SDK_URL}{WALLET_TRANSFER}"
    try:
        response = requests.post(url, json=payload, timeout=WRITE_TIMEOUT)
        response.raise_for_status()
    except requests.Timeout:
        return JSONResponse(
            content={"error": "sdk_timeout"},
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
        )
    except requests.RequestException:
        logger.exception("[TRANSFER] http error")
        return JSONResponse(
            content={"error": "sdk_unavailable"},
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    try:
        data = response.json()
    except ValueError:
        return JSONResponse(
            content={"error": "sdk_invalid_response"},
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    if not isinstance(data, dict) or not data.get("success"):
        message = ""
        if isinstance(data, dict):
            message = str(data.get("error") or data.get("message") or "")
        return JSONResponse(
            content={"error": message or "sdk_error"},
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    logger.info(
        "[TRANSFER] SDK response success txid=%s gas_fee_sol=%s",
        data.get("txid"),
        data.get("gas_fee_sol"),
    )

    txid = data.get("txid")
    log_sdk_transaction(
        db=db,
        tx_type="withdraw",
        user_ulid=getattr(admin, "user_ulid", None),
        gas_fee_sol=data.get("gas_fee_sol"),
        tx_signature=txid,
    )

    return JSONResponse({"success": True, "txid": txid, "message": data.get("message")})
