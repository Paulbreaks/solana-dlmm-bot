# Нужен чтобы /schemas была настроена как модуль Python

from .exchange import SwapRequest  # noqa: F401

__all__ = ["SwapRequest"]
