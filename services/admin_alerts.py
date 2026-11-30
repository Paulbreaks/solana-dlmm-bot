from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def notify_admin(message: str) -> None:
    """Заглушка уведомлений админа (телеграм)."""
    logger.warning("[ADMIN_NOTIFY] %s", message)
