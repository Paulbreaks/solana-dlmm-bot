from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from decimal import Decimal

from sqlalchemy.orm import Session

from crud import positions as crud_positions
from models import History, SessionModel, Transaction
from utils.format_utils import fmt_dt_short, fmt_duration
from utils.math_utils import round_2dp, round_6dp, to_decimal


def build_session_metrics(db: Session, *, limit: int = 50) -> list[dict]:
    """Собирает метрики по закрытым сессиям для дашборда."""
    sessions = (
        db.query(SessionModel)
        .filter(SessionModel.status == "closed")
        # MySQL не поддерживает NULLS LAST; сортируем флагом null'ов, затем датой.
        .order_by(SessionModel.closed_at.is_(None), SessionModel.closed_at.desc(), SessionModel.created_at.desc())
        .limit(limit)
        .all()
    )
    if not sessions:
        return []

    session_ids = [int(s.session_id) for s in sessions]
    positions = crud_positions.get_closed_positions_for_metrics(db, session_ids=session_ids)
    if not positions:
        return []

    positions_by_session = defaultdict(list)
    for pos in positions:
        positions_by_session[int(pos.session_id)].append(pos)

    fees_by_session = _collect_fees(db, session_ids)
    gas_by_session = _collect_gas(db, session_ids)

    metrics: list[dict] = []
    for session in sessions:
        session_positions = positions_by_session.get(int(session.session_id))
        if not session_positions:
            continue

        metrics.append(
            _build_for_session(
                session,
                session_positions,
                fees_by_session.get(int(session.session_id)),
                gas_by_session.get(int(session.session_id)),
            )
        )

    return metrics


def _collect_fees(db: Session, session_ids: Iterable[int]) -> dict[int, dict[str, Decimal | int]]:
    """Агрегирует комиссии и количество закрытий из history по session_id."""
    rows = db.query(History).filter(History.session_id.in_(session_ids)).all()
    grouped: dict[int, dict[str, Decimal | int]] = defaultdict(lambda: {"fee_x": Decimal("0"), "fee_y": Decimal("0"), "fee_usd": Decimal("0"), "history_count": 0})
    for row in rows:
        sid = int(row.session_id)
        grouped[sid]["fee_x"] += _safe_decimal(row.fee_x_amount)
        grouped[sid]["fee_y"] += _safe_decimal(row.fee_y_amount)
        grouped[sid]["fee_usd"] += _safe_decimal(row.total_fee_usd)
        grouped[sid]["history_count"] += 1
    return grouped


def _collect_gas(db: Session, session_ids: Iterable[int]) -> dict[int, dict[str, Decimal]]:
    """Суммарный газ (USD) по session_id из transactions."""
    rows = db.query(Transaction.session_id, Transaction.gas_fee_usd).filter(Transaction.session_id.in_(session_ids)).all()
    grouped: dict[int, dict[str, Decimal]] = defaultdict(lambda: {"gas_usd": Decimal("0")})
    for sid, gas_fee in rows:
        grouped[int(sid)]["gas_usd"] += _safe_decimal(gas_fee)
    return grouped


