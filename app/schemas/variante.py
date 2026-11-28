from pydantic import BaseModel, ConfigDict


class VarianteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    producto_id: int
    sku: str
    talla: str
    color: str
    stock: int
    activo: bool
