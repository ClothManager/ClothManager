from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.schemas import (
    AsignacionTallerCancelar,
    AsignacionTallerCrear,
    AsignacionTallerReprogramar,
)
from app.core.auth_dependencies import obtener_usuario_actual
from app.core.database import get_db
from app.domain.usuario import Usuario
from app.repositories.asignacion_taller_repository import AsignacionTallerRepository
from app.services.asignacion_taller_service import AsignacionTallerService


router = APIRouter(
    prefix="/api/v1/produccion",
    tags=["Asignación de talleres"],
)


def obtener_servicio(db: Session) -> AsignacionTallerService:
    return AsignacionTallerService(AsignacionTallerRepository(db))


@router.get("/ordenes/{orden_id}/asignaciones-taller")
def consultar_asignaciones_taller(
    orden_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).consultar(orden_id, usuario.id)


@router.post(
    "/ordenes/{orden_id}/asignaciones-taller",
    status_code=status.HTTP_201_CREATED,
)
def asignar_taller(
    orden_id: int,
    datos: AsignacionTallerCrear,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).crear(orden_id, datos.model_dump(), usuario.id)


@router.patch("/asignaciones-taller/{asignacion_id}")
def reprogramar_asignacion_taller(
    asignacion_id: int,
    datos: AsignacionTallerReprogramar,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).reprogramar(
        asignacion_id, datos.model_dump(exclude_unset=True), usuario.id
    )


@router.patch("/asignaciones-taller/{asignacion_id}/cancelar")
def cancelar_asignacion_taller(
    asignacion_id: int,
    datos: AsignacionTallerCancelar,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).cancelar(asignacion_id, datos.motivo, usuario.id)
