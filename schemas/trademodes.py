from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, conint, constr

AllowedTradeMode = Literal[
    "mode1",
    "mode2",
    "mode3",
    "mode4",
    "mode5",
    "mode6",
    "mode7",
    "mode8",
]


class TradeModeBase(BaseModel):
    """Базовые поля торгового режима."""

    mode_description: constr(min_length=1, max_length=128, strip_whitespace=True)
    bin_buffer: conint(ge=0)
    post_bin_buffer: conint(ge=0)
    priority_mult: conint(ge=1)
    bins_start_range: conint(ge=0)
    bins_up_rebalance: conint(ge=0)
    bins_down_rebalance: conint(ge=0)
    up_from_last_binid: conint(ge=0)
    down_from_last_binid: conint(ge=0)
    cooldown: conint(ge=0)
    position_timeout: conint(ge=0)
    up_from_cbinid_at: conint(ge=0)
    down_from_cbinid_at: conint(ge=0)
    max_bins_away_up: conint(ge=0)
    max_bins_away_down: conint(ge=0)
    step_bins_limit_up: int
    step_bins_limit_down: int

    model_config = ConfigDict(extra="forbid")


class TradeModeCreate(TradeModeBase):
    """Создание нового торгового режима."""

    mode: AllowedTradeMode | None = Field(default=None)


class TradeModeUpdate(BaseModel):
    """Частичное обновление торгового режима."""

    mode_description: constr(min_length=1, max_length=128, strip_whitespace=True) | None = None
    bin_buffer: conint(ge=0) | None = None
    post_bin_buffer: conint(ge=0) | None = None
    priority_mult: conint(ge=1) | None = None
    bins_start_range: conint(ge=0) | None = None
    bins_up_rebalance: conint(ge=0) | None = None
    bins_down_rebalance: conint(ge=0) | None = None
    up_from_last_binid: conint(ge=0) | None = None
    down_from_last_binid: conint(ge=0) | None = None
    cooldown: conint(ge=0) | None = None
    position_timeout: conint(ge=0) | None = None
    up_from_cbinid_at: conint(ge=0) | None = None
    down_from_cbinid_at: conint(ge=0) | None = None
    max_bins_away_up: conint(ge=0) | None = None
    max_bins_away_down: conint(ge=0) | None = None
    step_bins_limit_up: int | None = None
    step_bins_limit_down: int | None = None

    model_config = ConfigDict(extra="forbid")


class TradeModeRead(TradeModeBase):
    """Представление торгового режима для API."""

    id: int
    mode: AllowedTradeMode

    model_config = ConfigDict(from_attributes=True)
