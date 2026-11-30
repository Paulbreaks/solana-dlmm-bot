from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from constants.roles import SUPER_ADMIN_ROLE
from crud import trademodes as crud_trademodes
from database import get_db
from schemas.trademodes import TradeModeCreate, TradeModeRead, TradeModeUpdate
from utils.auth import get_current_user, require_power
from utils.templates import templates

router = APIRouter()
logger = logging.getLogger(__name__)

_EDIT_ROLES = (SUPER_ADMIN_ROLE,)
_IMMUTABLE_MODE = "mode1"
_ALLOWED_MODES: tuple[str, ...] = tuple(f"mode{i}" for i in range(1, 9))

_FIELD_HINTS: dict[str, str] = {
    "mode": "Название режима: mode1, mode2 и т.д.",
    "bin_buffer": "Запас бинов перед началом коридора при ручном старте.",
    "post_bin_buffer": ("Запас бинов перед началом коридора при авто-ребалансе (cron). " "При vector=up прибавляем, при down вычитаем."),
    "priority_mult": "Во сколько раз увеличивать отступ при выбранном приоритете (X/Y).",
    "bins_start_range": "Ширина коридора при ручном запуске: количество бинов от старта до конца.",
    "bins_up_rebalance": ("Ширина коридора при vector=up (авто-ребаланс). Количество бинов от start_range_bin до end_range_bin."),
    "bins_down_rebalance": ("Ширина коридора при vector=down (авто-ребаланс). Количество бинов от start_range_bin до end_range_bin."),
    "up_from_last_binid": ("Отступ вверх от binid_last (history), если остались в X: start_range_bin = binid_last + значение."),
    "down_from_last_binid": ("Отступ вниз от binid_last (history), если остались в Y: start_range_bin = binid_last - значение."),
    "cooldown": "Пауза после закрытия позиции (history.closed_at) перед новым запуском, сек.",
    "position_timeout": "Максимальное время нахождения вне коридора, сек.",
    "up_from_cbinid_at": ("При превышении position_timeout: на сколько бинов выше текущего BinId смещать start_range_bin."),
    "down_from_cbinid_at": ("При превышении position_timeout: на сколько бинов ниже текущего BinId смещать start_range_bin."),
    "max_bins_away_up": "Лимит ухода вверх от стартового бина при vector=down.",
    "max_bins_away_down": "Лимит ухода вниз от стартового бина при vector=up.",
    "step_bins_limit_up": ("Смещение вверх от текущего BinId при превышении max_bins_away_up (REB-BIN-LIMIT)."),
    "step_bins_limit_down": ("Смещение вниз от текущего BinId при превышении max_bins_away_down (REB-BIN-LIMIT)."),
    "mode_description": "Короткое описание режима. Максимум 128 символов.",
}


@router.get("/settings/trademodes", response_class=HTMLResponse)
def trademodes_page(
    request: Request,
    db: Session = Depends(get_db),
    admin=Depends(get_current_user),
):
    """Страница настройки торговых режимов."""
    modes = crud_trademodes.get_all(db)
    mode_items = [TradeModeRead.model_validate(item) for item in modes]
    next_mode = crud_trademodes.next_available_mode(db)
    return templates.TemplateResponse(
        "admin/settings/trademodes.html",
        {
            "request": request,
            "admin": admin,
            "trade_modes": mode_items,
            "trade_modes_json": jsonable_encoder(mode_items),
            "next_mode": next_mode,
            "field_hints": _FIELD_HINTS,
            "can_edit": getattr(admin, "power", None) in _EDIT_ROLES,
            "allowed_modes": _ALLOWED_MODES,
            "active_tab": "trademodes",
        },
    )


@router.get("/trademodes/list", response_model=list[TradeModeRead])
def list_trademodes(
    db: Session = Depends(get_db),
    _: object = Depends(get_current_user),
) -> list[TradeModeRead]:
    """Вернуть все торговые режимы."""
    modes = crud_trademodes.get_all(db)
    return [TradeModeRead.model_validate(item) for item in modes]


@router.get("/trademodes/next")
def next_trademode_name(
    db: Session = Depends(get_db),
    _: object = Depends(get_current_user),
) -> dict[str, str | None]:
    """Вернуть ближайшее свободное имя режима."""
    next_mode = crud_trademodes.next_available_mode(db)
    if not next_mode:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="no_free_mode")
    return {"mode": next_mode}


@router.post("/trademodes", response_model=TradeModeRead, status_code=status.HTTP_201_CREATED)
def create_trademode(
    payload: TradeModeCreate,
    db: Session = Depends(get_db),
    _: object = Depends(require_power(*_EDIT_ROLES)),
) -> TradeModeRead:
    """Создать новый торговый режим."""
    mode_name = payload.mode
    if mode_name and mode_name not in _ALLOWED_MODES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid_mode")

    try:
        record = crud_trademodes.create(db, mode=mode_name, **payload.model_dump(exclude={"mode"}))
    except ValueError as exc:
        message = str(exc)
        if message == "mode_exists":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="mode_exists") from exc
        if message == "no_free_mode":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="no_free_mode") from exc
        if message == "invalid_mode":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid_mode") from exc
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid_input") from exc
    except RuntimeError as exc:
        logger.exception("[TRADEMODES] DB error on create")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="server_error") from exc

    return TradeModeRead.model_validate(record)


@router.put("/trademodes/{mode_id}", response_model=TradeModeRead)
def update_trademode(
    mode_id: int,
    payload: TradeModeUpdate,
    db: Session = Depends(get_db),
    _: object = Depends(require_power(*_EDIT_ROLES)),
) -> TradeModeRead:
    """Обновить существующий торговый режим."""
    record = crud_trademodes.get_by_id(db, mode_id)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="mode_not_found")

    update_data = payload.model_dump(exclude_unset=True, exclude_none=True)
    if not update_data:
        return TradeModeRead.model_validate(record)

    try:
        updated = crud_trademodes.update(db, record, data=update_data)
    except RuntimeError as exc:
        logger.exception("[TRADEMODES] DB error on update for %s", mode_id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="server_error") from exc

    return TradeModeRead.model_validate(updated)


@router.delete("/trademodes/{mode_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_trademode(
    mode_id: int,
    db: Session = Depends(get_db),
    _: object = Depends(require_power(*_EDIT_ROLES)),
) -> None:
    """Удалить торговый режим."""
    record = crud_trademodes.get_by_id(db, mode_id)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="mode_not_found")
    if record.mode == _IMMUTABLE_MODE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="mode_delete_forbidden")

    try:
        crud_trademodes.delete(db, record)
    except RuntimeError as exc:
        logger.exception("[TRADEMODES] DB error on delete for %s", mode_id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="server_error") from exc
