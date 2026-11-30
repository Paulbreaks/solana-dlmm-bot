from __future__ import annotations

import logging
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from config import settings
from constants.roles import POWER_ADMIN_ROLES, SUPER_ADMIN_ROLE
from crud import history as crud_history
from crud import pools as crud_pools
from crud import positions as crud_positions
from crud import sessions as crud_sessions
from crud import settings as crud_settings
from crud import trademodes as crud_trademodes
from crud import wallets as crud_wallets
from database import get_db
from services.liquidity import start_liquidity, stop_liquidity
from services.sdk_client import fetch_pool_user_balances, fetch_wallet_balance
from utils.auth import get_current_user, require_power
from utils.format_utils import fmt_dt_short
from utils.templates import templates

router = APIRouter(prefix="/sessions", tags=["sessions"])
logger = logging.getLogger(__name__)

SESSIONS_URL = settings.admin_path("sessions")
POWER_ROLES = tuple(sorted(POWER_ADMIN_ROLES))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _redirect_success(code: str) -> RedirectResponse:
    return RedirectResponse(
        url=f"{SESSIONS_URL}?success={code}",
        status_code=status.HTTP_302_FOUND,
    )


def _redirect_error(code: str) -> RedirectResponse:
    return RedirectResponse(
        url=f"{SESSIONS_URL}?error={code}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


def _mask_pubkey(pubkey: str | None) -> str:
    value = (pubkey or "").strip()
    if len(value) <= 6:
        return value or "—"
    return f"{value[:4]}…{value[-4:]}"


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


def _format_percent(value: float | Decimal | None, digits: int = 0) -> str:
    if value is None:
        return "-"
    return f"{float(value):.{digits}f}%"


def _format_datetime(dt: datetime | None) -> str:
    return fmt_dt_short(dt)


def _format_duration(start_at: datetime | None) -> str:
    if not start_at:
        return "-"
    if start_at.tzinfo:
        now = datetime.now(UTC)
        base = start_at.astimezone(UTC)
    else:
        now = datetime.now()
        base = start_at
    delta = now - base
    if delta.total_seconds() < 0:
        return "-"
    total_minutes = int(delta.total_seconds() // 60)
    hours, minutes = divmod(total_minutes, 60)
    days, hours = divmod(hours, 24)
    parts: list[str] = []
    if days:
        parts.append(f"{days}д.")
    if hours or days:
        parts.append(f"{hours}ч.")
    parts.append(f"{minutes}м.")
    return " ".join(parts)


def _status_label(status: str | None) -> str:
    mapping = {
        "on": "OK",
        "process": "RUN",
        "error": "ERR",
        "closed": "OFF",
    }
    return mapping.get((status or "").lower(), (status or "-").upper())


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


def _priority_label(priority: str | None) -> str:
    mapping = {
        "none": "Нет",
        "x": "Токен X",
        "y": "Токен Y",
    }
    return mapping.get((priority or "").lower(), "Нет")


def _priority_class(priority: str | None) -> str:
    return "btn-light border-secondary text-dark"


def _compute_done_percent(session, pool, mode) -> str:
    if not pool or not mode:
        return "-"
    start_bin = getattr(session, "start_bin", None)
    current_bin = getattr(pool, "current_binid", None)
    if start_bin is None or current_bin is None:
        return "-"
    try:
        start_bin_int = int(start_bin)
        current_bin_int = int(current_bin)
    except (TypeError, ValueError):
        return "-"
    vector = (getattr(session, "vector", None) or "").strip().lower() or None
    bounds = _corridor_bounds(start_bin_int, mode, vector)
    if not bounds:
        return "-"
    lower_val, upper_val = bounds
    if vector not in {"up", "down"}:
        if start_bin_int < lower_val:
            vector = "up"
        elif start_bin_int > upper_val:
            vector = "down"
        else:
            return "-"
    span = max(1, upper_val - lower_val)
    if vector == "up":
        progress = (current_bin_int - lower_val) / span
    else:
        progress = (upper_val - current_bin_int) / span
    progress = max(0.0, min(float(progress), 1.0))
    return _format_percent(progress * 100)


def _build_session_row(session, pool_lookup, mode_lookup, position_lookup, wallet_lookup, history_lookup) -> dict[str, Any]:
    pool = pool_lookup.get(getattr(session, "pool_id", None))
    pair = getattr(pool, "pair", "-") if pool else "-"
    bin_step = getattr(pool, "bin_step", None) if pool else None
    bin_now = getattr(pool, "current_binid", None) if pool else None
    mode = mode_lookup.get(getattr(session, "trademode", None))
    wallet = wallet_lookup.get(getattr(session, "session_id", None))
    wallet_pubkey = getattr(wallet, "user_pubkey", None) or "-"
    history_count = history_lookup.get(getattr(session, "session_id", None), 0)
    start_bin = getattr(session, "start_bin", None)
    start_bin_display = "-"
    lower_display = "-"
    upper_display = "-"
    start_range_display = "-"
    end_range_display = "-"
    start_bin_int = None
    lower_val = None
    upper_val = None
    if start_bin is not None:
        try:
            start_bin_int = int(start_bin)
            start_bin_display = str(start_bin_int)
        except (TypeError, ValueError):
            start_bin_int = None
    vector_value = (getattr(session, "vector", None) or "").strip().lower() or None
    if start_bin_int is not None and mode:
        bounds = _corridor_bounds(start_bin_int, mode, vector_value)
        if bounds:
            lower_val, upper_val = bounds
            lower_display = str(lower_val)
            upper_display = str(upper_val)
    done_percent = _compute_done_percent(session, pool, mode)
    positions_count = position_lookup.get(getattr(session, "session_id", None), 0)
    vector_value = (getattr(session, "vector", None) or "").strip().lower()
    if vector_value not in {"up", "down"} and start_bin_int is not None and lower_val is not None and upper_val is not None:
        if start_bin_int < lower_val:
            vector_value = "up"
        elif start_bin_int > upper_val:
            vector_value = "down"
    if vector_value == "up":
        vector_display = "↑"
        start_range_val = lower_val
        end_range_val = upper_val
    elif vector_value == "down":
        vector_display = "↓"
        start_range_val = upper_val
        end_range_val = lower_val
    else:
        vector_display = "-"
        start_range_val = lower_val
        end_range_val = upper_val
    if vector_value == "down" and lower_val is not None and upper_val is not None:
        left_val = upper_display
        right_val = lower_display
    else:
        left_val = lower_display if lower_val is not None else start_bin_display
        right_val = upper_display if upper_val is not None else start_bin_display
    away_display = "-"
    try:
        bin_now_int = int(bin_now) if bin_now is not None else None
    except (TypeError, ValueError):
        bin_now_int = None

    if start_range_val is not None and end_range_val is not None and bin_now_int is not None:
        min_bound = min(start_range_val, end_range_val)
        max_bound = max(start_range_val, end_range_val)
        if min_bound <= bin_now_int <= max_bound:
            away_display = "in"
        elif vector_value == "down":
            if bin_now_int > start_range_val:
                away_display = str(bin_now_int - start_range_val)
            else:
                away_display = str(end_range_val - bin_now_int)
        else:
            if bin_now_int < start_range_val:
                away_display = str(start_range_val - bin_now_int)
            else:
                away_display = str(bin_now_int - end_range_val)
    if start_range_val is not None:
        start_range_display = str(start_range_val)
    if end_range_val is not None:
        end_range_display = str(end_range_val)
    if bin_now_int is not None and start_range_val is not None and end_range_val is not None:
        if lower_val is not None and upper_val is not None and lower_val <= bin_now_int <= upper_val:
            corridor_state = "внутри коридора"
        else:
            corridor_state = str(abs(start_range_val - bin_now_int))
    else:
        corridor_state = "-"
    if vector_value == "up":
        vector_text = "рост"
    elif vector_value == "down":
        vector_text = "падение"
    else:
        vector_text = "-"
    priority_value = (getattr(session, "priority", None) or "none").strip().lower()
    priority_label = _priority_label(priority_value)
    priority_class = _priority_class(priority_value)
    return {
        "session_id": session.session_id,
        "pair_bin": f"{pair}-{bin_step}" if bin_step is not None else pair,
        "mode": getattr(session, "trademode", "-"),
        "vector": vector_display,
        "token_x_amount_fmt": _format_decimal(session.token_x_amount, 6),
        "token_y_amount_fmt": _format_decimal(session.token_y_amount, 6),
        "left_val": left_val,
        "right_val": right_val,
        "away": away_display,
        "bin_now": bin_now if bin_now is not None else "-",
        "done_percent": done_percent,
        "positions_count": positions_count,
        "duration": _format_duration(getattr(session, "created_at", None)),
        "status_label": _status_label(getattr(session, "status", None)),
        "status": getattr(session, "status", None) or "-",
        "status_class": {
            "on": "badge bg-success",
            "process": "badge bg-warning text-dark",
            "error": "badge bg-danger",
        }.get((getattr(session, "status", None) or "").lower(), "badge bg-secondary"),
        "priority": priority_value,
        "priority_label": priority_label,
        "priority_class": priority_class,
        "wallet_pubkey": wallet_pubkey,
        "created_at": _format_datetime(getattr(session, "created_at", None)),
        "history_count": history_count,
        "start_range_bin": start_range_display,
        "end_range_bin": end_range_display,
        "corridor_state": corridor_state,
        "vector_text": vector_text,
        "start_bin": start_bin_display,
    }


def _build_wallet_options(wallets, balance_lookup: dict[str, dict[str, Any]] | None = None) -> list[dict[str, str]]:
    options: list[dict[str, str]] = []
    for wallet in wallets:
        sdk_data = (balance_lookup or {}).get(wallet.user_pubkey, {})
        sol_value = sdk_data.get("user_sol_balance") if isinstance(sdk_data, dict) else None
        sol_display = _format_decimal(
            sol_value if sol_value is not None else getattr(wallet, "fake_x_balance", None),
            4,
        )
        options.append(
            {
                "pubkey": wallet.user_pubkey,
                "mask": _mask_pubkey(wallet.user_pubkey),
                "sol_balance_display": sol_display,
            }
        )
    return options


def _fetch_wallet_balances_lookup(wallets) -> dict[str, dict[str, Any]]:
    lookup: dict[str, dict[str, Any]] = {}
    for wallet in wallets:
        pubkey = getattr(wallet, "user_pubkey", None)
        if not pubkey:
            continue
        data, _ = fetch_wallet_balance(pubkey)
        if data:
            lookup[pubkey] = data
    return lookup


def _parse_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _get_decimal_setting(db: Session, key: str) -> Decimal | None:
    raw = crud_settings.get_setting_by_key(db, key)
    return _parse_decimal(raw)


def _compute_corridor(pool, mode) -> tuple[int, int]:
    current_bin = getattr(pool, "current_binid", None)
    if current_bin is None:
        raise ValueError("pool_bin_unavailable")
    base = int(current_bin) + int(getattr(mode, "bin_buffer", 0) or 0)
    span = int(getattr(mode, "bins_start_range", 0) or 0)
    if span <= 0:
        raise ValueError("bins_invalid")
    upper = base + span
    return base, upper


class SessionPriorityPayload(BaseModel):
    session_id: int
    priority: str


class SessionPriorityResponse(BaseModel):
    session_id: int
    priority: str
    priority_label: str
    priority_class: str


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.post("/priority", response_model=SessionPriorityResponse)
def update_priority_api(
    payload: SessionPriorityPayload,
    db: Session = Depends(get_db),
    admin=Depends(require_power(*POWER_ROLES)),
) -> SessionPriorityResponse:
    """Обновить приоритет активной сессии (JSON)."""
    try:
        session_id = int(payload.session_id)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid_input") from exc

    priority_value = (payload.priority or "none").strip().lower()
    if priority_value not in {"none", "x", "y"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="priority_invalid")

    try:
        session = crud_sessions.update_priority(db, session_id=session_id, priority=priority_value)
    except ValueError as exc:
        code = str(exc)
        if code == "session_not_found":
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=code) from exc
        if code == "session_not_on":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=code) from exc
        if code == "priority_invalid":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=code) from exc
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid_input") from exc
    except RuntimeError as exc:
        logger.exception("[SESSION_PRIORITY] DB error session_id=%s", session_id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="server_error") from exc

    return SessionPriorityResponse(
        session_id=session.session_id,
        priority=session.priority,
        priority_label=_priority_label(session.priority),
        priority_class=_priority_class(session.priority),
    )


