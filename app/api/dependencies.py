"""Dependencias que utilizarán las rutas de FastAPI."""

from collections.abc import Iterator

from sqlalchemy.orm import Session

from app.db.session import get_session_factory


def get_db() -> Iterator[Session]:
    """Entrega una sesión, revierte errores y libera sus recursos al terminar."""
    session = get_session_factory()()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
