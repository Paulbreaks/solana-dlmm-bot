from __future__ import annotations

from passlib.hash import bcrypt
from sqlalchemy import desc, func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from constants.roles import ADMIN_ROLES, ALL_ROLES, POWER_ADMIN_ROLES, SUPER_ADMIN_ROLE
from models import User
from utils.helpers import generate_ulid
from utils.parse_utils import normalize_email

_UNSET = object()


# ------------------------------- READ ---------------------------------------


def get_user_by_ulid(db: Session, user_ulid: str) -> User | None:
    """Найти пользователя по ULID."""
    return db.query(User).filter(User.user_ulid == user_ulid).first()


def get_user_by_id(db: Session, user_id: int) -> User | None:
    """Найти пользователя по числовому id."""
    return db.query(User).filter(User.id == user_id).first()


def get_user_by_email(db: Session, email: str) -> User | None:
    """Найти пользователя по email."""
    return db.query(User).filter(User.email == normalize_email(email)).first()


def get_all_users(db: Session) -> list[User]:
    """Список всех пользователей (новые сверху)."""
    return db.query(User).order_by(desc(User.id)).all()


# --------------------------- AUTHENTICATION ----------------------------------


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    """
    Аутентификация по email+паролю.
    Разрешены только роли из ADMIN_ROLES.
    """
    user = get_user_by_email(db, email)
    if not user:
        return None
    if user.power not in ADMIN_ROLES:
        return None
    if not bcrypt.verify(password, user.password_hash):
        return None

    user.updated_at = func.now()
    db.commit()
    db.refresh(user)
    return user


# ------------------------------- CREATE --------------------------------------


def create_user(
    db: Session,
    *,
    actor: User,
    name: str | None,
    email: str,
    raw_password: str,
    power: str,
) -> User:
    """
    Создать пользователя.
    Создавать может только POWER_ADMIN_ROLES.
    """
    if actor.power not in POWER_ADMIN_ROLES:
        raise ValueError("forbidden")

    role = (power or "").strip()
    if role not in ALL_ROLES:
        raise ValueError("invalid_role")

    if not isinstance(raw_password, str) or len(raw_password) < 8:
        raise ValueError("invalid_password")

    if role == SUPER_ADMIN_ROLE:
        existing_super = (
            db.query(User)
            .filter(User.power == SUPER_ADMIN_ROLE)
            .first()
        )
        if existing_super:
            raise ValueError("super_admin_exists")

    email_norm = normalize_email(email)
    if get_user_by_email(db, email_norm):
        raise ValueError("email_exists")

    try:
        user = User(
            user_ulid=generate_ulid(),
            name=name or None,
            email=email_norm,
            password_hash=bcrypt.hash(raw_password),
            power=role,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
    except IntegrityError:
        db.rollback()
        raise ValueError("email_exists") from None
    except SQLAlchemyError as exc:
        db.rollback()
        raise RuntimeError(f"db_error: {exc}") from exc


# ------------------------------- UPDATE --------------------------------------


def update_user(
    db: Session,
    *,
    actor: User,
    user_id: int,
    name: object = _UNSET,
    raw_password: object = _UNSET,
    power: object = _UNSET,
) -> User:
    """
    Обновить данные пользователя.
    Пользователь может менять только своё имя/пароль.
    POWER_ADMIN_ROLES могут редактировать любые поля (кроме супер-админа).
    SUPER_ADMIN_ROLE недоступен для изменения другими.
    """
    target = get_user_by_id(db, user_id)
    if not target:
        raise ValueError("not_found")

    is_self = actor.id == target.id
    actor_is_power_admin = actor.power in POWER_ADMIN_ROLES

    if target.power == SUPER_ADMIN_ROLE and not is_self:
        raise ValueError("forbidden_super_admin")

    changed = False

    if name is not _UNSET:
        if not is_self and not actor_is_power_admin:
            raise ValueError("forbidden")
        if name is not None and not isinstance(name, str):
            raise ValueError("invalid_name")
        target.name = name or None
        changed = True

    if raw_password is not _UNSET:
        if not is_self and not actor_is_power_admin:
            raise ValueError("forbidden")
        if not isinstance(raw_password, str) or len(raw_password) < 8:
            raise ValueError("invalid_password")
        target.password_hash = bcrypt.hash(raw_password)
        changed = True

    if power is not _UNSET:
        if not actor_is_power_admin:
            raise ValueError("forbidden")
        if not isinstance(power, str) or power not in ALL_ROLES:
            raise ValueError("invalid_role")
        if target.power == SUPER_ADMIN_ROLE and power != SUPER_ADMIN_ROLE:
            raise ValueError("super_admin_locked")
        if power == SUPER_ADMIN_ROLE and target.power != SUPER_ADMIN_ROLE:
            existing_super = (
                db.query(User)
                .filter(User.power == SUPER_ADMIN_ROLE, User.id != target.id)
                .first()
            )
            if existing_super:
                raise ValueError("super_admin_exists")
        target.power = power
        changed = True

    if not changed:
        return target

    db.commit()
    db.refresh(target)
    return target


# ------------------------------- DELETE --------------------------------------


def delete_user(
    db: Session,
    *,
    actor: User,
    user_id: int,
) -> None:
    """
    Удалить пользователя.
    Разрешено только POWER_ADMIN_ROLES.
    Супер-админа может удалить только он сам.
    """
    if actor.power not in POWER_ADMIN_ROLES:
        raise ValueError("forbidden")

    target = get_user_by_id(db, user_id)
    if not target:
        raise ValueError("not_found")

    is_self = actor.id == target.id
    if target.power == SUPER_ADMIN_ROLE and not is_self:
        raise ValueError("forbidden_super_admin")

    db.delete(target)
    db.commit()