@router.get("", response_class=HTMLResponse)
def sessions_page(
    request: Request,
    db: Session = Depends(get_db),
    admin=Depends(get_current_user),
):
    """Список активных сессий и форма запуска."""
    pools = crud_pools.get_all_pools(db)
    pool_lookup = {pool.id: pool for pool in pools}
    trade_modes = crud_trademodes.get_all(db)
    mode_lookup = {mode.mode: mode for mode in trade_modes}
    sessions = crud_sessions.get_active_sessions(db)
    position_counts = crud_positions.count_by_session_ids(db, [s.session_id for s in sessions])
    wallet_lookup = {s.session_id: crud_wallets.get_wallet_by_session_id(db, s.session_id) for s in sessions}
    history_lookup = {s.session_id: len(crud_history.get_history(db, session_id=s.session_id)) for s in sessions}
    session_rows = [_build_session_row(session, pool_lookup, mode_lookup, position_counts, wallet_lookup, history_lookup) for session in sessions]

    free_wallets = crud_wallets.get_wallets_by_status(db, status="free")
    wallet_balances = _fetch_wallet_balances_lookup(free_wallets)
    wallet_options = _build_wallet_options(free_wallets, wallet_balances)

    return templates.TemplateResponse(
        "admin/session/sessions.html",
        {
            "request": request,
            "admin": admin,
            "pools": pools,
            "sessions": session_rows,
            "wallet_options": wallet_options,
            "has_free_wallets": bool(wallet_options),
        },
    )


