from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class WalletCreate(BaseModel):
    """Параметры для создания кошелька через SDK."""

    wallet_type: Literal["trader", "investor"] = Field(..., description="Тип кошелька")


class WalletRead(BaseModel):
    """Сериализация кошелька для ответов API."""

    id: int
    user_pubkey: str = Field(alias="pubkey")
    type: str
    status: str
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
