from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.schemas import CortadoresAsignar, CierreCorteCrear, RegistroCorteCrear
from app.core.auth_dependencies import obtener_usuario_actual
from app.core.database import get_db
from app.domain.usuario import Usuario
from app.repositories.ejecucion_corte_repository import EjecucionCorteRepository
from app.services.ejecucion_corte_service import EjecucionCorteService


router = APIRouter(
    prefix="/api/v1/produccion/ordenes-trazo",
    tags=["Asignación y registro de corte"],
)


def obtener_servicio(db: Session) -> EjecucionCorteService:
    return EjecucionCorteService(EjecucionCorteRepository(db))


@router.post("/{orden_id}/asignaciones", status_code=status.HTTP_201_CREATED)
def asignar_cortadores(
    orden_id: int,
    datos: CortadoresAsignar,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).asignar(
        orden_id,
        datos.model_dump(),
        usuario.id,
    )


@router.post("/{orden_id}/registros-corte", status_code=status.HTTP_201_CREATED)
def registrar_corte(
    orden_id: int,
    datos: RegistroCorteCrear,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).registrar(
        orden_id,
        datos.model_dump(),
        usuario.id,
    )


@router.get("/{orden_id}/corte")
def consultar_corte(
    orden_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).consultar(orden_id, usuario.id)


@router.post("/{orden_id}/cerrar-corte")
def cerrar_corte(
    orden_id: int,
    datos: CierreCorteCrear,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).cerrar(
        orden_id,
        datos.model_dump(),
        usuario.id,
    )
