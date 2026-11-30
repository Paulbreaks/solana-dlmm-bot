from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from models import Setting

# ------------------------------- READ -----------------------------------------


def get_all_settings(db: Session) -> list[Setting]:
    """
    Вернуть все параметры, отсортированные по ключу.
    """
    try:
        return db.query(Setting).order_by(Setting.param_key).all()
    except SQLAlchemyError as e:
        raise RuntimeError(f"Ошибка получения всех settings: {e}") from e


def get_setting_by_key(db: Session, key: str) -> str | None:
    """
    Вернуть значение param_value для заданного param_key.
    Если ключ не найден — None.
    """
    try:
        norm_key = (key or "").strip()
        setting = db.query(Setting).filter(Setting.param_key == norm_key).first()
        return setting.param_value if setting else None
    except SQLAlchemyError as e:
        raise RuntimeError(f"Ошибка получения settings: {e}") from e


# ------------------------------- UPDATE ---------------------------------------


def update_setting(db: Session, key: str, value: str) -> None:
    """
    Обновить param_value по заданному param_key.
    Исключения:
      - ValueError('Параметр ... не найден ...') — если ключ отсутствует.
      - RuntimeError('Ошибка обновления settings: ...') — при ошибке БД.
    """
    try:
        norm_key = (key or "").strip()
        setting = db.query(Setting).filter(Setting.param_key == norm_key).first()
        if not setting:
            raise ValueError(f"Параметр '{norm_key}' не найден в таблице settings.")

        setting.param_value = value
        setting.updated_at = func.current_timestamp()

        db.commit()
    except ValueError:
        raise
    except SQLAlchemyError as e:
        db.rollback()
        raise RuntimeError(f"Ошибка обновления settings: {e}") from e
