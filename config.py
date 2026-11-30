# config.py
# Базовые настройки приложения и утилиты для скриптов.
# Чтение ENV, логирование, Session scope.

from __future__ import annotations

import logging
import os
from urllib.parse import quote_plus

LOG_FORMAT = "[%(levelname)s] %(message)s"


# -------------------------
# ENV helpers
# -------------------------


def require_env(name: str) -> str:
    val = os.getenv(name)
    if val is None or val.strip() == "":
        raise RuntimeError(f"ENV {name} is required")
    return val


def env_str(name: str, default: str | None = None) -> str | None:
    val = os.getenv(name)
    return val if val is not None and val != "" else default


def env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def normalize_base_path(raw: str | None) -> str:
    if raw is None:
        raw = "/"
    value = raw.strip() or "/"
    if not value.startswith("/"):
        value = f"/{value}"
    if len(value) > 1:
        value = value.rstrip("/")
    return value


def build_mysql_url(user: str, password: str, host: str, port: int, database: str) -> str:
    user_q = quote_plus(user or "")
    pass_q = quote_plus(password or "")
    host_q = host or "localhost"
    return f"mysql+pymysql://{user_q}:{pass_q}@{host_q}:{port}/{database}"


# -------------------------
# Логирование
# -------------------------


class CronLoggerAdapter(logging.LoggerAdapter):
    """Добавляет префикс с тэгом в сообщение лога."""

    def __init__(self, logger: logging.Logger, tag: str) -> None:
        super().__init__(logger, {"cron_tag": tag})

    def process(self, msg, kwargs):
        tag = self.extra.get("cron_tag")
        message = str(msg)
        if tag and not message.startswith("["):
            message = f"[{tag}] {message}"
        return message, kwargs


def resolve_log_level(default: str | int | None = None) -> int:
    """
    Возвращает числовой уровень логирования, принимая строковые обозначения.
    По умолчанию использует Settings.log_level (если доступен).
    """
    if isinstance(default, int):
        return default
    candidate = (default or getattr(globals().get("settings", object()), "log_level", "INFO") or "INFO").upper()
    return getattr(logging, candidate, logging.INFO)


def configure_logging(name: str, level: str | int | None = None, *, tag: str | None = None) -> logging.Logger:
    """
    Возвращает настроенный logger с единым форматированием.
    Не перезаписывает глобальные настройки, если хендлер уже добавлен.
    """
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        logger.addHandler(handler)
    logger.setLevel(resolve_log_level(level))
    logger.propagate = False
    if tag:
        return CronLoggerAdapter(logger, tag)
    return logger


# -------------------------
# Settings
# -------------------------


class Settings:
    # общие
    app_env: str
    log_level: str
    tz: str

    # базовый путь админки
    bot_base: str
    admin_router_prefix: str
    enable_test_routes: bool

    # SDK/внешние API
    sdk_url: str
    api_met: str
    read_request_timeout: float
    write_request_timeout: float

    # БД
    database_url: str

    # Сессии
    session_secret_key: str
    session_secure: bool
    session_max_age: int
    session_cookie_name: str
    session_samesite: str

    # Криптография
    fernet_key: str

    # reCAPTCHA
    recaptcha_enabled: bool
    recaptcha_site_key: str | None
    recaptcha_secret_key: str | None

    def __init__(self) -> None:
        # общие
        self.app_env = env_str("APP_ENV", "development") or "development"
        self.log_level = (env_str("LOG_LEVEL", "INFO") or "INFO").upper()
        self.tz = env_str("TZ", "UTC") or "UTC"

        # базовый путь админки
        self.bot_base = normalize_base_path(env_str("BOT_BASE", "/"))
        self.admin_router_prefix = "" if self.bot_base == "/" else self.bot_base
        self.enable_test_routes = env_bool("ENABLE_TEST_ROUTES", False)

        # SDK и внешние API
        self.sdk_url = require_env("SDK_URL").rstrip("/")
        self.api_met = (env_str("API_MET", "https://dlmm-api.meteora.ag") or "").rstrip("/")
        self.read_request_timeout = env_float("READ_REQUEST_TIMEOUT", 5.0)
        self.write_request_timeout = env_float("WRITE_REQUEST_TIMEOUT", 10.0)

        # БД: сначала пробуем готовый DATABASE_URL, иначе собираем из MYSQL_*
        db_url = env_str("DATABASE_URL", None)
        if not db_url:
            mysql_user = env_str("MYSQL_USER", "root") or "root"
            mysql_password = env_str("MYSQL_PASSWORD", "") or ""
            mysql_host = env_str("MYSQL_HOST", "localhost") or "localhost"
            mysql_port = env_int("MYSQL_PORT", 3306)
            mysql_db = env_str("MYSQL_DATABASE", "app") or "app"
            db_url = build_mysql_url(
                user=mysql_user,
                password=mysql_password,
                host=mysql_host,
                port=mysql_port,
                database=mysql_db,
            )
        self.database_url = db_url

        # Сессии
        self.session_secret_key = require_env("SECRET_KEY")
        self.session_secure = env_bool("SESSION_SECURE", False)
        self.session_max_age = env_int("SESSION_MAX_AGE", 2_592_000)  # 30 дней
        self.session_cookie_name = env_str("SESSION_COOKIE_NAME", "admin_session") or "admin_session"
        self.session_samesite = (env_str("SESSION_SAMESITE", "lax") or "lax").lower()

        # Криптография
        self.fernet_key = require_env("FERNET_KEY")

        # reCAPTCHA
        self.recaptcha_enabled = env_bool("RECAPTCHA_ENABLED", True)
        self.recaptcha_site_key = env_str("RECAPTCHA_SITE_KEY", None)
        self.recaptcha_secret_key = env_str("RECAPTCHA_SECRET_KEY", None)

    def admin_path(self, *parts: str) -> str:
        """Строит абсолютный путь внутри админки с учётом базового префикса."""
        cleaned_parts: list[str] = []
        for part in parts:
            if part is None:
                continue
            stripped = str(part).strip("/")
            if stripped:
                cleaned_parts.append(stripped)

        if self.bot_base == "/":
            base_segment = ""
        else:
            base_segment = self.bot_base.lstrip("/")

        segments = [base_segment] if base_segment else []
        segments.extend(cleaned_parts)

        if not segments:
            return self.bot_base

        path = "/".join(segments)
        return path if path.startswith("/") else f"/{path}"


# Экспорт единого инстанса настроек
settings = Settings()

# Явный экспорт модуля
__all__ = [
    # settings
    "settings",
    "Settings",
    # env helpers
    "require_env",
    "env_str",
    "env_int",
    "env_float",
    "env_bool",
    "normalize_base_path",
    "build_mysql_url",
    # logging
    "LOG_FORMAT",
    "configure_logging",
    "resolve_log_level",
    "CronLoggerAdapter",
]
