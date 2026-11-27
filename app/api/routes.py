from fastapi import APIRouter

from app.api.clientes import router as clientes_router
from app.api.productos import router as productos_router

router = APIRouter()
router.include_router(clientes_router)
router.include_router(productos_router)
