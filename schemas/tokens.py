from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TokenCreate(BaseModel):
    """Данные для создания токена."""

    token_pubkey: str = Field(..., min_length=32, max_length=64)
    symbol: str = Field(..., min_length=1, max_length=16)
    logo_uri: str | None = Field(default=None, max_length=255)

    model_config = ConfigDict(populate_by_name=True)

    @model_validator(mode="before")
    def fill_pubkey_alias(cls, data: dict[str, object] | object):
        """Поддержать старый ключ mint_address."""
        if isinstance(data, dict) and "token_pubkey" not in data:
            mint = data.get("mint_address")
            if isinstance(mint, str):
                data = dict(data)
                data["token_pubkey"] = mint
        return data


class TokenRead(BaseModel):
    """Ответ API по токену."""

    id: int
    token_pubkey: str
    symbol: str
    token_decimal: int
    logo_uri: str | None = None

    model_config = ConfigDict(from_attributes=True)
