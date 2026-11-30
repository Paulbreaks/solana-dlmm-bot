# Здесь ендпоинты нашего локального SDK и API Meteora

import os

from config import settings as config_settings

# Meteora external URL
DLMM_POOL_API_URL = os.getenv("API_MET") + "/pair/{address}"

# Base SDK URL
SDK_URL = config_settings.sdk_url.rstrip("/")

# Create new wallet
WALLET_CREATE = "/wallet/create"

# Wallet user balance
WALLET_BALANCE = "/wallet/balance_info"

# Transfer tokens
WALLET_TRANSFER = "/wallet/transfer_token"

# Wrap (SOL ↔ WSOL)
WRAP_SOL = "/wrap_sol/wrap"
UNWRAP_SOL = "/wrap_sol/unwrap"

# Pool info endpoints
POOLINFO_SUMMARY = "/poolinfo/summary"

# User balance in tolens of the pool
POOLINFO_USER_BALANCES = "/poolinfo/user_balances"

# Bin info (current BinId)
POOLINFO_BININFO = "/poolinfo/bin_info"

# Position info
POSITIONS_POSITION_CHECK = "/positions/position_check"
# POSITIONS_POSITION_CHECK = "/mocks/position_check"
POSITIONS_POSITION_INFO = "/positions/position_info"

# Position txid (tokens & fees)
POOLINFO_POSITION_TXID = "/poolinfo/position_txid"

# DLMM srart/stop endpoints
EXECUTE_PLACE_LIQUIDITY = "/execute/place_liquidity"
EXECUTE_REMOVE_LIQUIDITY = "/execute/remove_liquidity"

# Swap endpoints
SWAP_EXPRESS = "/swap/express"

# TX info
TX_SUMMARY = "/tx/summary"
TX_PRICE = "/tx/price"
TX_PRICE_ARRAY = "/tx/price_array"

# Token endpoints
TOKENS_TOKEN_INFO = "/tokens/token_info"

# Mock endpoints
MOCKS_POSITION_CHECK = "/mocks/position_check"
