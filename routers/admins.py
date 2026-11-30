from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from passlib.hash import bcrypt
from sqlalchemy.orm import Session

from constants.roles import ADMIN_ROLES, POWER_ADMIN_ROLES
from crud import users as crud_users
from database import get_db
from schemas.admins import AdminCreate, AdminPasswordUpdate, AdminRead, AdminUpdate
from utils.auth import get_current_user, require_power

router = APIRouter(prefix="/admins", tags=["admins"])

_UNSET = object()
_POWER_ROLES = tuple(sorted(POWER_ADMIN_ROLES))


def _serialize_admins(users: list) -> list[AdminRead]:
    """Возвращает список только административных пользователей."""
    return [AdminRead.model_validate(user) for user in users if user.power in ADMIN_ROLES]


# ---------------------------------------------------------------------------
# JSON API
# ---------------------------------------------------------------------------


@router.get("", response_model=list[AdminRead])
def list_admins(
    db: Session = Depends(get_db),
    _: object = Depends(require_power(*_POWER_ROLES)),
) -> list[AdminRead]:
    """Полный список администраторов."""
    return _serialize_admins(crud_users.get_all_users(db))


@router.get("/me", response_model=AdminRead)
def read_current_admin(admin=Depends(get_current_user)) -> AdminRead:
    """Данные текущего авторизованного администратора."""
    return AdminRead.model_validate(admin)


@router.get("/{admin_id}", response_model=AdminRead)
def read_admin(
    admin_id: int,
    db: Session = Depends(get_db),
    _: object = Depends(require_power(*_POWER_ROLES)),
) -> AdminRead:
    user = crud_users.get_user_by_id(db, admin_id)
    if not user or user.power not in ADMIN_ROLES:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="admin_not_found")
    return AdminRead.model_validate(user)


@router.post("", response_model=AdminRead, status_code=status.HTTP_201_CREATED)
def create_admin_endpoint(
    payload: AdminCreate,
    db: Session = Depends(get_db),
    actor=Depends(require_power(*_POWER_ROLES)),
) -> AdminRead:
    """Создать администратора."""
    try:
        user = crud_users.create_user(
            db,
            actor=actor,
            name=payload.name,
            email=payload.email,
            raw_password=payload.password,
            power=payload.power,
        )
    except ValueError as exc:
        code = str(exc)
        if code == "email_exists":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="email_exists") from exc
        if code == "invalid_role":
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="invalid_role") from exc
        if code == "forbidden":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="no_permission") from exc
        if code == "invalid_password":
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="invalid_password") from exc
        if code == "super_admin_exists":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="super_admin_exists") from exc
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="create_failed") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="server_error") from exc
    return AdminRead.model_validate(user)


@router.patch("/{admin_id}", response_model=AdminRead)
def update_admin_endpoint(
    admin_id: int,
    payload: AdminUpdate,
    db: Session = Depends(get_db),
    actor=Depends(get_current_user),
) -> AdminRead:
    """Обновить профиль администратора."""
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        user = crud_users.get_user_by_id(db, admin_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="admin_not_found")
        return AdminRead.model_validate(user)

    try:
        user = crud_users.update_user(
            db,
            actor=actor,
            user_id=admin_id,
            name=updates.get("name", _UNSET),
            power=updates.get("power", _UNSET),
        )
    except ValueError as exc:
        code = str(exc)
        if code == "not_found":
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="admin_not_found") from exc
        if code == "forbidden":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="no_permission") from exc
        if code == "forbidden_super_admin":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden_super_admin") from exc
        if code == "invalid_name":
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="invalid_input") from exc
        if code == "invalid_role":
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="invalid_role") from exc
        if code == "super_admin_locked":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="super_admin_locked") from exc
        if code == "super_admin_exists":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="super_admin_exists") from exc
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="update_failed") from exc
    return AdminRead.model_validate(user)


@router.post("/{admin_id}/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password_endpoint(
    admin_id: int,
    payload: AdminPasswordUpdate,
    db: Session = Depends(get_db),
    actor=Depends(get_current_user),
) -> None:
    """Сменить пароль администратора."""
    target = crud_users.get_user_by_id(db, admin_id)
    if not target or target.power not in ADMIN_ROLES:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="admin_not_found")

    is_self = actor.id == target.id
    if is_self:
        if not payload.current_password:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="current_password_required",
            )
        if not bcrypt.verify(payload.current_password, target.password_hash):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="invalid_current_password",
            )

    try:
        crud_users.update_user(
            db,
            actor=actor,
            user_id=admin_id,
            raw_password=payload.password,
        )
    except ValueError as exc:
        code = str(exc)
        if code == "not_found":
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="admin_not_found") from exc
        if code == "forbidden":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="no_permission") from exc
        if code == "forbidden_super_admin":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden_super_admin") from exc
        if code == "invalid_password":
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="invalid_password") from exc
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="update_failed") from exc


@router.delete("/{admin_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_admin_endpoint(
    admin_id: int,
    db: Session = Depends(get_db),
    actor=Depends(require_power(*_POWER_ROLES)),
) -> None:
    """Удалить администратора."""
    try:
        crud_users.delete_user(db, actor=actor, user_id=admin_id)
    except ValueError as exc:
        code = str(exc)
        if code == "not_found":
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="admin_not_found") from exc
        if code == "forbidden":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="no_permission") from exc
        if code == "forbidden_super_admin":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden_super_admin") from exc
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="delete_failed") from exc
