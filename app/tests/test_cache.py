from unittest.mock import Mock

import pytest
from pydantic import ValidationError
from redis.exceptions import ConnectionError, TimeoutError

from app.config.settings import CacheSettings
from app.services.cache import cache_is_available, create_redis_client


@pytest.fixture(autouse=True)
def cache_environment(monkeypatch):
    for key in CacheSettings.model_fields:
        monkeypatch.delenv(key, raising=False)


def test_cache_is_disabled_and_secrets_hidden_by_default():
    settings = CacheSettings(_env_file=None)
    assert settings.CACHE_ENABLED is False
    assert create_redis_client(settings) is None
    assert cache_is_available(None) is False
    assert "redis://" not in repr(settings)
    assert "redis://" not in settings.model_dump_json()


@pytest.mark.parametrize("field,value", [
    ("CACHE_TIMEOUT_SECONDS", 0), ("CACHE_TIMEOUT_SECONDS", 3),
    ("CACHE_TIMEOUT_SECONDS", float("inf")), ("CACHE_TIMEOUT_SECONDS", float("nan")),
    ("CACHE_TTL_SECONDS", 0), ("CACHE_TTL_SECONDS", 301),
    ("CACHE_REDIS_URL", "http://localhost:6379"),
    ("CACHE_REDIS_URL", "redis://localhost:70000/0"),
    ("CACHE_REDIS_URL", "redis://localhost/16"),
    ("CACHE_REDIS_URL", "redis://localhost/0?socket_timeout=60"),
    ("CACHE_REDIS_URL", "redis://localhost/0#fragment"),
    ("CACHE_REDIS_URL", "redis://"),
    ("CACHE_REDIS_URL", " redis://localhost/0"),
])
def test_cache_configuration_rejects_invalid_values(field, value):
    with pytest.raises(ValidationError):
        CacheSettings(_env_file=None, **{field: value})


@pytest.mark.parametrize("url", ["redis://localhost:6379/0", "redis://127.0.0.1:6379/00", "rediss://user:password@127.0.0.1:6379/0"])
def test_tests_cannot_share_development_target(url):
    with pytest.raises(ValidationError, match="destinos Redis distintos"):
        CacheSettings(_env_file=None, TEST_CACHE_REDIS_URL=url)


def test_url_validation_errors_do_not_expose_password():
    secret_url = "redis://user:clave-ficticia-no-publicar@localhost:70000/0"
    with pytest.raises(ValidationError) as error:
        CacheSettings(_env_file=None, CACHE_REDIS_URL=secret_url)
    assert secret_url not in str(error.value)
    assert "clave-ficticia-no-publicar" not in str(error.value)


@pytest.mark.parametrize("testing,port", [(False, 6379), (True, 6380)])
def test_clients_use_correct_target_short_timeouts_and_no_retries(testing, port):
    settings = CacheSettings(_env_file=None, CACHE_ENABLED=True)
    client = create_redis_client(settings, testing=testing)
    try:
        options = client.connection_pool.connection_kwargs
        assert options["host"] == "127.0.0.1"
        assert options["port"] == port
        assert options["socket_connect_timeout"] == 0.2
        assert options["socket_timeout"] == 0.2
        assert options["retry"].get_retries() == 0
        assert options["decode_responses"] is True
        assert client.connection_pool.max_connections == 16
    finally:
        client.close()


@pytest.mark.parametrize("error", [ConnectionError, TimeoutError])
def test_connection_failures_are_optional_and_do_not_log_credentials(caplog, error):
    client = Mock()
    client.ping.side_effect = error("redis://user:private-password@localhost")
    assert cache_is_available(client) is False
    assert "private-password" not in caplog.text
    assert "Caché Redis no disponible" in caplog.text


def test_available_cache():
    client = Mock()
    client.ping.return_value = True
    assert cache_is_available(client) is True


class MemoryRedis:
    """Doble mínimo con reloj controlado; no representa rendimiento de Redis real."""
    def __init__(self):
        self.values = {}
        self.now = 0
    def get(self, key):
        value, expires = self.values.get(key, (None, None))
        return None if expires is not None and expires <= self.now else value
    def set(self, key, value, nx=False, ex=None):
        if nx and self.get(key) is not None:
            return None
        self.values[key] = (value, None if ex is None else self.now + ex)
        return True
    def close(self):
        pass


