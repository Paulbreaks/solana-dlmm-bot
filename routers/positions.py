from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from crud import positions as crud_positions
from database import get_db
from utils.auth import get_current_user
from utils.templates import templates

router = APIRouter(prefix="/positions", tags=["positions"])


def _safe_dec(value: Any) -> Decimal:
    try:
        dec = Decimal(str(value))
        if dec.is_finite():
            return dec
    except (InvalidOperation, ValueError, TypeError):
        pass
    return Decimal("0")


def _format_decimal(value: Any, digits: int = 6) -> str:
    if value is None:
        return "-"
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return "-"
    quant = Decimal(10) ** -digits
    normalized = dec.quantize(quant) if digits else dec
    text = f"{normalized:f}"
    return text.rstrip("0").rstrip(".") or "0"


def _format_datetime(dt: datetime | None) -> str:
    if not dt:
        return "-"
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _status_badge(status: str | None) -> str:
    mapping = {
        "on": "bg-success",
        "process": "bg-warning text-dark",
        "closed": "bg-secondary",
        "err_start": "bg-danger",
        "err_stop": "bg-danger",
    }
    return mapping.get((status or "").lower(), "bg-light text-dark")


@router.get("", response_class=HTMLResponse)
def positions_page(
    request: Request,
    session_id: int | None = Query(None),
    position_id: int | None = Query(None, alias="id"),
    db: Session = Depends(get_db),
    admin=Depends(get_current_user),
):
    positions = crud_positions.get_positions(db, session_id=session_id, position_id=position_id)

    rows = []
    for pos in positions:
        status_value = getattr(pos, "status", None) or "-"
        token_x_send_dec = _safe_dec(getattr(pos, "token_x_send", None))
        token_y_send_dec = _safe_dec(getattr(pos, "token_y_send", None))
        token_x_get_dec = _safe_dec(getattr(pos, "token_x_get", None))
        token_y_get_dec = _safe_dec(getattr(pos, "token_y_get", None))
        rate_send_dec = _safe_dec(getattr(pos, "rate_xy_send", None))
        rate_get_dec = _safe_dec(getattr(pos, "rate_xy_get", None))

        bet_sum = token_x_send_dec + token_y_send_dec
        get_sum = token_x_get_dec + token_y_get_dec

        if status_value == "closed" and (bet_sum == 0 or get_sum == 0):
            continue

        get_usd_value = None
        if status_value == "closed":
            get_usd_value = (token_x_get_dec * rate_get_dec + token_y_get_dec)

        rows.append(
            {
                "id": pos.id,
                "session_id": pos.session_id,
                "position_pubkey": getattr(pos, "position_pubkey", None),
                "token_x_send": _format_decimal(token_x_send_dec, 6),
                "token_y_send": _format_decimal(token_y_send_dec, 6),
                "rate_xy_send": _format_decimal(rate_send_dec, 6),
                "bet_usd": _format_decimal(token_x_send_dec * rate_send_dec + token_y_send_dec, 2),
                "token_x_get": _format_decimal(token_x_get_dec, 6),
                "token_y_get": _format_decimal(token_y_get_dec, 6),
                "rate_xy_get": _format_decimal(rate_get_dec, 6),
                "bin_range": f"{getattr(pos, 'lower_binid', '-')}/{getattr(pos, 'upper_binid', '-')}",
                "status": status_value,
                "status_class": _status_badge(status_value),
                "status_is_on": bool(status_value == "on" and getattr(pos, "position_pubkey", None)),
                "get_usd": _format_decimal(get_usd_value, 2) if get_usd_value is not None else "-",
                "created_at": _format_datetime(getattr(pos, "created_at", None)),
            }
        )

    return templates.TemplateResponse(
        "admin/positions/positions.html",
        {
            "request": request,
            "admin": admin,
            "positions": rows,
            "session_id": session_id,
            "position_id": position_id,
            "message": None if rows else "Позиции не найдены",
        },
    )
