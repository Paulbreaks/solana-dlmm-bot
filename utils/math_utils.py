# utils/math_utils.py
# Работа с числами: округления, проценты, bps, clamp.

from __future__ import annotations

from decimal import ROUND_DOWN, Decimal, InvalidOperation, getcontext

# Общая точность арифметики Decimal
getcontext().prec = 28

TWO_DP = Decimal("0.01")  # шаг для 2 знаков
SIX_DP = Decimal("0.000001")  # шаг для 6 знаков


# Преобразует вход к Decimal через str(), бросает ValueError при неудаче.
def to_decimal(val) -> Decimal:
    if isinstance(val, Decimal):
        return val
    try:
        return Decimal(str(val))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f"invalid decimal: {val!r}")  # noqa: B904


# Округляет значение до 2 знаков (банковское ROUND_DOWN).
def round_2dp(val) -> Decimal:
    return to_decimal(val).quantize(TWO_DP, rounding=ROUND_DOWN)


# Округляет значение до 6 знаков (банковское ROUND_DOWN).
def round_6dp(val) -> Decimal:
    return to_decimal(val).quantize(SIX_DP, rounding=ROUND_DOWN)


# Округляет по количеству знаков 2 или 6. Иное значение не допускается.
def round_token(val, decimals: int) -> Decimal:
    if decimals == 2:
        return round_2dp(val)
    if decimals == 6:
        return round_6dp(val)
    raise ValueError(f"unsupported decimals: {decimals}; only 2 or 6 allowed")


# Ограничивает значение в диапазоне [lo, hi], границы включительно.
def clamp(x, lo, hi):
    x = to_decimal(x)
    lo = to_decimal(lo)
    hi = to_decimal(hi)
    if lo > hi:
        lo, hi = hi, lo
    return max(lo, min(x, hi))


# Сравнивает числа с учётом относительной и абсолютной погрешности.
def isclose(a, b, rel: Decimal = Decimal("1e-9"), abs_: Decimal = Decimal("0")) -> bool:
    a = to_decimal(a)
    b = to_decimal(b)
    diff = abs(a - b)
    return diff <= max(rel * max(abs(a), abs(b)), abs_)


def calc_gas_fee_usd(gas_fee_sol, sol_usd_rate):
    """Возвращает комиссию газа в USD, если заданы корректные значения."""
    try:
        fee_sol = to_decimal(gas_fee_sol)
        rate = to_decimal(sol_usd_rate)
    except ValueError:
        return None
    if fee_sol <= 0 or rate <= 0:
        return None
    return round_6dp(fee_sol * rate)