def empty_page():
    from app.schemas.producto import ProductoPage
    return ProductoPage(items=[], total=0, limit=20, offset=0)


def cached_read(cache, load, **changes):
    parameters = dict(user_id=1, role="admin", filters={"limit": 20, "offset": 0})
    parameters.update(changes)
    return cache.get_or_load(load=load, **parameters)


def test_cache_hit_expiration_and_invalidation():
    from app.services.cache import CatalogCache
    redis = MemoryRedis()
    cache = CatalogCache(redis, 30, "test")
    load = Mock(side_effect=empty_page)
    cached_read(cache, load)
    cached_read(cache, load)
    assert load.call_count == 1
    redis.now = 31
    cached_read(cache, load)
    assert load.call_count == 2
    cache.invalidate()
    cached_read(cache, load)
    assert load.call_count == 3


@pytest.mark.parametrize("change", [
    {"user_id": 2}, {"role": "cliente"},
    {"filters": {"limit": 1, "offset": 0}},
    {"filters": {"limit": 20, "offset": 1}},
    {"filters": {"modelo": "CristianVarela"}}, {"filters": {"talla": "36"}},
    {"filters": {"color": "verde"}}, {"filters": {"activo": True}},
    {"filters": {"disponible": True}},
])
def test_cache_keys_separate_identity_role_and_filters(change):
    from app.services.cache import CatalogCache
    cache = CatalogCache(MemoryRedis(), 30, "test")
    load = Mock(side_effect=empty_page)
    cached_read(cache, load)
    cached_read(cache, load, **change)
    assert load.call_count == 2


def test_invalidation_during_load_cannot_publish_old_result():
    from app.services.cache import CatalogCache
    cache = CatalogCache(MemoryRedis(), 30, "test")
    def load_before_change():
        cache.invalidate()
        return empty_page()
    cached_read(cache, load_before_change)
    load = Mock(side_effect=empty_page)
    cached_read(cache, load)
    assert load.call_count == 1


def test_evicted_generation_does_not_resurrect_old_responses():
    from app.services.cache import CatalogCache
    redis = MemoryRedis()
    cache = CatalogCache(redis, 30, "test")
    load = Mock(side_effect=empty_page)
    cached_read(cache, load)
    del redis.values[cache.generation_key]
    cached_read(cache, load)
    assert load.call_count == 2


def test_corrupted_payload_falls_back_to_database():
    from app.services.cache import CatalogCache
    redis = MemoryRedis()
    cache = CatalogCache(redis, 30, "test")
    load = Mock(side_effect=empty_page)
    cached_read(cache, load)
    key = next(key for key in redis.values if key != cache.generation_key)
    redis.set(key, "not-json", ex=30)
    cached_read(cache, load)
    assert load.call_count == 2


def test_redis_read_failure_uses_database_and_recovers():
    from app.services.cache import CatalogCache
    redis = MemoryRedis()
    cache = CatalogCache(redis, 30, "test")
    load = Mock(side_effect=empty_page)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(redis, "get", Mock(side_effect=ConnectionError("private-url")))
        cached_read(cache, load)
    cached_read(cache, load)
    cached_read(cache, load)
    assert load.call_count == 2


def test_redis_write_failure_does_not_fail_valid_database_response():
    from app.services.cache import CatalogCache
    redis = MemoryRedis()
    cache = CatalogCache(redis, 30, "test")
    redis.set(cache.generation_key, "generation")
    redis.set = Mock(side_effect=TimeoutError("private-url"))
    assert cached_read(cache, empty_page) == empty_page()


def test_failed_invalidation_temporarily_bypasses_cache(monkeypatch):
    from app.services import cache as module
    redis = MemoryRedis()
    cache = module.CatalogCache(redis, 30, "test")
    load = Mock(side_effect=empty_page)
    clock = [100.0]
    monkeypatch.setattr(module, "monotonic", lambda: clock[0])
    cached_read(cache, load)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(redis, "set", Mock(side_effect=ConnectionError()))
        cache.invalidate()
    cached_read(cache, load)
    cached_read(cache, load)
    assert load.call_count == 3
    # El TTL vence también en el servidor al pasar este periodo.
    clock[0] = 131.0
    redis.now = 31
    cached_read(cache, load)
    cached_read(cache, load)
    assert load.call_count == 4


