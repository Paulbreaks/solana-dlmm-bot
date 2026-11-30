from __future__ import annotations

import secrets

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from crud import users as crud_users
from database import get_db


def get_current_user(request: Request, db: Session = Depends(get_db)):
    """Вернуть текущего пользователя по user_ulid из cookie-сессии."""
    user_ulid = request.session.get("user_ulid")
    if not user_ulid:
        raise HTTPException(status_code=401, detail="Не авторизован")

    user = crud_users.get_user_by_ulid(db, user_ulid)
    if not user:
        raise HTTPException(status_code=401, detail="Пользователь не найден")

    request.session.setdefault("csrf_token", secrets.token_urlsafe(32))

    return user


def require_power(*allowed: str):
    """Проверить, что роль пользователя входит в допустимое множество."""

    def _dep(user=Depends(get_current_user)):
        if not allowed:
            return user
        if getattr(user, "power", None) not in allowed:
            raise HTTPException(status_code=403, detail="no_permission")
        return user

    return _dep
