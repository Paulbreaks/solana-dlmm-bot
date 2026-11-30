from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

import requests
from sqlalchemy.orm import Session

from config import env_float
from constants.endpoints import POSITIONS_POSITION_CHECK, SDK_URL
from models import Position, SessionModel, TradeMode
from services.rebalance import rebalance_binlimit, rebalance_standard, withdraw_before_rebalance

READ_REQUEST_TIMEOUT = env_float("READ_REQUEST_TIMEOUT", 5.0)
PRIORITY_LIMIT_MULTIPLIER = 2


def _safe_int(value: Any) -> int | None:
    """Безопасно конвертирует значение в int или возвращает None."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _load_open_positions(db: Session) -> list[tuple[Position, SessionModel, TradeMode | None]]:
    """Возвращает активные позиции вместе с сессиями и режимами торговли."""
    try:
        return (
            db.query(Position, SessionModel, TradeMode)
            .join(SessionModel, SessionModel.session_id == Position.session_id)
            .outerjoin(TradeMode, TradeMode.mode == SessionModel.trademode)
            .filter(Position.status == "on")
            .order_by(Position.id)
            .all()
        )
    except Exception:  # noqa: BLE001
        return []


def _post_position_check(payload: dict[str, Any], log: Callable[[str], None]) -> dict[str, Any]:
    """Делает запрос к SDK /positions/position_check с проверкой ошибок."""
    url = f"{SDK_URL}{POSITIONS_POSITION_CHECK}"
    try:
        response = requests.post(url, json=payload, timeout=READ_REQUEST_TIMEOUT)
    except requests.Timeout as exc:
        log("SDK timeout: sdk_unavailable")
        raise RuntimeError("sdk_unavailable") from exc
    except requests.RequestException as exc:
        msg = f"sdk_error: {type(exc).__name__}: {exc}"
        log(f"SDK request error: {msg}")
        raise RuntimeError(msg) from exc

    try:
        data = response.json()
    except ValueError as exc:
        text_preview = (response.text or "")[:500]
        log(f"SDK bad JSON, raw text (trimmed 500): {text_preview}")
        raise RuntimeError("sdk_bad_response") from exc
    if not isinstance(data, dict):
        log(f"SDK bad JSON type: {type(data).__name__}")
        raise RuntimeError("sdk_bad_response")

    if 200 <= response.status_code < 300 and data.get("success"):
        return data

    message = data.get("error") or data.get("message") or data.get("detail") or f"HTTP {response.status_code}"
    raise RuntimeError(message)


def _build_range_context(
    vector: str | None,
    lower_bin: int | None,
    upper_bin: int | None,
    current_bin: int | None,
    post_bin_buffer: int | None,
) -> dict[str, int | bool] | None:
    """Собирает словарь с расчётами по коридору и буферу."""
    if vector not in {"up", "down"}:
        return None
    if None in (lower_bin, upper_bin, current_bin, post_bin_buffer):
        return None

    start_range_bin = lower_bin if vector == "up" else upper_bin
    end_range_bin = upper_bin if vector == "up" else lower_bin
    bins_away_to_start = abs(current_bin - start_range_bin)

    if vector == "up":
        end_bin_with_buffer = end_range_bin + post_bin_buffer
        over_range = current_bin >= end_bin_with_buffer
    else:
        end_bin_with_buffer = end_range_bin - post_bin_buffer
        over_range = current_bin <= end_bin_with_buffer

    return {
        "start_range_bin": start_range_bin,
        "end_range_bin": end_range_bin,
        "end_bin_with_buffer": end_bin_with_buffer,
        "over_range": over_range,
        "bins_away": bins_away_to_start,
        "bins_away_from_end": abs(current_bin - end_bin_with_buffer),
    }


def _process_position(
    db: Session,
    position: Position,
    session_model: SessionModel | None,
    trade_mode: TradeMode | None,
    log: Callable[[str], None],
    *,
    admin=None,
) -> None:
    """Обрабатывает одну позицию: SDK-чек и простая логика ребаланса."""
    pos_id = getattr(position, "id", None)
    session_id = getattr(session_model, "session_id", None)
    vector = (getattr(session_model, "vector", None) or "").lower() or None
    trade_mode_code = getattr(session_model, "trademode", None) or getattr(position, "trademode", None)

    log(f"position {pos_id}: session={session_id} mode={trade_mode_code} vector={vector}")

    if not position.position_pubkey:
        log(f"position {pos_id}: нет position_pubkey, пропуск")
        return

    payload = {
        "pool_pubkey": position.pool_pubkey,
        "user_pubkey": position.user_pubkey,
        "position_pubkey": position.position_pubkey,
    }
    try:
        check_result = _post_position_check(payload, log)
    except Exception as exc:  # noqa: BLE001
        log(f"position {pos_id}: ошибка SDK: {exc}")
        return

    current_bin = _safe_int(check_result.get("current_binid"))
    lower_bin = _safe_int(check_result.get("lower_binid"))
    upper_bin = _safe_int(check_result.get("upper_binid"))
    in_bins = bool(check_result.get("in_bins"))

    if in_bins:
        log("SDK response: in_bins=true")
        log(f"rebalance {pos_id}: no need action")
        return

    log(f"SDK response: in_bins=false range={lower_bin}/{upper_bin} current_bin={current_bin} vector={vector}")

    if trade_mode is None:
        log(f"position {pos_id}: режим {trade_mode_code} не найден в trademodes")
        return

    post_bin_buffer = _safe_int(getattr(trade_mode, "post_bin_buffer", None))
    range_context = _build_range_context(vector, lower_bin, upper_bin, current_bin, post_bin_buffer)
    if range_context is None:
        log(f"position {pos_id}: недостаточно данных для расчётов (vector={vector}, bins={lower_bin}/{upper_bin}, " f"current_bin={current_bin}, buffer={post_bin_buffer})")
        return

    log("computing 1: " f"start_range_bin={range_context['start_range_bin']} " f"end_range_bin={range_context['end_range_bin']} " f"bins_away_from_start={range_context['bins_away']}")

    log(
        "computing 2: "
        f"end_bin_with_buffer={range_context['end_bin_with_buffer']} "
        f"over_range={'true' if range_context['over_range'] else 'false'} "
        f"bins_away_from_end={range_context['bins_away_from_end']}"
    )
    if range_context["over_range"]:
        log(f"rebalance {pos_id}: trigger REB-STANDARD -> withdraw_before_rebalance")
        try:
            withdraw_res = withdraw_before_rebalance(db, position, admin=admin)
        except Exception as exc:  # noqa: BLE001
            log(f"rebalance {pos_id}: withdraw error: {exc}")
            return

        if not withdraw_res.get("success"):
            log(f"rebalance {pos_id}: withdraw failed reason={withdraw_res.get('reason')} logs={withdraw_res.get('logs')}")
            return

        new_session_id = getattr(session_model, "session_id", None) or getattr(withdraw_res.get("session"), "session_id", None) or withdraw_res.get("session_id")
        if not new_session_id:
            log(f"rebalance {pos_id}: withdraw ok, но session_id не найден")
            return

        log(f"rebalance {pos_id}: withdraw ok, starting rebalance_standard session_id={new_session_id}")
        try:
            start_res = rebalance_standard(db, session_id=int(new_session_id), admin=admin)
        except Exception as exc:  # noqa: BLE001
            log(f"rebalance {pos_id}: rebalance start error: {exc}")
            return

        if not start_res.get("success"):
            log(f"rebalance {pos_id}: rebalance start failed reason={start_res.get('reason')}")
            return

        new_pos = start_res.get("position")
        new_tx = None
        sdk_resp = start_res.get("sdk_response")
        if isinstance(sdk_resp, dict):
            new_tx = sdk_resp.get("txid")
        log(f"rebalance {pos_id}: new position started id={getattr(new_pos, 'id', None)} txid={new_tx}")
        return

    max_bins_limit = _safe_int(getattr(trade_mode, "max_bins_away_up", None)) if vector == "down" else _safe_int(getattr(trade_mode, "max_bins_away_down", None))
    priority = (getattr(session_model, "priority", None) or "").lower()
    priority_mult = _safe_int(getattr(trade_mode, "priority_mult", None)) or PRIORITY_LIMIT_MULTIPLIER
    if priority == "x" and vector == "up" and max_bins_limit is not None:
        max_bins_limit *= priority_mult
        log(f"rebalance {pos_id}: priority=x, max_bins_away_down extended to {max_bins_limit} (mult={priority_mult})")
    if priority == "y" and vector == "down" and max_bins_limit is not None:
        max_bins_limit *= priority_mult
        log(f"rebalance {pos_id}: priority=y, max_bins_away_up extended to {max_bins_limit} (mult={priority_mult})")
    if max_bins_limit is not None:
        log(f"computing 3: start_range_bin={range_context['start_range_bin']} " f"bins_away={range_context['bins_away']} max_limit={max_bins_limit}")
        if range_context["bins_away"] > max_bins_limit:
            log(f"rebalance {pos_id}: trigger REB-BIN-LIMIT -> withdraw_before_rebalance")
            try:
                withdraw_res = withdraw_before_rebalance(db, position, admin=admin)
            except Exception as exc:  # noqa: BLE001
                log(f"rebalance {pos_id}: withdraw error: {exc}")
                return

            if not withdraw_res.get("success"):
                log(f"rebalance {pos_id}: withdraw failed reason={withdraw_res.get('reason')} logs={withdraw_res.get('logs')}")
                return

            new_session_id = getattr(session_model, "session_id", None) or getattr(withdraw_res.get("session"), "session_id", None) or withdraw_res.get("session_id")
            if not new_session_id:
                log(f"rebalance {pos_id}: withdraw ok, но session_id не найден")
                return

            step_up = _safe_int(getattr(trade_mode, "step_bins_limit_up", None)) or 0
            step_down = _safe_int(getattr(trade_mode, "step_bins_limit_down", None)) or 0
            bins_up_rebalance = _safe_int(getattr(trade_mode, "bins_up_rebalance", None)) or 0
            bins_down_rebalance = _safe_int(getattr(trade_mode, "bins_down_rebalance", None)) or 0
            if vector == "up":
                start_range_bin = (current_bin or 0) + step_up
                end_range_bin = start_range_bin + bins_up_rebalance
            else:
                start_range_bin = (current_bin or 0) - step_down
                end_range_bin = start_range_bin - bins_down_rebalance
            log(f"rebalance {pos_id}: computed corridor start={start_range_bin} end={end_range_bin} current_bin={current_bin}")
            log(f"rebalance {pos_id}: withdraw ok, starting rebalance_binlimit session_id={new_session_id}")
            try:
                start_res = rebalance_binlimit(db, session_id=int(new_session_id), current_binid=current_bin, admin=admin)
            except Exception as exc:  # noqa: BLE001
                log(f"rebalance {pos_id}: rebalance start error: {exc}")
                return

            if not start_res.get("success"):
                log(f"rebalance {pos_id}: rebalance start failed reason={start_res.get('reason')}")
                return

            new_pos = start_res.get("position")
            new_tx = None
            sdk_resp = start_res.get("sdk_response")
            if isinstance(sdk_resp, dict):
                new_tx = sdk_resp.get("txid")
            log(f"rebalance {pos_id}: new position started id={getattr(new_pos, 'id', None)} txid={new_tx}")
            return

    timeout_seconds = _safe_int(getattr(trade_mode, "position_timeout", None))
    updated_at = getattr(position, "updated_at", None)
    if timeout_seconds is not None and updated_at:
        now = datetime.now()
        elapsed_raw = (now - updated_at).total_seconds()
        elapsed = max(0, elapsed_raw)
        remaining = int(timeout_seconds - elapsed)
        log(f"computing 4: timeout_limit={timeout_seconds}с " f"remaining={int(remaining)} elapsed={int(elapsed)}с raw={int(elapsed_raw)}")
        if remaining <= 0:
            log(f"rebalance {pos_id}: Заглушка REB-TIMEOUT " f"(elapsed={int(elapsed)}с limit={timeout_seconds}с)")
            return
        log(f"rebalance {pos_id}: no need action")
    else:
        log("computing 4: нет данных по timeout (position_timeout/updated_at)")


def run_rebalance(db: Session, log: Callable[[str], None], *, admin=None) -> None:
    """Запускает проверку всех активных позиций."""
    positions = _load_open_positions(db)
    log(f"found open positions: {len(positions)}")
    for position, session_model, trade_mode in positions:
        _process_position(db, position, session_model, trade_mode, log, admin=admin)
