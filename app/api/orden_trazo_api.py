from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.schemas import OrdenTrazoCrear
from app.core.auth_dependencies import obtener_usuario_actual
from app.core.database import get_db
from app.domain.usuario import Usuario
from app.repositories.orden_trazo_repository import OrdenTrazoRepository
from app.services.orden_trazo_service import OrdenTrazoService


router = APIRouter(
    prefix="/api/v1/produccion/ordenes-trazo",
    tags=["Órdenes de trazo"],
)


def obtener_servicio(db: Session) -> OrdenTrazoService:
    return OrdenTrazoService(OrdenTrazoRepository(db))


@router.post("", status_code=status.HTTP_201_CREATED)
def crear_orden_trazo(
    datos: OrdenTrazoCrear,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).crear(datos.model_dump(), usuario.id)


@router.get("")
def listar_ordenes_trazo(
    coleccion_id: int | None = Query(default=None, alias="coleccionId", gt=0),
    referencia_id: int | None = Query(default=None, alias="referenciaId", gt=0),
    color_id: int | None = Query(default=None, alias="colorId", gt=0),
    estado: str | None = Query(
        default=None,
        pattern=(
            "^(PENDIENTE_TRAZO|TRAZO_ASIGNADO|EN_CORTE|CORTE_COMPLETADO|"
            "CORTE_COMPLETO|"
            "CORTE_PARCIAL|CORTE_CERRADO_DIFERENCIA|CANCELADA)$"
        ),
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100, alias="pageSize"),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).listar(
        usuario_id=usuario.id,
        coleccion_id=coleccion_id,
        referencia_id=referencia_id,
        color_id=color_id,
        estado=estado,
        page=page,
        page_size=page_size,
    )


@router.get("/{orden_id}")
def consultar_orden_trazo(
    orden_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).detalle(orden_id, usuario.id)
