from fastapi import APIRouter

from app.api.ws import router as ws_router
from app.api.auth import router as auth_router
from app.api.clientes import router as clientes_router
from app.api.productos import router as productos_router
from app.api.pedidos import router as pedidos_router
from app.api.variantes import router as variantes_router

router = APIRouter()
router.include_router(clientes_router)
router.include_router(productos_router)
router.include_router(variantes_router)
router.include_router(pedidos_router)
router.include_router(auth_router)

router.include_router(ws_router)
