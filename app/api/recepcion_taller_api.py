from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.schemas import (
    EntregaTallerCrear,
    RecepcionTallerCerrar,
    RecepcionTallerCorregir,
    RecepcionTallerCrear,
)
from app.core.auth_dependencies import obtener_usuario_actual
from app.core.database import get_db
from app.domain.usuario import Usuario
from app.repositories.recepcion_taller_repository import RecepcionTallerRepository
from app.services.recepcion_taller_service import RecepcionTallerService


router = APIRouter(
    prefix="/api/v1/produccion",
    tags=["Recepción de trabajo del taller"],
)


def obtener_servicio(db: Session) -> RecepcionTallerService:
    return RecepcionTallerService(RecepcionTallerRepository(db))


@router.post(
    "/asignaciones-taller/{asignacion_id}/entregas",
    status_code=status.HTTP_201_CREATED,
)
def registrar_entrega_taller(
    asignacion_id: int,
    datos: EntregaTallerCrear,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).registrar_entrega(
        asignacion_id, datos.model_dump(), usuario.id
    )


@router.get("/asignaciones-taller/{asignacion_id}/recepciones")
def consultar_recepciones_taller(
    asignacion_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).consultar(asignacion_id, usuario.id)


@router.post(
    "/asignaciones-taller/{asignacion_id}/recepciones",
    status_code=status.HTTP_201_CREATED,
)
def registrar_recepcion_taller(
    asignacion_id: int,
    datos: RecepcionTallerCrear,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).registrar_recepcion(
        asignacion_id, datos.model_dump(), usuario.id
    )


@router.post("/asignaciones-taller/{asignacion_id}/cerrar-recepcion")
def cerrar_recepcion_taller(
    asignacion_id: int,
    datos: RecepcionTallerCerrar,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).cerrar(
        asignacion_id, datos.model_dump(), usuario.id
    )


@router.patch("/recepciones-taller/{recepcion_id}/corregir")
def corregir_recepcion_taller(
    recepcion_id: int,
    datos: RecepcionTallerCorregir,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).corregir_recepcion(
        recepcion_id, datos.model_dump(), usuario.id
    )
