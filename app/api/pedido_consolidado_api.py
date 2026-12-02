from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.auth_dependencies import obtener_usuario_actual
from app.core.database import get_db
from app.domain.usuario import Usuario
from app.repositories.pedido_consolidado_repository import (
    PedidoConsolidadoRepository,
)
from app.services.pedido_consolidado_service import (
    PedidoConsolidadoService,
)


router = APIRouter(
    prefix="/api/v1/colecciones",
    tags=["Consolidación de pedidos"],
)


@router.get("/{coleccion_id}/pedidos-mayoristas/consolidado")
def consultar_pedidos_consolidados(
    coleccion_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    servicio = PedidoConsolidadoService(
        PedidoConsolidadoRepository(db)
    )
    return servicio.consultar_consolidado(
        coleccion_id=coleccion_id,
        usuario_id=usuario.id,
    )