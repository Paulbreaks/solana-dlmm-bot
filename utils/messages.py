# utils/messages.py
# Для работы с текстами ошибок и сообщений, хранящимися в static/messages.json

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

ROOT = Path(__file__).resolve().parent.parent
MESSAGES_PATH = ROOT / "static" / "messages.json"


@lru_cache
def _load_messages() -> dict[str, object]:
    """Один раз читаем словарь сообщений из static/messages.json."""
    with MESSAGES_PATH.open("r", encoding="utf-8") as fp:
        return json.load(fp)


def _resolve(kind: Literal["errorMessages", "successMessages"], key: str | None) -> str | None:
    """Вернуть текст сообщения по ключу. Если не найдено — None."""
    if not key:
        return None
    data = _load_messages()
    bucket = data.get(kind, {}) if isinstance(data, dict) else {}
    if not isinstance(bucket, dict):
        return None
    return bucket.get(key) or bucket.get("default")


def resolve_error_message(key: str | None) -> str | None:
    """Найти текст ошибки по ключу из query-параметра."""
    return _resolve("errorMessages", key)


def resolve_success_message(key: str | None) -> str | None:
    """Найти текст успеха по ключу из query-параметра."""
    return _resolve("successMessages", key)
