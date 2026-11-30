import logging
import re
from typing import Any

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from config import settings
from constants.roles import POWER_ADMIN_ROLES
from crud import pools as crud_pools
from database import get_db
from services.meteora_api import fetch_pool_data
from utils.auth import get_current_user
from utils.templates import templates

router = APIRouter(prefix="/pools", tags=["pools"])
logger = logging.getLogger(__name__)
POOL_ADDRESS_REGEX = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,64}$")
POOLS_URL = settings.admin_path("pools")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


# ------------------------------ EXCEPTIONS -----------------------------------
class PoolOperationError(Exception):
    """Исключение для ожидаемых ошибочных ситуаций с пулом."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


# ------------------------------ REDIRECTS -------------------------------------
def _redirect_success(code: str) -> RedirectResponse:
    return RedirectResponse(
        url=f"{POOLS_URL}?success={code}",
        status_code=status.HTTP_302_FOUND,
    )


def _redirect_error(code: str) -> RedirectResponse:
    return RedirectResponse(
        url=f"{POOLS_URL}?error={code}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


# ------------------------------ VALIDATION ------------------------------------
def _sanitize_pool_address(pool_address: str) -> str:
    address = (pool_address or "").strip()
    if not address or not POOL_ADDRESS_REGEX.match(address):
        raise PoolOperationError("pool_invalid")
    return address


# ------------------------------ PAYLOAD PREP ----------------------------------
def _prepare_pool_payload(pool_address: str, api_payload: dict[str, Any]) -> dict[str, Any]:
    bin_step = api_payload.get("bin_step")
    base_fee = api_payload.get("base_fee_percentage")
    if bin_step is None or base_fee is None:
        raise PoolOperationError("pool_invalid")

    try:
        bin_step_int = int(bin_step)
        base_fee_float = float(base_fee)
    except (TypeError, ValueError) as exc:
        raise PoolOperationError("pool_invalid") from exc

    name = (api_payload.get("name") or "").strip()
    tokens = [part.strip() for part in name.replace("/", "-").split("-") if part and part.strip()]
    if len(tokens) < 2:
        raise PoolOperationError("pool_invalid")

    sx, sy = tokens[0].upper(), tokens[1].upper()
    mint_x = api_payload.get("mint_x") or api_payload.get("mintX")
    mint_y = api_payload.get("mint_y") or api_payload.get("mintY")
    if not (mint_x and mint_y and sx and sy) or mint_x == mint_y:
        raise PoolOperationError("pool_invalid")

    return {
        "pool_address": pool_address,
        "pair": f"{sx}-{sy}",
        "bin_step": bin_step_int,
        "base_fee_percentage": base_fee_float,
        "token_x_pubkey": mint_x,
        "token_y_pubkey": mint_y,
    }


# --------------------------- CREATE POOL LOGIC -------------------------------
def _create_pool_record(db: Session, pool_address: str):
    address = _sanitize_pool_address(pool_address)

    if crud_pools.get_pool_by_address(db, address):
        raise PoolOperationError("pool_already_exists")

    try:
        api_data = fetch_pool_data(address)
    except RuntimeError as exc:
        logger.warning("[POOLS] Meteora API error for %s: %s", address, exc)
        raise PoolOperationError("pool_invalid") from exc

    payload = _prepare_pool_payload(address, api_data)

    try:
        return crud_pools.create_pool(db=db, **payload)
    except ValueError as exc:
        raise PoolOperationError(str(exc)) from exc
    except RuntimeError as exc:
        raise PoolOperationError("server_error") from exc


# --------------------------- STATUS CHANGE LOGIC ------------------------------
def _change_status_form(
    pool_id: int,
    target_status: str,
    success_code: str,
    already_code: str,
    error_code: str,
    db: Session,
    admin,
) -> RedirectResponse:
    if getattr(admin, "power", None) not in POWER_ADMIN_ROLES:
        return _redirect_error("no_permission")

    pool = crud_pools.get_pool_by_id(db, pool_id)
    if not pool:
        return _redirect_error("pool_not_existing")

    if pool.status == target_status:
        return _redirect_success(already_code)

    try:
        crud_pools.set_pool_status(db, pool_id, target_status)
    except ValueError as exc:
        code = str(exc)
        if code == "pool_not_found":
            return _redirect_error("pool_not_existing")
        return _redirect_error(error_code)
    except Exception as exc:  # noqa: BLE001 - хотим любой сбой превратить в redirect
        logger.exception("[POOL_STATUS] %s", exc)
        return _redirect_error(error_code)

    return _redirect_success(success_code)


# ------------------------------------------------------------------------------
# ROUTES
# ------------------------------------------------------------------------------


@router.get("", response_class=HTMLResponse)
def pools_page(
    request: Request,
    db: Session = Depends(get_db),
    admin=Depends(get_current_user),
):
    """Страница со списком пулов."""
    pools = crud_pools.get_all_pools(db)
    return templates.TemplateResponse(
        "admin/pools/list.html",
        {
            "request": request,
            "admin": admin,
            "pools": pools,
        },
    )


@router.get("/fragment", response_class=HTMLResponse)
def pools_fragment(
    request: Request,
    db: Session = Depends(get_db),
    _: object = Depends(get_current_user),
):
    """Фрагмент таблицы пулов для AJAX-обновления."""
    pools = crud_pools.get_all_pools(db)
    return templates.TemplateResponse(
        "admin/pools/_table_body.html",
        {
            "request": request,
            "pools": pools,
        },
    )


@router.post("/create")
def create_pool_form(
    pool_address: str = Form(...),
    db: Session = Depends(get_db),
    admin=Depends(get_current_user),
):
    """HTML-form: создать пул через админку."""
    try:
        _create_pool_record(db, pool_address)
    except PoolOperationError as exc:
        logger.warning("[POOL_CREATE] %s (%s)", exc.code, pool_address)
        allowed = {"pool_second_must_be_stable", "pool_already_exists", "token_not_found", "server_error"}
        code = exc.code if exc.code in allowed else "pool_invalid"
        return _redirect_error(code)
    except RuntimeError:
        logger.exception("[POOL_CREATE] DB error")
        return _redirect_error("pool_invalid")

    return _redirect_success("pool_added")


@router.post("/{pool_id}/delete")
def delete_pool_form(
    pool_id: int,
    db: Session = Depends(get_db),
    admin=Depends(get_current_user),
):
    """HTML-form: удалить пул через админку."""
    if getattr(admin, "power", None) not in POWER_ADMIN_ROLES:
        return _redirect_error("no_permission")

    pool = crud_pools.get_pool_by_id(db, pool_id)
    if not pool:
        return _redirect_error("pool_not_existing")

    try:
        crud_pools.delete_pool(db, pool)
    except ValueError as exc:
        code = str(exc)
        if code in {"pool_delete_forbidden", "pool_delete_forbidden_is_on"}:
            return _redirect_error(code)
        return _redirect_error("pool_delete_failed")
    except RuntimeError as exc:
        logger.exception("[POOL_DELETE] %s", exc)
        return _redirect_error("pool_delete_failed")

    return _redirect_success("pool_deleted")


# --------------------------- ENABLE / DISABLE POOL -----------------------------
@router.post("/{pool_id}/enable")
def enable_pool(
    pool_id: int,
    db: Session = Depends(get_db),
    admin=Depends(get_current_user),
):
    """HTML-form: включить пул."""
    return _change_status_form(
        pool_id=pool_id,
        target_status="on",
        success_code="pool_enabled",
        already_code="pool_already_on",
        error_code="pool_enable_failed",
        db=db,
        admin=admin,
    )


@router.post("/{pool_id}/disable")
def disable_pool(
    pool_id: int,
    db: Session = Depends(get_db),
    admin=Depends(get_current_user),
):
    """HTML-form: выключить пул."""
    return _change_status_form(
        pool_id=pool_id,
        target_status="off",
        success_code="pool_disabled",
        already_code="pool_already_off",
        error_code="pool_disable_failed",
        db=db,
        admin=admin,
    )
