# Настройка cookie-сессий в одном месте.
import os

from starlette.middleware.sessions import SessionMiddleware


def _to_bool(v: str, default: bool) -> bool:
    if v is None:
        return default
    return v.lower() in ("1", "true", "yes", "on")


def setup_sessions(app) -> None:
    secret = os.getenv("SECRET_KEY")
    if not secret:
        raise RuntimeError("SECRET_KEY не задан")

    app.add_middleware(
        SessionMiddleware,
        secret_key=secret,
        session_cookie=os.getenv("SESSION_COOKIE_NAME", "user_session"),
        max_age=int(os.getenv("SESSION_MAX_AGE", "43200")),
        same_site=os.getenv("SESSION_SAMESITE", "lax"),
        https_only=_to_bool(os.getenv("SESSION_SECURE", "true"), True),
    )
