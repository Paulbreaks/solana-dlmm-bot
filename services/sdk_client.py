from __future__ import annotations

import logging
from typing import Any

import requests

from config import settings
from constants.endpoints import (
    EXECUTE_PLACE_LIQUIDITY,
    EXECUTE_REMOVE_LIQUIDITY,
    POOLINFO_POSITION_TXID,
    POOLINFO_USER_BALANCES,
    SDK_URL,
    WALLET_BALANCE,
)

logger = logging.getLogger(__name__)

READ_TIMEOUT = settings.read_request_timeout
WRITE_TIMEOUT = settings.write_request_timeout


def _post_sdk(endpoint: str, payload: dict[str, Any], timeout: float | None = None) -> tuple[dict[str, Any] | None, str | None]:
    """POST к SDK, возвращает (данные, ошибка)."""
    url = f"{SDK_URL}{endpoint}"
    timeout = timeout or READ_TIMEOUT
    try:
        response = requests.post(url, json=payload, timeout=timeout)
    except requests.Timeout:
        logger.warning("[SDK] timeout endpoint=%s", endpoint)
        return None, "sdk_timeout"
    except requests.RequestException as exc:
        logger.warning("[SDK] request error endpoint=%s err=%s", endpoint, exc)
        return None, "sdk_unavailable"

    try:
        data = response.json()
    except ValueError:
        logger.warning("[SDK] invalid JSON endpoint=%s", endpoint)
        return None, "sdk_invalid_response"

    if not isinstance(data, dict):
        return None, "sdk_invalid_response"

    if not data.get("success"):
        message = data.get("error") or data.get("message") or "sdk_error"
        return None, str(message)

    return data, None


def fetch_wallet_balance(user_pubkey: str) -> tuple[dict[str, Any] | None, str | None]:
    return _post_sdk(WALLET_BALANCE, {"user_pubkey": user_pubkey})


def fetch_pool_user_balances(pool_pubkey: str, user_pubkey: str) -> tuple[dict[str, Any] | None, str | None]:
    payload = {"pool_pubkey": pool_pubkey, "user_pubkey": user_pubkey}
    return _post_sdk(POOLINFO_USER_BALANCES, payload)


__all__ = ["fetch_wallet_balance", "fetch_pool_user_balances", "fetch_position_txid", "place_liquidity", "remove_liquidity"]


def place_liquidity(payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    return _post_sdk(EXECUTE_PLACE_LIQUIDITY, payload, timeout=WRITE_TIMEOUT)


def remove_liquidity(payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    return _post_sdk(EXECUTE_REMOVE_LIQUIDITY, payload, timeout=WRITE_TIMEOUT)


def fetch_position_txid(txid: str) -> tuple[dict[str, Any] | None, str | None]:
    return _post_sdk(POOLINFO_POSITION_TXID, {"txid": txid})
