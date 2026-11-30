"""Readiness local del contenedor: HTTP, esquema PostgreSQL y Redis."""
import urllib.request
from sqlalchemy import text
from app.container_entrypoint import load_secrets


def main() -> int:
    try:
        load_secrets()
        from app.db.session import get_engine
        from app.services.cache import create_redis_client
        from app.config.settings import CacheSettings
        with urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=2) as response:
            if response.status != 200:
                return 1
        with get_engine().connect() as connection:
            connection.execute(text("SELECT proximo_intento,reserva_token FROM notificaciones LIMIT 0"))
            connection.execute(text("SELECT fecha_expiracion FROM usuarios LIMIT 0"))
            connection.execute(text("SELECT codigo_hash,vence,intentos,usado FROM desafios_mfa LIMIT 0"))
        redis = create_redis_client(CacheSettings())
        try:
            if not redis.ping():
                return 1
        finally:
            redis.close()
        return 0
    except Exception:
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