@router.get("/launch", response_class=HTMLResponse)
def launch_page(
    request: Request,
    pool_id: int = Query(..., alias="pool_id"),
    wallet: str | None = Query(None),
    mode_id: int | None = Query(None),
    db: Session = Depends(get_db),
    admin=Depends(get_current_user),
):
    """Страница выбора режима и подтверждения запуска."""
    pool = crud_pools.get_pool_by_id(db, pool_id)
    if not pool:
        return _redirect_error("pool_not_existing")

    if not wallet:
        return _redirect_error("wallet_not_found")

    wallet_obj = crud_wallets.get_wallet_by_pubkey(db, wallet)
    if not wallet_obj:
        return _redirect_error("wallet_not_found")
    if wallet_obj.status != "free" or wallet_obj.session_id is not None:
        return _redirect_error("wallet_taken")

    wallet_sdk_data, wallet_sdk_error = fetch_wallet_balance(wallet_obj.user_pubkey)
    wallet_balance = _parse_decimal(wallet_sdk_data.get("user_sol_balance")) if wallet_sdk_data else None
    if wallet_balance is None:
        wallet_balance = Decimal("0")

    sol_reserve = _get_decimal_setting(db, "sol_reserve")
    extra_reserve = _get_decimal_setting(db, "extra_sol_reserve")
    reserve_missing = sol_reserve is None or extra_reserve is None
    reserve_total = (sol_reserve or Decimal("0")) + (extra_reserve or Decimal("0"))

    available_sol = wallet_balance - reserve_total

    pool_balances_data = None
    pool_balances_error = None
    token_y_bal = Decimal("0")
    if pool and getattr(pool, "pool_pubkey", None):
        pool_balances_data, pool_balances_error = fetch_pool_user_balances(
            pool.pool_pubkey,
            wallet_obj.user_pubkey,
        )
        token_y_bal = _parse_decimal((pool_balances_data or {}).get("token_y_balance")) or Decimal("0")

    trade_modes = crud_trademodes.get_all(db)
    default_mode_name = crud_settings.get_setting_by_key(db, "trade_mode") or "mode1"
    selected_mode_id = mode_id

    mode_rows: list[dict[str, Any]] = []
    for mode in trade_modes:
        lower_preview = upper_preview = corridor_width = None
        try:
            lower_preview, upper_preview = _compute_corridor(pool, mode)
            corridor_width = upper_preview - lower_preview if upper_preview is not None else None
        except ValueError:
            pass
        mode_rows.append(
            {
                "id": mode.id,
                "name": mode.mode,
                "description": mode.mode_description,
                "bin_buffer": mode.bin_buffer,
                "bins_start_range": getattr(mode, "bins_start_range", None),
                "cooldown": mode.cooldown,
                "position_timeout": mode.position_timeout,
                "lower_preview": lower_preview,
                "upper_preview": upper_preview,
                "corridor_width": corridor_width,
            }
        )

    if selected_mode_id is None and default_mode_name:
        for row in mode_rows:
            if row["name"] == default_mode_name:
                selected_mode_id = row["id"]
                break
    if selected_mode_id is None and mode_rows:
        selected_mode_id = mode_rows[0]["id"]

    block_reason = None
    if reserve_missing:
        block_reason = "reserve_not_set"
    elif getattr(pool, "current_binid", None) is None:
        block_reason = "pool_bin_unavailable"
    elif available_sol <= 0:
        block_reason = "wallet_balance_low"
    elif not mode_rows:
        block_reason = "mode_not_found"

    base_symbol, quote_symbol = "-", "-"
    if getattr(pool, "pair", None):
        parts = [part.strip() for part in str(pool.pair).split("-") if part.strip()]
        if len(parts) >= 2:
            base_symbol, quote_symbol = parts[0], parts[1]

    context = {
        "request": request,
        "admin": admin,
        "pool": pool,
        "wallet": wallet_obj.user_pubkey,
        "wallet_masked": _mask_pubkey(wallet_obj.user_pubkey),
        "wallet_balance_display": _format_decimal(wallet_balance, 6),
        "reserve_total_display": _format_decimal(reserve_total, 6),
        "sol_reserve_display": _format_decimal(sol_reserve, 6) if sol_reserve is not None else "-",
        "extra_reserve_display": _format_decimal(extra_reserve, 6) if extra_reserve is not None else "-",
        "available_sol_display": _format_decimal(available_sol, 6),
        "deploy_amount_x_display": _format_decimal(max(available_sol, Decimal("0")), 6),
        "deploy_amount_y_display": _format_decimal(token_y_bal, 6),
        "base_token": base_symbol,
        "modes": mode_rows,
        "selected_mode_id": selected_mode_id,
        "launch_blocked": block_reason is not None,
        "block_reason": block_reason,
        "reserve_missing": reserve_missing,
        "quote_token": quote_symbol,
        "wallet_sdk_error": wallet_sdk_error,
        "pool_sdk_error": pool_balances_error,
        "pool_pair_display": getattr(pool, "pair", "-"),
        "pool_bin_step": getattr(pool, "bin_step", None),
        "pool_current_binid": getattr(pool, "current_binid", None),
    }

    if pool_balances_data:
        context.update(
            {
                "wallet_token_x_balance_display": _format_decimal(pool_balances_data.get("token_x_balance"), 6),
                "wallet_token_y_balance_display": _format_decimal(pool_balances_data.get("token_y_balance"), 6),
                "pool_token_x_pubkey": pool_balances_data.get("token_x_pubkey") or getattr(pool, "token_x_pubkey", ""),
                "pool_token_y_pubkey": pool_balances_data.get("token_y_pubkey") or getattr(pool, "token_y_pubkey", ""),
                "pool_rate_xy": _format_decimal(pool_balances_data.get("rate_xy"), 4),
                "pool_rate_yx": _format_decimal(pool_balances_data.get("rate_yx"), 4),
            }
        )
    else:
        context.update(
            {
                "wallet_token_x_balance_display": "-",
                "wallet_token_y_balance_display": "-",
                "pool_token_x_pubkey": getattr(pool, "token_x_pubkey", ""),
                "pool_token_y_pubkey": getattr(pool, "token_y_pubkey", ""),
                "pool_rate_xy": "-",
                "pool_rate_yx": "-",
            }
        )

    return templates.TemplateResponse("admin/session/launch_session.html", context)


