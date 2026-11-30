# utils/parse_utils.py
# Безопасные парсеры примитивных типов и нормализация данных.

from __future__ import annotations

from decimal import Decimal, InvalidOperation


def safe_int(x, default: int | None = None) -> int | None:
    """
    Преобразует значение к int. Возвращает default при ошибке.
    """
    try:
        return int(x)
    except (TypeError, ValueError):
        return default


def safe_decimal(x, default: Decimal | None = None) -> Decimal | None:
    """
    Преобразует значение к Decimal через str(). Возвращает default при ошибке.
    Не выполняет округление.
    """
    try:
        return Decimal(str(x))
    except (InvalidOperation, ValueError, TypeError):
        return default


def normalize_email(email: str | None) -> str:
    """
    Нормализация email: обрезает пробелы и приводит к нижнему регистру.
    Формат не валидирует.
    """
    return (email or "").strip().lower()
