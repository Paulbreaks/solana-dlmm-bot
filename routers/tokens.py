from __future__ import annotations

import logging
import re

import requests
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from config import settings
from constants.endpoints import SDK_URL, TOKENS_TOKEN_INFO
from constants.roles import POWER_ADMIN_ROLES
from crud import tokens as crud_tokens
from database import get_db
from schemas.tokens import TokenCreate, TokenRead
from utils.auth import get_current_user, require_power
from utils.templates import templates

router = APIRouter()
logger = logging.getLogger(__name__)
_POWER_ROLES = tuple(sorted(POWER_ADMIN_ROLES))

_TOKEN_PUBKEY_REGEX = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
READ_TIMEOUT = settings.read_request_timeout

MAX_DECIMALS = 18  # Солана-совместимые токены не выходят за этот диапазон

# ---------------------------------------------------------------------------
# Validators
# ---------------------------------------------------------------------------


def _validate_pubkey(token_pubkey: str) -> str:
    """Проверить формат адреса токена."""
    value = (token_pubkey or "").strip()
    if not _TOKEN_PUBKEY_REGEX.match(value):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="token_invalid_mint",
        )
    return value


def _normalize_symbol(symbol: str) -> str:
    """Нормализовать тикер токена."""
    value = (symbol or "").strip()
    if not value:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="invalid_input")
    return value.upper()


def _fetch_token_info(token_pubkey: str) -> dict[str, object]:
    """Запросить данные токена из SDK."""
    url = f"{SDK_URL}{TOKENS_TOKEN_INFO}"
    payload = {"token_pubkey": token_pubkey}
    try:
        response = requests.post(url, json=payload, timeout=READ_TIMEOUT)
        response.raise_for_status()
    except requests.Timeout as exc:
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail="sdk_timeout") from exc
    except requests.RequestException as exc:
        logger.exception("[TOKENS] token_info request failed for %s", token_pubkey)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="sdk_unavailable") from exc

    try:
        data = response.json()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="sdk_invalid_response") from exc

    if not isinstance(data, dict):
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="sdk_invalid_response")

    if not data.get("success"):
        message = data.get("error") or data.get("message") or "token_info_failed"
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(message))

    decimals_raw = data.get("token_decimals")
    try:
        decimals = int(decimals_raw)
    except (TypeError, ValueError):
        logger.warning("[TOKENS] token_info missing decimals for %s: %s", token_pubkey, decimals_raw)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="token_info_failed") from None

    if decimals < 0 or decimals > MAX_DECIMALS:
        logger.warning("[TOKENS] token_info invalid decimals for %s: %s", token_pubkey, decimals)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="token_info_failed")

    data["token_decimals"] = decimals
    return data


# ---------------------------------------------------------------------------
# HTML handlers
# ---------------------------------------------------------------------------


@router.get("/tokens", response_class=HTMLResponse)
def tokens_page(
    request: Request,
    db: Session = Depends(get_db),
    admin=Depends(get_current_user),
):
    """Показать HTML-страницу списка whitelisted токенов."""
    tokens = crud_tokens.get_all(db)
    return templates.TemplateResponse(
        "admin/tokens/list.html",
        {
            "request": request,
            "admin": admin,
            "tokens": tokens,
        },
    )


# ---------------------------------------------------------------------------
# JSON API
# ---------------------------------------------------------------------------


@router.get("/tokens/list", response_model=list[TokenRead])
def list_tokens_api(
    db: Session = Depends(get_db),
    _: object = Depends(get_current_user),
) -> list[TokenRead]:
    """Вернуть токены в формате API для JS."""
    tokens = crud_tokens.get_all(db)
    return [TokenRead.model_validate(token) for token in tokens]


@router.post("/tokens", response_model=TokenRead, status_code=status.HTTP_201_CREATED)
def create_token(
    payload: TokenCreate,
    db: Session = Depends(get_db),
    _: object = Depends(require_power(*_POWER_ROLES)),
) -> TokenRead:
    """Добавить новый токен в whitelist."""
    token_pubkey = _validate_pubkey(payload.token_pubkey)
    symbol = _normalize_symbol(payload.symbol)
    logo_uri = payload.logo_uri or None
    token_info = _fetch_token_info(token_pubkey)
    token_decimal = int(token_info.get("token_decimals"))

    try:
        token = crud_tokens.create(
            db=db,
            token_pubkey=token_pubkey,
            symbol=symbol,
            token_decimal=token_decimal,
            logo_uri=logo_uri,
        )
    except ValueError as exc:
        if str(exc) == "token_exists":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="token_exists") from exc
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="token_create_fail") from exc
    except RuntimeError as exc:
        logger.exception("[TOKENS] DB error on create")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="server_error") from exc

    return TokenRead.model_validate(token)


@router.delete("/tokens/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_token(
    token_id: int,
    db: Session = Depends(get_db),
    _: object = Depends(require_power(*_POWER_ROLES)),
) -> None:
    """Удалить whitelisted токен по id."""
    token = crud_tokens.get_by_id(db, token_id)
    if not token:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="token_not_found")

    try:
        crud_tokens.delete(db, token)
    except RuntimeError as exc:
        logger.exception("[TOKENS] DB error on delete")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="server_error") from exc