@pytest.fixture
def cached_api(client, monkeypatch):
    from app.main import app
    from app.services import cache as module, productos, variantes, pedidos
    import os
    from uuid import uuid4
    namespace = "phrenetic:test:" + uuid4().hex
    real = os.environ.get("PHRENETIC_TEST_REAL_REDIS") == "1"
    redis = MemoryRedis()
    if real:
        settings = CacheSettings(_env_file=None, CACHE_ENABLED=True,
            CACHE_REDIS_URL="redis://127.0.0.1:6379/0",
            TEST_CACHE_REDIS_URL="redis://127.0.0.1:6380/0")
        redis = create_redis_client(settings, testing=True)
        assert redis.connection_pool.connection_kwargs["port"] == 6380
        assert redis.ping()
    cache = module.CatalogCache(redis, 30, namespace)
    app.dependency_overrides[module.get_catalog_cache] = lambda: cache
    for service in (productos, variantes, pedidos):
        monkeypatch.setattr(service, "invalidate_catalog", cache.invalidate)
    try:
        yield cache
    finally:
        app.dependency_overrides.pop(module.get_catalog_cache, None)
        if real:
            # Solo claves de esta prueba UUID, nunca FLUSHDB ni datos de desarrollo.
            for key in redis.scan_iter(match=namespace + ":*"):
                redis.delete(key)
            redis.close()


@pytest.fixture
def cache_catalog(staff_client):
    product = staff_client.post("/productos", json={"nombre": "CristianVarela", "precio": "49.90"}).json()
    variant = staff_client.post("/variantes", json={"producto_id": product["id"], "talla": "36", "color": "verde", "stock": 5}).json()
    return product, variant


def test_cached_http_list_reduces_queries_and_preserves_authentication(staff_client, cached_api, cache_catalog, test_engine):
    from sqlalchemy import event
    statements = []
    def count(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)
    event.listen(test_engine, "before_cursor_execute", count)
    try:
        first = staff_client.get("/productos")
        misses = len(statements)
        statements.clear()
        second = staff_client.get("/productos")
        hits = len(statements)
        assert first.status_code == second.status_code == 200
        assert first.json() == second.json()
        assert misses == 4 and hits == 1
        # La caché no permite saltarse la identificación.
        staff_client.headers.pop("Authorization")
        assert staff_client.get("/productos").status_code == 401
    finally:
        event.remove(test_engine, "before_cursor_execute", count)


@pytest.mark.parametrize("operation", ["product_create", "price", "product_disable", "variant_create", "variant_disable", "restock", "adjust", "order", "cancel"])
def test_confirmed_changes_invalidate_http_catalog(staff_client, cached_api, cache_catalog, operation):
    product, variant = cache_catalog
    order = None
    if operation in {"order", "cancel"}:
        customer = staff_client.post("/clientes", json={"nombre": "Compra", "email": "cache@example.com"}).json()
        body = {"cliente_id": customer["id"], "lineas": [{"variante_id": variant["id"], "cantidad": 2}]}
        if operation == "cancel":
            order = staff_client.post("/pedidos", json=body).json()
    before = staff_client.get("/productos").json()
    generation = cached_api.client.get(cached_api.generation_key)
    if operation == "product_create":
        response = staff_client.post("/productos", json={"nombre": "MonicaOsmo", "precio": "39.90"})
    elif operation == "price":
        response = staff_client.put(f"/productos/{product['id']}", json={"nombre": "CristianVarela", "precio": "59.90"})
    elif operation == "product_disable":
        response = staff_client.delete(f"/productos/{product['id']}")
    elif operation == "variant_create":
        response = staff_client.post("/variantes", json={"producto_id": product["id"], "talla": "37", "color": "verde", "stock": 1})
    elif operation == "variant_disable":
        response = staff_client.delete(f"/variantes/{variant['id']}")
    elif operation in {"restock", "adjust"}:
        suffix = "reposiciones" if operation == "restock" else "ajustes"
        response = staff_client.post(f"/variantes/{variant['id']}/{suffix}", json={"cantidad": 1})
    elif operation == "order":
        response = staff_client.post("/pedidos", json=body)
    else:
        response = staff_client.post(f"/pedidos/{order['id']}/cancelar")
    assert response.status_code in {200, 201}
    assert cached_api.client.get(cached_api.generation_key) != generation
    after = staff_client.get("/productos").json()
    assert after != before


