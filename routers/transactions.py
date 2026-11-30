from __future__ import annotations

import logging
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from crud import transactions as crud_transactions
from crud.transactions import DEFAULT_LIMIT as TX_DEFAULT_LIMIT
from database import get_db
from utils.auth import get_current_user
from utils.templates import templates

router = APIRouter(prefix="/transactions", tags=["transactions"])
logger = logging.getLogger(__name__)

TRANSACTION_TYPES = ("start", "stop", "withdraw", "swap", "wrap", "unwrap")
PAGE_STEP = TX_DEFAULT_LIMIT
MAX_PAGE_LIMIT = 1000


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _normalize_act(value: str | None) -> str:
    act = (value or "all").strip().lower()
    if act not in TRANSACTION_TYPES and act != "all":
        logger.debug("[TX] Unknown transaction type requested: %s", act)
        return "all"
    return act


def _shorten_tx_signature(tx_signature: str | None) -> str | None:
    if not tx_signature:
        return None
    if len(tx_signature) <= 12:
        return tx_signature
    return f"{tx_signature[:6]}...{tx_signature[-6:]}"


def _format_gas_fee(value: Any) -> str | None:
    if value is None:
        return None
    try:
        decimal_value = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    if decimal_value <= 0:
        return None
    return f"{decimal_value.quantize(Decimal('0.000001'))}"


def _build_rows(records) -> list[dict[str, Any]]:
    """Собрать данные для таблицы в шаблоне."""
    rows: list[dict[str, Any]] = []
    for tx in records:
        tx_signature = getattr(tx, "tx_signature", None)
        session_id = getattr(tx, "session_id", None)
        rows.append(
            {
                "act": getattr(tx, "type", "-") or "-",
                "act_time": getattr(tx, "created_at", None),
                "tx_signature": tx_signature,
                "tx_signature_short": _shorten_tx_signature(tx_signature),
                "session_id": session_id,
                "session_query": urlencode({"session_id": session_id}) if session_id else None,
                "gas_fee": _format_gas_fee(getattr(tx, "gas_fee_usd", None)),
            }
        )
    return rows


# ---------------------------------------------------------------------------
# HTML handlers
# ---------------------------------------------------------------------------


@router.get("", response_class=HTMLResponse)
def transactions_page(
    request: Request,
    act: str = Query("all"),
    session_id: int | None = Query(None),
    position_id: int | None = Query(None),
    limit: int = Query(PAGE_STEP, ge=1, le=MAX_PAGE_LIMIT),
    db: Session = Depends(get_db),
    admin=Depends(get_current_user),
):
    """Страница списка последних транзакций."""
    normalized = _normalize_act(act)
    tx_type = None if normalized == "all" else normalized
    page_limit = max(1, min(limit or PAGE_STEP, MAX_PAGE_LIMIT))
    fetch_limit = min(page_limit + 1, MAX_PAGE_LIMIT + 1)

    records = crud_transactions.get_transactions(
        db,
        tx_type=tx_type,
        session_id=session_id,
        position_id=position_id,
        limit=fetch_limit,
    )

    has_more = len(records) > page_limit
    if has_more:
        records = records[:page_limit]

    rows = _build_rows(records)

    base_params: dict[str, Any] = {}
    if normalized != "all":
        base_params["act"] = normalized
    if session_id is not None:
        base_params["session_id"] = session_id
    if position_id is not None:
        base_params["position_id"] = position_id

    load_more_query = None
    if has_more and page_limit < MAX_PAGE_LIMIT:
        next_limit = min(page_limit + PAGE_STEP, MAX_PAGE_LIMIT)
        params = base_params.copy()
        params["limit"] = next_limit
        load_more_query = urlencode(params)
    return templates.TemplateResponse(
        "admin/transactions/txid.html",
        {
            "request": request,
            "admin": admin,
            "transactions": rows,
            "act": normalized,
            "type_options": TRANSACTION_TYPES,
            "session_id": session_id,
            "position_id": position_id,
            "limit": page_limit,
            "has_more": has_more,
            "load_more_query": load_more_query,
        },
    )
