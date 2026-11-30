from __future__ import annotations

import time
from decimal import Decimal, InvalidOperation
from typing import Any

import requests

from config import configure_logging, env_float
from constants.endpoints import POOLINFO_SUMMARY, SDK_URL
from crud import pools as crud_pools
from crud import settings as crud_settings
from database import db_session_scope

logger = configure_logging("cron.pool")

READ_REQUEST_TIMEOUT = env_float("READ_REQUEST_TIMEOUT", 5.0)
SIX_DP = Decimal("0.000001")
TWO_DP = Decimal("0.01")


def _post_json(url: str, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    start = time.monotonic()
    try:
        with requests.Session() as session:
            response = session.post(url, json=payload, timeout=timeout)
        elapsed = time.monotonic() - start
        status = response.status_code
        text = response.text or ""

        try:
            data = response.json() if text else {}
            if not isinstance(data, dict):
                data = {"_raw": text}
        except ValueError:
            data = {"_raw": text}

        if 200 <= status < 300 and data.get("success"):
            logger.debug("[POOL SUMMARY] %s OK in %.3fs", url, elapsed)
            return data

        msg = data.get("detail") or data.get("message") or data.get("error") or f"HTTP {status}"
        raise RuntimeError(f"SDK error: {msg}")

    except requests.RequestException as exc:
        raise RuntimeError(f"SDK connection error: {type(exc).__name__}: {exc}") from exc


def fetch_pool_summary(pool_pubkey: str) -> dict[str, Any]:
    url = f"{SDK_URL}{POOLINFO_SUMMARY}"
    payload = {"pool_pubkey": pool_pubkey}
    return _post_json(url, payload, READ_REQUEST_TIMEOUT)


def _parse_decimal(value: Any, name: str, precision: Decimal | None = None) -> Decimal:
    if value is None:
        raise ValueError(f"{name} is missing")
    try:
        decimal_value = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"invalid {name}: {value!r}") from exc
    if precision is not None:
        decimal_value = decimal_value.quantize(precision)
    return decimal_value


def _parse_int(value: Any, name: str) -> int:
    if value is None:
        raise ValueError(f"{name} is missing")
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid {name}: {value!r}") from exc


def main() -> None:
    with db_session_scope() as db:
        pools = _load_pools(db)
        _refresh_pools(db, pools)
        _refresh_rate_sol_usd(db, pools)


def _load_pools(db) -> list[Any]:
    try:
        pools = crud_pools.get_all_pools(db)
        logger.info("[pool] total=%d", len(pools))
        return pools
    except Exception as exc:  # noqa: BLE001
        logger.exception("[POOLS UPDATE] не удалось получить список пулов: %s", exc)
        return []


def _refresh_pools(db, pools: list[Any]) -> None:
    total = len(pools)
    for index, pool in enumerate(pools, start=1):
        pool_pubkey = getattr(pool, "pool_pubkey", "") or getattr(pool, "pool_address", "")
        if not pool_pubkey:
            logger.warning("[pool] пропущен пул без pool_pubkey (id=%s)", getattr(pool, "id", "?"))
            continue

        try:
            summary = fetch_pool_summary(pool_pubkey)
            rate_xy = _parse_decimal(summary.get("rate_xy"), "rate_xy", SIX_DP)
            current_binid = _parse_int(summary.get("current_binid"), "current_binid")

            binstep_raw = summary.get("binstep")
            if binstep_raw is not None:
                pool.binstep = _parse_int(binstep_raw, "binstep")

            binstep_prc_raw = summary.get("binstep_prc")
            if binstep_prc_raw is not None:
                pool.binstep_prc = float(_parse_decimal(binstep_prc_raw, "binstep_prc", SIX_DP))

            token_x_pubkey = summary.get("token_x_pubkey")
            if token_x_pubkey:
                pool.token_x_pubkey = token_x_pubkey

            token_y_pubkey = summary.get("token_y_pubkey")
            if token_y_pubkey:
                pool.token_y_pubkey = token_y_pubkey

            crud_pools.update_pool_metrics(
                db=db,
                pool=pool,
                rate_in_usd=float(rate_xy),
                current_binid=current_binid,
            )

            logger.info(
                "[pool] %d/%d %s rate_xy=%s current_binid=%d",
                index,
                total,
                pool_pubkey,
                rate_xy,
                current_binid,
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("[pool] error addr=%s: %s", pool_pubkey, exc)


def _refresh_rate_sol_usd(db, pools: list[Any]) -> None:
    try:
        reference = next((p for p in pools if getattr(p, "id", None) == 1), None)
        if not reference:
            return

        summary = fetch_pool_summary(reference.pool_address)
        rate_xy = _parse_decimal(summary.get("rate_xy"), "rate_xy", TWO_DP)

        current = crud_settings.get_setting_by_key(db, "rate_sol_usd")
        rate_as_str = str(rate_xy)
        if current is None or current != rate_as_str:
            crud_settings.update_setting(db=db, key="rate_sol_usd", value=rate_as_str)
            logger.info("[pool] rate_sol_usd=%s", rate_xy)
    except Exception as exc:  # noqa: BLE001
        logger.exception("[pool] rate_sol_usd error: %s", exc)


if __name__ == "__main__":
    main()