@router.post("/open")
def open_session_form(
    pool_id: int = Form(...),
    wallet: str = Form(...),
    trade_mode_id: int = Form(...),
    db: Session = Depends(get_db),
    admin=Depends(get_current_user),
):
    """Создаёт новую сессию на основе выбранного режима."""
    if getattr(admin, "power", None) != SUPER_ADMIN_ROLE:
        return _redirect_error("no_permission")
    try:
        start_liquidity(
            db,
            admin=admin,
            pool_id=pool_id,
            wallet=wallet,
            trade_mode_id=trade_mode_id,
        )
    except ValueError as exc:
        code = str(exc)
        allowed = {
            "pool_not_existing",
            "wallet_not_found",
            "wallet_taken",
            "bins_invalid",
            "amounts_empty",
            "amount_invalid",
            "mode_not_found",
            "reserve_not_set",
            "pool_bin_unavailable",
            "wallet_balance_low",
            "start_bin_invalid",
            "sdk_error",
            "sdk_timeout",
            "sdk_unavailable",
            "sdk_invalid_response",
        }
        if code not in allowed:
            code = "invalid_input"
        return _redirect_error(code)
    except RuntimeError:
        logger.exception("[SESSION_OPEN] server error pool=%s wallet=%s", pool_id, wallet)
        return _redirect_error("server_error")

    return _redirect_success("session_opened")


@router.post("/close")
def close_session_form(
    session_id: str = Form(...),
    db: Session = Depends(get_db),
    admin=Depends(get_current_user),
):
    """Закрыть активную сессию: снять ликвидность и освободить кошелёк."""
    if getattr(admin, "power", None) not in POWER_ADMIN_ROLES:
        return _redirect_error("no_permission")

    try:
        session_int = int(session_id)
    except (TypeError, ValueError):
        return _redirect_error("invalid_input")

    try:
        stop_liquidity(db, admin=admin, session_id=session_int)
    except ValueError as exc:
        return _redirect_error(str(exc))
    except RuntimeError:
        logger.exception("[SESSION_CLOSE] server error session_id=%s", session_id)
        return _redirect_error("server_error")

    return _redirect_success("session_closed")
