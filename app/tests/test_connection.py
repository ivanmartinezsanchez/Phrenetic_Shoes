from unittest.mock import Mock

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import URL

from app.api import dependencies
from app.db import session as database
from app.config.settings import Settings


def test_engine_uses_environment_configuration(monkeypatch):
    settings = Settings(
        _env_file=None,
        DB_HOST="localhost",
        DB_PORT=5432,
        DB_NAME="phrenetic_test",
        DB_USER="usuario_prueba",
        DB_PASSWORD="ficticia@con/simbolos",
    )
    monkeypatch.setattr(database, "Settings", lambda: settings)
    engine_factory = Mock()
    monkeypatch.setattr(database, "create_engine", engine_factory)
    database.get_engine.cache_clear()
    try:
        assert database.get_engine() is database.get_engine()
        engine_factory.assert_called_once()
        url = engine_factory.call_args.args[0]
        assert isinstance(url, URL)
        assert url.drivername == "postgresql+psycopg"
        assert url.database == "phrenetic_test"
        assert url.password == "ficticia@con/simbolos"
        assert settings.DB_PASSWORD.get_secret_value() not in str(url)
    finally:
        database.get_engine.cache_clear()


@pytest.mark.parametrize("fails", [False, True])
def test_request_gets_session_and_releases_it(monkeypatch, fails):
    session = Mock()
    factory = Mock(return_value=session)
    monkeypatch.setattr(dependencies, "get_session_factory", lambda: factory)
    application = FastAPI()

    @application.get("/session")
    def use_session(db=Depends(dependencies.get_db)):
        assert db is session
        if fails:
            raise RuntimeError("Error de prueba")
        return {"ok": True}

    with TestClient(application, raise_server_exceptions=False) as client:
        response = client.get("/session")

    assert response.status_code == (500 if fails else 200)
    factory.assert_called_once_with()
    session.close.assert_called_once_with()
    session.commit.assert_not_called()
    if fails:
        session.rollback.assert_called_once_with()
    else:
        session.rollback.assert_not_called()
