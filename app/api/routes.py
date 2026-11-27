from fastapi import APIRouter

from app.api.clientes import router as clientes_router

router = APIRouter()
router.include_router(clientes_router)
