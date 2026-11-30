# utils/helpers.py
# Вспомогательные функции: генерация ULID, нормализация email и т.п.

import os
import time

_CROCKFORD32 = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


# ---------------------------- ULID  -------------------------------
def _encode_crockford_base32(b: bytes) -> str:
    """Кодирует 16 байт в 26-символьный Crockford Base32 (как ULID)."""
    n = int.from_bytes(b, byteorder="big")
    out: list[str] = []
    for _ in range(26):
        n, rem = divmod(n, 32)
        out.append(_CROCKFORD32[rem])
    return "".join(reversed(out))


def generate_ulid() -> str:
    """
    ULID = 48 бит времени (мс с эпохи) + 80 бит случайных данных.
    Возвращает строку длиной 26 символов Base32 (без I,L,O,U).
    """
    ts_ms = int(time.time() * 1000)
    ts_bytes = ts_ms.to_bytes(6, byteorder="big", signed=False)
    rand_bytes = os.urandom(10)
    return _encode_crockford_base32(ts_bytes + rand_bytes)


# ----------------------- EMAIL NORMALIZATION --------------------
def normalize_email(email: str | None) -> str:
    """Убираем пробелы и приводим email к нижнему регистру."""
    return (email or "").strip().lower()
