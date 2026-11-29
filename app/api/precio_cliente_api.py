from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.auth_dependencies import obtener_usuario_actual
from app.core.database import get_db
from app.domain.usuario import Usuario
from app.repositories.precio_cliente_repository import (
    PrecioClienteRepository,
)
from app.services.precio_cliente_service import PrecioClienteService


router = APIRouter(
    prefix="/api/v1/clientes-mayoristas",
    tags=["Resolver precio mayorista"],
)


@router.get("/{cliente_id}/referencias/{referencia_id}/precio")
def resolver_precio_cliente_referencia(
    cliente_id: int,
    referencia_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    servicio = PrecioClienteService(
        PrecioClienteRepository(db)
    )

    return servicio.resolver(
        cliente_id=cliente_id,
        referencia_id=referencia_id,
        usuario_id=usuario.id,
    )