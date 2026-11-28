"""Caché opcional del catálogo; PostgreSQL sigue siendo la fuente de verdad."""

import logging
import hashlib
import json
from functools import lru_cache
from time import monotonic
from uuid import uuid4

from pydantic import ValidationError
from app.schemas.producto import ProductoPage

from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from app.config.settings import CacheSettings

logger = logging.getLogger("phrenetic")


def create_redis_client(settings: CacheSettings, *, testing: bool = False) -> Redis | None:
    """El llamador es propietario del cliente y debe cerrarlo al terminar.

    Crear el cliente no abre conexiones. No cambiar opciones con parámetros
    de URL: CacheSettings los rechaza para conservar los tiempos de espera.
    """
    if not settings.CACHE_ENABLED:
        return None
    url = settings.TEST_CACHE_REDIS_URL if testing else settings.CACHE_REDIS_URL
    return Redis.from_url(
        url.get_secret_value(), decode_responses=True,
        socket_connect_timeout=settings.CACHE_TIMEOUT_SECONDS,
        socket_timeout=settings.CACHE_TIMEOUT_SECONDS,
        retry=Retry(NoBackoff(), 0), retry_on_timeout=False,
        max_connections=16, protocol=2,
    )


def cache_is_available(client: Redis | None) -> bool:
    """Sonda explícita; un fallo no expone la URL ni interrumpe la aplicación."""
    if client is None:
        return False
    try:
        return bool(client.ping())
    except RedisError:
        logger.warning("Caché Redis no disponible")
        return False


class CatalogCache:
    """Solo respuestas del listado; generaciones separan lecturas de invalidaciones."""

    def __init__(self, client: Redis | None, ttl: int, namespace: str):
        self.client = client
        self.ttl = ttl
        self.namespace = namespace + ":catalog:v1"
        self._bypass_until = 0.0

    @property
    def generation_key(self) -> str:
        return self.namespace + ":generation"

    def _generation(self) -> str | None:
        generation = self.client.get(self.generation_key)
        if generation is None:
            # Si Redis reinicia o expulsa esta clave, no reutilizar generaciones antiguas.
            self.client.set(self.generation_key, uuid4().hex, nx=True)
            generation = self.client.get(self.generation_key)
        return generation

    def get_or_load(self, *, user_id: int, role: str, filters: dict, load) -> ProductoPage:
        if self.client is None or monotonic() < self._bypass_until:
            return load()
        generation = key = None
        try:
            generation = self._generation()
            if generation is not None:
                parameters = json.dumps(
                    {"user_id": user_id, "role": role, "filters": filters},
                    sort_keys=True, ensure_ascii=True, separators=(",", ":"),
                )
                digest = hashlib.sha256(parameters.encode()).hexdigest()
                key = f"{self.namespace}:{generation}:{digest}"
                raw = self.client.get(key)
                if raw is not None:
                    try:
                        page = ProductoPage.model_validate_json(raw)
                    except (ValidationError, ValueError, TypeError):
                        logger.warning("Respuesta de caché inválida; se consulta PostgreSQL")
                    else:
                        if self.client.get(self.generation_key) == generation:
                            return page
        except RedisError:
            logger.warning("Caché Redis no disponible; se consulta PostgreSQL")
            key = None
        page = load()
        if key is not None:
            try:
                if self.client.get(self.generation_key) == generation:
                    self.client.set(key, page.model_dump_json(), ex=self.ttl)
            except RedisError:
                logger.warning("No se pudo guardar la respuesta en caché")
        return page

    def invalidate(self) -> None:
        if self.client is None:
            return
        try:
            self.client.set(self.generation_key, uuid4().hex)
            self._bypass_until = 0.0
        except RedisError:
            # El commit ya ocurrió: no convertirlo en un error que invite a repetir compra.
            self._bypass_until = monotonic() + self.ttl
            logger.warning("No se pudo invalidar caché; este proceso consulta PostgreSQL temporalmente")

    def close(self) -> None:
        if self.client is not None:
            self.client.close()


@lru_cache(maxsize=1)
def get_catalog_cache() -> CatalogCache:
    settings = CacheSettings()
    return CatalogCache(create_redis_client(settings), settings.CACHE_TTL_SECONDS, settings.CACHE_NAMESPACE)


def close_catalog_cache() -> None:
    if get_catalog_cache.cache_info().currsize:
        get_catalog_cache().close()
    get_catalog_cache.cache_clear()


def invalidate_catalog() -> None:
    """Llamar exclusivamente después de confirmar una mutación del catálogo/stock."""
    get_catalog_cache().invalidate()
