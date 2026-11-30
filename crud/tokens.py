from collections.abc import Iterable

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from models import Token

# ------------------------------- READ -----------------------------------------


def get_all(db: Session) -> list[Token]:
    """Все токены, отсортированы по id."""
    return db.query(Token).order_by(Token.id).all()


def get_by_pubkey(db: Session, token_pubkey: str) -> Token | None:
    """Найти токен по token_pubkey."""
    return db.query(Token).filter(Token.token_pubkey == token_pubkey).first()


def get_by_id(db: Session, token_id: int) -> Token | None:
    """Найти токен по числовому PK."""
    return db.query(Token).filter(Token.id == token_id).first()


def get_by_symbol(db: Session, symbol: str) -> Token | None:
    """
    Найти токен по тикеру.
    Важно: сравнение точное, без приведения регистра.
    """
    return db.query(Token).filter(Token.symbol == symbol).first()


def get_many_by_symbols(db: Session, symbols: Iterable[str]) -> list[Token]:
    """
    Пакетный поиск по списку тикеров.
    Пустой вход → пустой список.
    """
    symbols = list(symbols)
    if not symbols:
        return []
    return db.query(Token).filter(Token.symbol.in_(symbols)).all()


# ------------------------------- CREATE ---------------------------------------


def create(
    db: Session,
    token_pubkey: str,
    symbol: str,
    *,
    token_decimal: int,
    logo_uri: str | None = None,
) -> Token:
    """
    Создать токен.
    Исключения:
      - ValueError('token_exists') — при нарушении уникальности (pubkey или symbol)
      - RuntimeError('db_error: ...') — любая иная ошибка БД
    """
    token = Token(
        token_pubkey=token_pubkey,
        symbol=symbol,
        token_decimal=token_decimal,
        logo_uri=logo_uri,
    )
    try:
        db.add(token)
        db.commit()
        db.refresh(token)
        return token
    except IntegrityError:
        db.rollback()
        # Конфликт уникальности по token_pubkey/symbol
        raise ValueError("token_exists") from None
    except SQLAlchemyError as e:
        db.rollback()
        raise RuntimeError(f"db_error: {e}") from e


# ------------------------------- DELETE ---------------------------------------


def delete(db: Session, token: Token) -> None:
    """
    Удалить токен.
    Исключения:
      - RuntimeError('db_error: ...') — ошибка БД
    """
    try:
        db.delete(token)
        db.commit()
    except SQLAlchemyError as e:
        db.rollback()
        raise RuntimeError(f"db_error: {e}") from e
