import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.config.settings import Settings
from app.db.testing import get_test_database_url, verify_test_connection
from app.main import app


@pytest.fixture(scope="session")
def test_engine():
    engine = create_engine(
        get_test_database_url(Settings()),
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 5},
    )
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_session(test_engine):
    with test_engine.connect() as connection:
        with connection.begin() as transaction:
            verify_test_connection(connection)
            session = Session(
                bind=connection,
                join_transaction_mode="create_savepoint",
                autoflush=False,
                expire_on_commit=False,
            )
            try:
                yield session
            finally:
                session.close()
                transaction.rollback()


@pytest.fixture
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        except Exception:
            db_session.rollback()
            raise

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous


@pytest.fixture
def auth_runtime():
    from app.api.dependencies import get_jwt_settings, get_login_limiter
    from app.config.settings import JWTSettings
    from app.utils.rate_limit import LoginRateLimiter

    settings = JWTSettings(
        _env_file=None,
        JWT_SECRET_KEY="clave-ficticia-de-integracion-sin-uso-real-" + "x" * 32,
        JWT_ACCESS_TOKEN_MINUTES=30,
    )
    limiter = LoginRateLimiter()
    previous = {key: app.dependency_overrides.get(key) for key in (get_jwt_settings, get_login_limiter)}
    app.dependency_overrides[get_jwt_settings] = lambda: settings
    app.dependency_overrides[get_login_limiter] = lambda: limiter
    try:
        yield settings, limiter
    finally:
        for key, value in previous.items():
            if value is None:
                app.dependency_overrides.pop(key, None)
            else:
                app.dependency_overrides[key] = value


@pytest.fixture
def staff_client(client, db_session, auth_runtime):
    """Cliente HTTP autenticado para probar reglas comerciales internas."""
    from app.modelos import Usuario
    from app.utils.tokens import create_access_token

    user = Usuario(nombre="Personal de pruebas", email="personal.pruebas@example.com",
                   password_hash="hash_ficticio_no_utilizable", rol="admin")
    db_session.add(user)
    db_session.commit()
    previous = client.headers.get("Authorization")
    client.headers["Authorization"] = "Bearer " + create_access_token(user.id, settings=auth_runtime[0])
    try:
        yield client
    finally:
        if previous is None:
            client.headers.pop("Authorization", None)
        else:
            client.headers["Authorization"] = previous


@pytest.fixture(autouse=True)
def isolated_catalog_cache(monkeypatch):
    from app.services.cache import close_catalog_cache
    close_catalog_cache()
    monkeypatch.setenv("CACHE_ENABLED", "false")
    yield
    close_catalog_cache()


@pytest.fixture(autouse=True)
def isolated_event_publisher(monkeypatch):
    from app.services.events import close_event_publisher
    close_event_publisher()
    monkeypatch.setenv("WS_ENABLED", "false")
    yield
    close_event_publisher()


@pytest.fixture(autouse=True)
def isolated_notifications(monkeypatch):
    # Ninguna prueba general puede activar correos por la configuración local.
    monkeypatch.setenv("NOTIFICATIONS_ENABLED", "false")
    monkeypatch.setenv("RESEND_API_KEY", "")
    monkeypatch.setenv("NOTIFICATIONS_TEST_TO", "")


@pytest.fixture(autouse=True)
def isolated_mfa(monkeypatch):
    monkeypatch.setenv("MFA_REQUIRED","false")
    monkeypatch.setenv("MFA_EMAIL_TRANSPORT","smtp")
    monkeypatch.setenv("MFA_GMAIL_CLIENT_ID","")
    monkeypatch.setenv("MFA_GMAIL_CLIENT_SECRET","")
    monkeypatch.setenv("MFA_GMAIL_REFRESH_TOKEN","")
    monkeypatch.setenv("MFA_SMTP_USER","")
    monkeypatch.setenv("MFA_SMTP_PASSWORD","")


@pytest.fixture(autouse=True)
def isolated_temporary_cleanup(monkeypatch):
    # La limpieza real se ensaya explícitamente, nunca sobre la configuración local.
    monkeypatch.setenv('CLEANUP_ENABLED','false')
