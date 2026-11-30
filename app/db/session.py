"""Motor PostgreSQL y fábrica de sesiones compartidos por la aplicación."""

from functools import lru_cache

from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config.settings import Settings


def build_database_url(settings: Settings, database_name: str) -> URL:
    return URL.create(
        drivername="postgresql+psycopg",
        username=settings.DB_USER,
        password=settings.DB_PASSWORD.get_secret_value(),
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        database=database_name,
        query={"sslmode": settings.DB_SSLMODE, **({"sslrootcert": settings.DB_SSLROOTCERT} if settings.DB_SSLROOTCERT else {})},
    )


@lru_cache
def get_engine() -> Engine:
    settings = Settings()
    return create_engine(
        build_database_url(settings, settings.DB_NAME),
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 5},
    )


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        expire_on_commit=False,
    )