def _build_for_session(session: SessionModel, positions: list, fees: dict | None, gas: dict | None) -> dict:
    positions_sorted = sorted(positions, key=lambda p: p.created_at or p.id)
    first_pos = positions_sorted[0]
    last_pos = positions_sorted[-1]

    total_send_x = sum(_safe_decimal(p.token_x_send) for p in positions_sorted)
    total_send_y = sum(_safe_decimal(p.token_y_send) for p in positions_sorted)
    total_get_x = sum(_safe_decimal(p.token_x_get) for p in positions_sorted)
    total_get_y = sum(_safe_decimal(p.token_y_get) for p in positions_sorted)

    stake_as_x = Decimal("0")
    stake_as_y = Decimal("0")
    withdraw_as_x = Decimal("0")
    withdraw_as_y = Decimal("0")
    for pos in positions_sorted:
        rate_send = _safe_decimal(pos.rate_xy_send)
        rate_get = _safe_decimal(pos.rate_xy_get)

        stake_as_x += _safe_decimal(pos.token_x_send) + _convert_y_to_x(pos.token_y_send, rate_send)
        stake_as_y += _safe_decimal(pos.token_y_send) + _convert_x_to_y(pos.token_x_send, rate_send)

        withdraw_as_x += _safe_decimal(pos.token_x_get) + _convert_y_to_x(pos.token_y_get, rate_get)
        withdraw_as_y += _safe_decimal(pos.token_y_get) + _convert_x_to_y(pos.token_x_get, rate_get)

    income_x = total_get_x - total_send_x
    income_y = total_get_y - total_send_y
    pnl_conv_x = withdraw_as_x - stake_as_x
    pnl_conv_y = withdraw_as_y - stake_as_y

    rates = [_safe_decimal(p.rate_xy_send) for p in positions_sorted if _safe_decimal(p.rate_xy_send) > 0]
    rate_min = min(rates) if rates else None
    rate_max = max(rates) if rates else None
    rate_avg = sum(rates) / len(rates) if rates else Decimal("0")

    start_assets_y = _safe_decimal(first_pos.token_y_send) + _safe_decimal(first_pos.token_x_send) * _safe_decimal(first_pos.rate_xy_send)
    end_assets_y = _safe_decimal(last_pos.token_y_get) + _safe_decimal(last_pos.token_x_get) * _safe_decimal(last_pos.rate_xy_get)
    pnl_y = round_6dp(end_assets_y - start_assets_y)

    fee_x = _safe_decimal((fees or {}).get("fee_x"))
    fee_y = _safe_decimal((fees or {}).get("fee_y"))
    fee_usd = _safe_decimal((fees or {}).get("fee_usd"))
    fee_total_y = fee_y + (fee_x * rate_avg if rate_avg > 0 else Decimal("0"))
    pnl_clean_y = round_6dp(pnl_y - fee_total_y)

    gas_usd = _safe_decimal((gas or {}).get("gas_usd"))
    pnl_usd_net = pnl_conv_y - gas_usd

    closed_at = session.closed_at or last_pos.closed_at or last_pos.updated_at or last_pos.created_at
    opened_at = session.created_at

    price_range = "-"
    if rate_min is not None and rate_max is not None:
        price_range = f"{round_2dp(rate_min):f}-{round_2dp(rate_max):f} (avg {round_2dp(rate_avg):f})"

    return {
        "session_id": int(session.session_id),
        "opened_at": opened_at,
        "closed_at": closed_at,
        "opened_at_fmt": fmt_dt_short(opened_at),
        "closed_at_fmt": fmt_dt_short(closed_at),
        "duration": fmt_duration(opened_at, closed_at),
        "positions_count": len(positions_sorted),
        "history_count": int((fees or {}).get("history_count") or 0),
        "total_send_x": total_send_x,
        "total_send_y": total_send_y,
        "total_get_x": total_get_x,
        "total_get_y": total_get_y,
        "stake_as_x": stake_as_x,
        "stake_as_y": stake_as_y,
        "withdraw_as_x": withdraw_as_x,
        "withdraw_as_y": withdraw_as_y,
        "total_send_x_fmt": _fmt_amount(total_send_x),
        "total_send_y_fmt": _fmt_amount(total_send_y),
        "total_get_x_fmt": _fmt_amount(total_get_x),
        "total_get_y_fmt": _fmt_amount(total_get_y),
        "stake_as_x_fmt": _fmt_amount(stake_as_x),
        "stake_as_y_fmt": _fmt_amount(stake_as_y),
        "withdraw_as_x_fmt": _fmt_amount(withdraw_as_x),
        "withdraw_as_y_fmt": _fmt_amount(withdraw_as_y),
        "income_x": income_x,
        "income_y": income_y,
        "income_x_fmt": _fmt_amount(income_x),
        "income_y_fmt": _fmt_amount(income_y),
        "pnl_conv_x": pnl_conv_x,
        "pnl_conv_y": pnl_conv_y,
        "pnl_conv_x_fmt": _fmt_amount(pnl_conv_x),
        "pnl_conv_y_fmt": _fmt_amount(pnl_conv_y),
        "fee_x": fee_x,
        "fee_y": fee_y,
        "fee_usd": fee_usd,
        "gas_usd": gas_usd,
        "fee_x_fmt": _fmt_amount(fee_x),
        "fee_y_fmt": _fmt_amount(fee_y),
        "fee_usd_fmt": _fmt_amount(fee_usd),
        "gas_usd_fmt": _fmt_amount(gas_usd),
        "pnl_y": pnl_y,
        "pnl_clean_y": pnl_clean_y,
        "pnl_usd_net": pnl_usd_net,
        "pnl_y_fmt": _fmt_amount(pnl_y),
        "pnl_clean_y_fmt": _fmt_amount(pnl_clean_y),
        "pnl_usd_net_fmt": _fmt_amount(pnl_usd_net),
        "price_range": price_range,
        "price_min": rate_min,
        "price_max": rate_max,
        "price_avg": rate_avg,
    }


def _fmt_amount(val: Decimal) -> str:
    return f"{round_6dp(val):f}"


def _safe_decimal(value) -> Decimal:
    try:
        return to_decimal(value)
    except Exception:
        return Decimal("0")


def _convert_y_to_x(amount_y: Decimal, rate_xy: Decimal) -> Decimal:
    """Конвертирует Y в X по курсу X→Y (rate_xy)."""
    rate = _safe_decimal(rate_xy)
    amt = _safe_decimal(amount_y)
    if rate <= 0:
        return Decimal("0")
    return amt / rate


def _convert_x_to_y(amount_x: Decimal, rate_xy: Decimal) -> Decimal:
    """Конвертирует X в Y по курсу X→Y (rate_xy)."""
    rate = _safe_decimal(rate_xy)
    amt = _safe_decimal(amount_x)
    if rate <= 0:
        return Decimal("0")
    return amt * rate
