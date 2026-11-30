# schemas/exchange.py
from decimal import Decimal

from pydantic import BaseModel, Field


class SwapRequest(BaseModel):
    wallet_pubkey: str = Field(..., min_length=32)
    token_mint_give: str
    token_mint_get: str
    amount: Decimal
    decimals: int = 0
    slippage_prc: Decimal | None = None
    priority_fee_lamports: int | None = None