def test_rejected_stock_change_does_not_invalidate_cache(staff_client, cached_api, cache_catalog):
    _, variant = cache_catalog
    before = staff_client.get("/productos").json()
    generation = cached_api.client.get(cached_api.generation_key)
    assert staff_client.post(f"/variantes/{variant['id']}/ajustes", json={"cantidad": -100}).status_code == 409
    assert cached_api.client.get(cached_api.generation_key) == generation
    assert staff_client.get("/productos").json() == before


def test_cached_catalog_does_not_leak_staff_view_to_customers(staff_client, cached_api, cache_catalog, db_session, auth_runtime):
    from app.modelos import Usuario, Cliente
    from app.utils.tokens import create_access_token
    product, _ = cache_catalog
    staff_client.delete(f"/productos/{product['id']}")
    assert staff_client.get("/productos").json()["total"] == 1
    user = Usuario(nombre="Cliente", email="cliente.cache@example.com", password_hash="hash_ficticio", rol="cliente",
                   cliente=Cliente(nombre="Cliente", email="ficha.cache@example.com"))
    db_session.add(user)
    db_session.commit()
    headers = {"Authorization": "Bearer " + create_access_token(user.id, settings=auth_runtime[0])}
    for _ in range(2):
        assert staff_client.get("/productos", headers=headers).json()["total"] == 0
        assert staff_client.get("/productos?activo=false", headers=headers).status_code == 403
    user.activo = False
    db_session.commit()
    assert staff_client.get("/productos", headers=headers).status_code == 401


def test_shared_cache_invalidation_reaches_another_instance():
    from app.services.cache import CatalogCache
    redis = MemoryRedis()
    reader = CatalogCache(redis, 30, "shared-test")
    writer = CatalogCache(redis, 30, "shared-test")
    load = Mock(side_effect=empty_page)
    cached_read(reader, load)
    cached_read(reader, load)
    writer.invalidate()
    cached_read(reader, load)
    assert load.call_count == 2


def test_commit_failure_does_not_invalidate_catalog(monkeypatch):
    from app.services import productos
    from app.schemas.producto import ProductoCreate
    invalidate = Mock()
    monkeypatch.setattr(productos, "invalidate_catalog", invalidate)
    session = Mock()
    session.commit.side_effect = RuntimeError("commit rejected")
    with pytest.raises(RuntimeError, match="commit rejected"):
        productos.create_product(session, ProductoCreate(nombre="CristianVarela", precio="49.90"))
    invalidate.assert_not_called()


def test_redis_outage_does_not_break_http_catalog(staff_client, cached_api, cache_catalog, monkeypatch):
    monkeypatch.setattr(cached_api.client, "get", Mock(side_effect=ConnectionError()))
    response = staff_client.get("/productos")
    assert response.status_code == 200
    assert response.json()["total"] == 1


def test_real_redis_expiration_and_shared_invalidation(cached_api):
    import os
    import time
    from app.services.cache import CatalogCache
    if os.environ.get("PHRENETIC_TEST_REAL_REDIS") != "1":
        pytest.skip("Activar PHRENETIC_TEST_REAL_REDIS=1 para probar Redis exclusivo real")
    cached_api.ttl = 1
    load = Mock(side_effect=empty_page)
    cached_read(cached_api, load)
    cached_read(cached_api, load)
    assert load.call_count == 1
    time.sleep(1.1)
    cached_read(cached_api, load)
    assert load.call_count == 2
    writer = CatalogCache(cached_api.client, 1, cached_api.namespace.removesuffix(":catalog:v1"))
    writer.invalidate()
    cached_read(cached_api, load)
    assert load.call_count == 3
