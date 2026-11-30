from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AdminRead(BaseModel):
    """Представление администратора для API."""

    id: int
    user_ulid: str
    name: str | None = None
    email: str
    power: str
    created_at: datetime
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class AdminCreate(BaseModel):
    """Параметры для создания администратора."""

    name: str | None = Field(default=None, max_length=255)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8, max_length=255)
    power: str = Field(..., min_length=3, max_length=32)


class AdminUpdate(BaseModel):
    """Параметры частичного обновления профиля администратора."""

    name: str | None = Field(default=None, max_length=255)
    power: str | None = Field(default=None, min_length=3, max_length=32)


class AdminPasswordUpdate(BaseModel):
    """Смена пароля администратора."""

    password: str = Field(..., min_length=8, max_length=255)
    current_password: str | None = Field(default=None, min_length=8, max_length=255)
