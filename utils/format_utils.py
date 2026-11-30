# utils/format_utils.py
# Форматирование значений для ответов API и логов (деньги, проценты, даты и т.п.).

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from utils.math_utils import round_2dp, round_6dp, to_decimal

# ----------------------- MONEY / AMOUNT / PERCENT FORMATTING --------------------


# Форматирует денежную сумму с 2 знаками (без экспоненты).
def fmt_money_2dp(x) -> str:
    return f"{round_2dp(x):f}"


# Форматирует величину/цену с 6 знаками (без экспоненты).
def fmt_amount_6dp(x) -> str:
    return f"{round_6dp(x):f}"


# Форматирует процент: вход как доля (0..1), вывод с 2 знаками и знаком %.
def fmt_pct_2dp(x) -> str:
    d = to_decimal(x) * Decimal(100)
    return f"{round_2dp(d):f}%"


# ----------------------- DATE / TIME FORMATTING --------------------


# Формат даты и времени: 12:30 | 19.09.20, если пусто то "-"
def fmt_dt_short(dt):
    try:
        return dt.strftime("%H:%M | %d.%m.%y") if dt else "-"
    except Exception:
        return "-"


# Формат продолжительности времени: 2д.12ч.42м. Если пусто то "-"
def fmt_duration(start, end=None):
    if not start:
        return "-"
    end = end or datetime.now()
    try:
        total = int(max(0, (end - start).total_seconds()))
        d, rem = divmod(total, 86400)
        h, rem = divmod(rem, 3600)
        m, _ = divmod(rem, 60)
        parts = []
        if d > 0:
            parts.append(f"{d}д.")
        if d > 0 or h > 0:
            parts.append(f"{h}ч.")
        parts.append(f"{m}м.")
        return "".join(parts)
    except Exception:
        return "-"
