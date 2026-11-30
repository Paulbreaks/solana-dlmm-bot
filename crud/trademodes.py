from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import TradeMode

_MODE_CHOICES: tuple[str, ...] = tuple(f"mode{i}" for i in range(1, 9))


def _normalize_description(value: str | None) -> str:
    """Очистить описание режима."""
    text = (value or "").strip()
    if not text:
        return ""
    return text


def get_all(db: Session) -> list[TradeMode]:
    """Получить все торговые режимы."""
    return db.query(TradeMode).order_by(TradeMode.id).all()


def get_by_id(db: Session, mode_id: int) -> TradeMode | None:
    """Найти режим по идентификатору."""
    return db.query(TradeMode).filter(TradeMode.id == mode_id).first()


def get_by_name(db: Session, name: str) -> TradeMode | None:
    """Найти режим по имени (modeN)."""
    value = (name or "").strip()
    if not value:
        return None
    return db.query(TradeMode).filter(TradeMode.mode == value).first()


def next_available_mode(db: Session) -> str | None:
    """Найти ближайший свободный режим modeN."""
    existing = {item.mode for item in db.query(TradeMode.mode).all()}
    for name in _MODE_CHOICES:
        if name not in existing:
            return name
    return None


def create(db: Session, *, mode: str | None = None, **fields) -> TradeMode:
    """Создать новый торговый режим."""
    target_mode = (mode or "").strip() or next_available_mode(db)
    if not target_mode:
        raise ValueError("no_free_mode")
    if target_mode not in _MODE_CHOICES:
        raise ValueError("invalid_mode")
    if get_by_name(db, target_mode):
        raise ValueError("mode_exists")

    record = TradeMode(mode=target_mode, **fields)
    record.mode_description = _normalize_description(fields.get("mode_description"))
    db.add(record)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise RuntimeError("db_error") from exc
    db.refresh(record)
    return record


def update(db: Session, instance: TradeMode, *, data: dict[str, object]) -> TradeMode:
    """Обновить переданные поля торгового режима."""
    for key, value in data.items():
        if key == "mode":
            continue
        if key == "mode_description":
            instance.mode_description = _normalize_description(str(value))
            continue
        if hasattr(instance, key):
            setattr(instance, key, value)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise RuntimeError("db_error") from exc
    db.refresh(instance)
    return instance


def delete(db: Session, instance: TradeMode) -> None:
    """Удалить торговый режим."""
    db.delete(instance)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise RuntimeError("db_error") from exc


__all__ = [
    "get_all",
    "get_by_id",
    "get_by_name",
    "next_available_mode",
    "create",
    "update",
    "delete",
]
