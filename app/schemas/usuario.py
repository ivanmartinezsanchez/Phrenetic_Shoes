from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class UsuarioRead(BaseModel):
    """Datos públicos de una cuenta; excluye el hash de contraseña."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str
    email: str
    rol: Literal["admin", "operador", "cliente"]
    activo: bool
    fecha_creacion: datetime
    cliente_id: int | None

    fecha_expiracion: datetime | None = None
