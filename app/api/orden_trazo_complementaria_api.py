from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.schemas import (
    OrdenTrazoComplementariaCancelar,
    OrdenTrazoComplementariaCrear,
)
from app.core.auth_dependencies import obtener_usuario_actual
from app.core.database import get_db
from app.domain.usuario import Usuario
from app.repositories.orden_trazo_complementaria_repository import (
    OrdenTrazoComplementariaRepository,
)
from app.services.orden_trazo_complementaria_service import (
    OrdenTrazoComplementariaService,
)


router = APIRouter(
    prefix="/api/v1/produccion/ordenes-trazo",
    tags=["Órdenes complementarias por faltante de corte"],
)


def obtener_servicio(db: Session) -> OrdenTrazoComplementariaService:
    return OrdenTrazoComplementariaService(
        OrdenTrazoComplementariaRepository(db)
    )


@router.get("/{orden_origen_id}/faltantes")
def consultar_faltantes(
    orden_origen_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).consultar_faltantes(orden_origen_id, usuario.id)


@router.post(
    "/{orden_origen_id}/complementarias",
    status_code=status.HTTP_201_CREATED,
)
def crear_orden_complementaria(
    orden_origen_id: int,
    datos: OrdenTrazoComplementariaCrear,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).crear(
        orden_origen_id,
        datos.model_dump(),
        usuario.id,
    )


@router.get("/{orden_origen_id}/complementarias")
def listar_ordenes_complementarias(
    orden_origen_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).listar(orden_origen_id, usuario.id)


@router.patch(
    "/{orden_origen_id}/complementarias/{complementaria_id}/cancelar"
)
def cancelar_orden_complementaria(
    orden_origen_id: int,
    complementaria_id: int,
    datos: OrdenTrazoComplementariaCancelar,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).cancelar(
        orden_origen_id,
        complementaria_id,
        datos.motivo,
        usuario.id,
    )
