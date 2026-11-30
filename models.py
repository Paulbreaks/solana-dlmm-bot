from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    Enum,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import synonym
from sqlalchemy.sql import func

from database import Base


class History(Base):
    __tablename__ = "history"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    session_id = Column(BigInteger, nullable=False)
    position_id = Column(BigInteger, nullable=False)
    trademode = Column(String(64), nullable=False)
    binid_last = Column(BigInteger, nullable=False)
    rate_sol_usd = Column(Numeric(16, 2), nullable=False, server_default="0.00")
    token_x_amount = Column(Numeric(20, 6), nullable=False, server_default="0.000000")
    token_y_amount = Column(Numeric(20, 6), nullable=False, server_default="0.000000")
    total_xy_usd = Column(Numeric(16, 2), nullable=False, server_default="0.00")
    fee_x_amount = Column(Numeric(20, 6), nullable=False, server_default="0.000000")
    fee_y_amount = Column(Numeric(20, 6), nullable=False, server_default="0.000000")
    total_fee_usd = Column(Numeric(16, 2), nullable=False, server_default="0.00")
    token_side = Column(Enum("x", "y", "xy", name="history_token_side"), nullable=False)
    total_usd = Column(Numeric(12, 2), nullable=False, server_default="0.00")
    closed_at = Column(DateTime, nullable=False, server_default=func.current_timestamp())


class Pool(Base):
    __tablename__ = "pools"

    id = Column(mysql.BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    pool_pair = Column(String(64), nullable=True)
    pair = synonym("pool_pair")

    pool_pubkey = Column(String(64), nullable=False)
    pool_address = synonym("pool_pubkey")

    token_x_pubkey = Column(String(64), nullable=True)
    token_y_pubkey = Column(String(64), nullable=True)

    rate_in_usd = Column(Numeric(12, 2), nullable=False, server_default="0.00")
    actual_price = synonym("rate_in_usd")

    binstep = Column(BigInteger, nullable=False, server_default="0")
    bin_step = synonym("binstep")

    binstep_prc = Column(Numeric(20, 6), nullable=False, server_default="0.000000")
    base_fee_percentage = synonym("binstep_prc")

    current_binid = Column(BigInteger, nullable=False, server_default="0")
    current_bin = synonym("current_binid")

    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )
    status = Column(
        Enum("off", "on", "inactive", name="pool_status"),
        nullable=False,
        server_default="on",
    )


class Position(Base):
    __tablename__ = "positions"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    session_id = Column(BigInteger, nullable=False)
    trademode = Column(String(64), nullable=False)
    pool_id = Column(BigInteger, nullable=False)
    pool_pubkey = Column(String(64), nullable=False)
    user_pubkey = Column(String(64), nullable=False)
    user_encrypted_key = Column(String(255), nullable=False)
    position_pubkey = Column(String(64), nullable=True)
    token_x_send = Column(Numeric(20, 6), nullable=False, server_default="0.000000")
    token_y_send = Column(Numeric(20, 6), nullable=False, server_default="0.000000")
    rate_xy_send = Column(Numeric(16, 2), nullable=False, server_default="0.00")
    token_x_get = Column(Numeric(20, 6), nullable=False, server_default="0.000000")
    token_y_get = Column(Numeric(20, 6), nullable=False, server_default="0.000000")
    rate_xy_get = Column(Numeric(20, 6), nullable=False, server_default="0.000000")
    upper_binid = Column(BigInteger, nullable=True)
    lower_binid = Column(BigInteger, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.current_timestamp())
    updated_at = Column(DateTime, nullable=True, onupdate=func.current_timestamp())
    closed_at = Column(DateTime, nullable=True)
    status = Column(
        Enum("on", "process", "closed", "err_start", "err_stop", name="position_status"),
        nullable=False,
        server_default="process",
    )


class SessionModel(Base):
    __tablename__ = "sessions"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_ulid = Column(String(64), nullable=True)
    session_id = Column(BigInteger, nullable=False)
    trademode = Column(String(10), nullable=False, server_default="mode1")
    pool_id = Column(BigInteger, nullable=False)
    token_x_amount = Column(Numeric(20, 6), nullable=False, server_default="0.000000")
    token_y_amount = Column(Numeric(20, 6), nullable=False, server_default="0.000000")
    start_bin = Column(BigInteger, nullable=True)
    vector = Column(
        Enum("up", "down", name="session_vector"),
        nullable=True,
    )
    priority = Column(
        Enum("none", "x", "y", name="session_priority"),
        nullable=False,
        server_default="none",
    )
    status = Column(
        Enum("process", "on", "error", "closed", "paused", name="session_status"),
        nullable=False,
        server_default="process",
    )
    created_at = Column(DateTime, nullable=False, server_default=func.current_timestamp())
    updated_at = Column(DateTime, nullable=True, onupdate=func.current_timestamp())
    closed_at = Column(DateTime, nullable=True)


