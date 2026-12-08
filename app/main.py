"""Aplicación HTTP de PhreneticShoes."""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router as api_router
from app.services.cache import close_catalog_cache
from app.services.events import close_event_publisher

from app.utils.exceptions import register_exception_handlers
from app.utils.logger import configure_logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger = configure_logging()
    logger.info("Aplicación iniciada")
    from app.config.settings import CleanupSettings
    from app.db.session import get_session_factory
    from app.services.temporary_accounts import cleanup_loop
    cleanup_settings=CleanupSettings()
    cleanup_stop=asyncio.Event()
    cleanup_task=(asyncio.create_task(cleanup_loop(cleanup_stop,cleanup_settings,lambda: get_session_factory()()))
                  if cleanup_settings.CLEANUP_ENABLED else None)

    try:
        yield
    finally:
        cleanup_stop.set()
        if cleanup_task is not None:
            await cleanup_task
        close_catalog_cache()
        close_event_publisher()
        logger.info("Aplicación detenida")


app = FastAPI(
    title="PhreneticShoes",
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


@app.middleware("http")
async def frontend_headers(request, call_next):
    response = await call_next(request)
    if request.url.path == "/app" or request.url.path.startswith("/app/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
    return response


@app.get("/", include_in_schema=False)
def frontend_entry():
    return RedirectResponse("/app/")


app.mount("/app", StaticFiles(directory=Path(__file__).resolve().parents[1] / "frontend", html=True), name="frontend")
