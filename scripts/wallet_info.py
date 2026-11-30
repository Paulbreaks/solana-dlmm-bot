# Утилита для получения балансов всех кошельков из локального SDK

from __future__ import annotations

from typing import Any

import requests

from config import configure_logging, env_float
from constants.endpoints import SDK_URL, WALLET_BALANCE
from database import db_session_scope
from models import Wallet

logger = configure_logging("scripts.wallet_info")

# Для чтения из SDK используем единый таймаут из .env
READ_REQUEST_TIMEOUT = env_float("READ_REQUEST_TIMEOUT", 5.0)


def _fetch_wallet_balance(pubkey: str) -> dict[str, Any]:
    url = f"{SDK_URL}{WALLET_BALANCE}"
    payload = {"user_pubkey": pubkey}
    try:
        response = requests.post(url, json=payload, timeout=READ_REQUEST_TIMEOUT)
        response.raise_for_status()

        data = response.json()
        if not isinstance(data, dict):
            raise ValueError("SDK вернул не-объект JSON")

        if not data.get("success", False):
            msg = data.get("error") or data.get("message") or "SDK success=false"
            raise ValueError(str(msg))

        return {
            "sol": data.get("user_sol_balance"),
            "tokens": data.get("tokens") or [],
        }

    except requests.Timeout:
        logger.warning("[WALLET INFO] timeout pubkey=%s", pubkey)
    except requests.RequestException as exc:
        logger.warning("[WALLET INFO] http-error pubkey=%s: %s", pubkey, exc)
    except Exception as exc:  # noqa: BLE001
        logger.warning("[WALLET INFO] unexpected pubkey=%s: %s", pubkey, exc)

    return {"sol": None, "tokens": []}


def fetch_wallet_balances() -> dict[str, dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}
    with db_session_scope() as db:
        wallets: list[Wallet] = db.query(Wallet).all()
        for wallet in wallets:
            pubkey = wallet.pubkey
            results[pubkey] = _fetch_wallet_balance(pubkey)
    return results


if __name__ == "__main__":
    balances = fetch_wallet_balances()
    for pubkey, info in balances.items():
        print(f"{pubkey}:")
        print(f"  SOL: {info['sol']}")
        for token in info.get("tokens", []):
            symbol = token.get("symbol") or token.get("token_symbol") or token.get("token_pubkey") or "?"
            amount = token.get("amount") or token.get("token_amount")
            print(f"  {symbol}: {amount}")
