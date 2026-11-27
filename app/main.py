"""Aplicación HTTP de Zapatería Phrenetic."""

from fastapi import FastAPI

from app.utils.exceptions import register_exception_handlers


app = FastAPI(
    title="Zapatería Phrenetic",
    description="API de catálogo, clientes, pedidos y existencias.",
    version="0.1.0",
)

register_exception_handlers(app)


@app.get("/health", tags=["Sistema"])
def health_check() -> dict[str, str]:
    """Comprueba que la aplicación responde."""
    return {"status": "ok"}