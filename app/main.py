"""Aplicación HTTP de Zapatería Phrenetic."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import router as api_router
from app.services.cache import close_catalog_cache
from app.services.events import close_event_publisher

from app.utils.exceptions import register_exception_handlers
from app.utils.logger import configure_logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger = configure_logging()
    logger.info("Aplicación iniciada")

    try:
        yield
    finally:
        close_catalog_cache()
        close_event_publisher()
        logger.info("Aplicación detenida")


app = FastAPI(
    title="Zapatería Phrenetic",
    description="API de catálogo, clientes, pedidos y existencias.",
    version="0.1.0",
    lifespan=lifespan,
)

register_exception_handlers(app)
app.include_router(api_router)


@app.get("/health", tags=["Sistema"])
def health_check() -> dict[str, str]:
    """Comprueba que la aplicación responde."""
    return {"status": "ok"}
