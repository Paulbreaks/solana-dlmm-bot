import logging
import secrets

import requests
from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from config import settings
from constants.roles import ADMIN_ROLES
from crud import users as crud_users
from database import get_db
from utils.messages import resolve_error_message, resolve_success_message
from utils.templates import templates

router = APIRouter()
logger = logging.getLogger(__name__)


def _recaptcha_enabled() -> bool:
    """Проверяем, включена ли reCAPTCHA в настройках."""
    return bool(settings.recaptcha_enabled and settings.recaptcha_site_key and settings.recaptcha_secret_key)


def _verify_recaptcha(token: str | None, remote_ip: str | None) -> bool:
    """Валидируем токен reCAPTCHA через Google API."""
    if not _recaptcha_enabled():
        return True
    if not token:
        return False
    payload = {
        "secret": settings.recaptcha_secret_key,
        "response": token,
    }
    if remote_ip:
        payload["remoteip"] = remote_ip
    try:
        response = requests.post("https://www.google.com/recaptcha/api/siteverify", data=payload, timeout=5)
        if response.status_code != 200:
            logger.warning("recaptcha verify failed with status %s", response.status_code)
            return False
        data = response.json()
        return bool(data.get("success"))
    except Exception as exc:  # noqa: BLE001
        logger.warning("recaptcha verify error: %s", exc)
        return False


@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request):
    """Показать форму авторизации с подсказками по ключам ?error/?success."""
    error_key = request.query_params.get("error")
    success_key = request.query_params.get("success")
    return templates.TemplateResponse(
        "admin/auth/login.html",
        {
            "request": request,
            "error": resolve_error_message(error_key) if error_key else None,
            "success": resolve_success_message(success_key) if success_key else None,
            "recaptcha_site_key": settings.recaptcha_site_key,
        },
    )


@router.post("/login")
def admin_login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    recaptcha_token: str | None = Form(None, alias="g-recaptcha-response"),
    db: Session = Depends(get_db),
):
    """Принять данные формы, проверить учётную запись и запомнить user_ulid в сессии."""
    remote_ip = request.client.host if request.client else None
    if not _verify_recaptcha(recaptcha_token, remote_ip):
        return RedirectResponse(
            settings.admin_path("login") + "?error=login_captcha_failed",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    admin = crud_users.authenticate_user(db, email, password)
    if not admin or admin.status != "active" or admin.power not in ADMIN_ROLES:
        return RedirectResponse(
            settings.admin_path("login") + "?error=login_invalid_credentials",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    request.session.clear()
    request.session["user_ulid"] = admin.user_ulid
    request.session["csrf_token"] = secrets.token_urlsafe(32)

    return RedirectResponse(
        settings.admin_path("dashboard") + "?success=login_welcome",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/logout")
def logout(request: Request):
    """Очистить сессию и вернуть пользователя на форму входа."""
    request.session.clear()
    return RedirectResponse(
        url=settings.admin_path("login") + "?success=logout",
        status_code=status.HTTP_302_FOUND,
    )