class Setting(Base):
    __tablename__ = "settings"
    __table_args__ = (UniqueConstraint("param_key", name="uq_settings_param_key"),)

    id = Column(mysql.BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    param_key = Column(String(100), nullable=False)
    param_value = Column(Text, nullable=True)
    comment = Column(Text, nullable=True)
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )


class Token(Base):
    __tablename__ = "tokens"
    __table_args__ = (UniqueConstraint("token_pubkey", name="uq_tokens_token_pubkey"),)

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    token_pubkey = Column(String(100), nullable=False)
    mint_address = synonym("token_pubkey")
    symbol = Column(String(16), nullable=False)
    token_decimal = Column(mysql.TINYINT(unsigned=True), nullable=False)
    logo_uri = Column(Text, nullable=True)


class TradeMode(Base):
    __tablename__ = "trademodes"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    mode = Column(
        Enum(
            "mode1",
            "mode2",
            "mode3",
            "mode4",
            "mode5",
            "mode6",
            "mode7",
            "mode8",
            name="trade_mode",
        ),
        nullable=False,
    )
    bin_buffer = Column(mysql.BIGINT(unsigned=True), nullable=False)
    post_bin_buffer = Column(mysql.BIGINT(unsigned=True), nullable=False)
    priority_mult = Column(mysql.BIGINT(unsigned=True), nullable=False, server_default="1")
    bins_start_range = Column(mysql.BIGINT(unsigned=True), nullable=False)
    up_from_last_binid = Column(mysql.BIGINT(unsigned=True), nullable=False)
    down_from_last_binid = Column(mysql.BIGINT(unsigned=True), nullable=False)
    cooldown = Column(mysql.BIGINT(unsigned=True), nullable=False)
    position_timeout = Column(mysql.BIGINT(unsigned=True), nullable=False)
    up_from_cbinid_at = Column(mysql.BIGINT(unsigned=True), nullable=False)
    down_from_cbinid_at = Column(mysql.BIGINT(unsigned=True), nullable=False)
    max_bins_away_up = Column(mysql.BIGINT(unsigned=True), nullable=False)
    max_bins_away_down = Column(mysql.BIGINT(unsigned=True), nullable=False)
    step_bins_limit_up = Column(mysql.BIGINT(), nullable=False)
    step_bins_limit_down = Column(mysql.BIGINT(), nullable=False)
    bins_up_rebalance = Column(mysql.BIGINT(unsigned=True), nullable=False)
    bins_down_rebalance = Column(mysql.BIGINT(unsigned=True), nullable=False)
    mode_description = Column(String(255), nullable=False)


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(mysql.BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    type = Column(
        Enum("start", "stop", "withdraw", "swap", name="transaction_type"),
        nullable=False,
    )
    user_ulid = Column(String(64), nullable=True)
    session_id = Column(BigInteger, nullable=True)
    position_id = Column(BigInteger, nullable=True)
    gas_fee_usd = Column(Numeric(20, 6), nullable=False, server_default="0.000000")
    tx_signature = Column(String(255), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.current_timestamp())


class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("email", name="uq_users_email"),)

    id = Column(mysql.BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    user_ulid = Column(String(64), nullable=False)
    name = Column(String(64), nullable=True)
    email = Column(String(255), nullable=False)
    wallets = Column(String(255), nullable=True)
    password_hash = Column(String(255), nullable=False)
    power = Column(
        "role",
        Enum("boss", "manager", "support", "investor", "guest", name="user_role"),
        nullable=False,
    )
    role = synonym("power")
    created_at = Column(DateTime, nullable=False, server_default=func.current_timestamp())
    updated_at = Column(DateTime, nullable=True, onupdate=func.current_timestamp())
    status = Column(
        Enum("active", "inactive", name="user_status"),
        nullable=False,
        server_default="active",
    )


class Wallet(Base):
    __tablename__ = "wallets"

    id = Column(mysql.BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    type = Column(Enum("trader", "investor", name="wallet_type"), nullable=False)
    user_ulid = Column(String(64), nullable=False)
    pubkey = Column("user_pubkey", String(100), nullable=False)
    user_pubkey = synonym("pubkey")
    encrypted_key = Column("user_encrypted_key", String(255), nullable=False)
    user_encrypted_key = synonym("encrypted_key")
    created_at = Column(DateTime, nullable=False, server_default=func.current_timestamp())
    status = Column(
        Enum("free", "taken", "process", "blocked", name="wallet_status"),
        nullable=False,
        server_default="free",
    )
    session_id = Column(BigInteger, nullable=True)
    fake_x_balance = Column(Numeric(20, 6), nullable=False, server_default="0.000000")
    fake_y_balance = Column(Numeric(20, 6), nullable=False, server_default="0.000000")


__all__ = [
    "History",
    "Pool",
    "Position",
    "SessionModel",
    "Setting",
    "Token",
    "TradeMode",
    "Transaction",
    "User",
    "Wallet",
]
