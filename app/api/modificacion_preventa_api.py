from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.schemas import (
    ModificacionPreventaAprobar,
    ModificacionPreventaRechazar,
    SolicitudModificacionPreventaCrear,
)
from app.core.auth_dependencies import obtener_usuario_actual
from app.core.database import get_db
from app.domain.usuario import Usuario
from app.repositories.modificacion_preventa_repository import ModificacionPreventaRepository
from app.services.modificacion_preventa_service import ModificacionPreventaService

router = APIRouter(tags=["Modificaciones excepcionales de preventa"])


def _servicio(db: Session) -> ModificacionPreventaService:
    return ModificacionPreventaService(ModificacionPreventaRepository(db))


@router.post("/api/v1/mayoristas/pedidos/{pedido_ref}/modificaciones-excepcionales", status_code=status.HTTP_201_CREATED)
def solicitar_modificacion(
    pedido_ref: str,
    datos: SolicitudModificacionPreventaCrear,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return _servicio(db).solicitar(pedido_ref, datos.model_dump(by_alias=False), usuario.id)


@router.get("/api/v1/mayoristas/pedidos/{pedido_ref}/modificaciones-excepcionales")
def listar_solicitudes(
    pedido_ref: str,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return _servicio(db).listar(pedido_ref, usuario.id)


@router.get("/api/v1/modificaciones-preventa/{solicitud_ref}")
def consultar_solicitud(
    solicitud_ref: str,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return _servicio(db).consultar(solicitud_ref, usuario.id)


@router.post("/api/v1/modificaciones-preventa/{solicitud_ref}/aprobar")
def aprobar_solicitud(
    solicitud_ref: str,
    datos: ModificacionPreventaAprobar,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return _servicio(db).aprobar(solicitud_ref, datos.model_dump(by_alias=False), usuario.id)


@router.post("/api/v1/modificaciones-preventa/{solicitud_ref}/rechazar")
def rechazar_solicitud(
    solicitud_ref: str,
    datos: ModificacionPreventaRechazar,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return _servicio(db).rechazar(solicitud_ref, datos.motivo, usuario.id)


@router.get("/api/v1/modificaciones-preventa/{solicitud_ref}/historial")
def historial_solicitud(
    solicitud_ref: str,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return _servicio(db).historial(solicitud_ref, usuario.id)


@router.get("/api/v1/colecciones/{coleccion_id}/demanda-preventa/versiones")
def consultar_versiones_demanda(
    coleccion_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return _servicio(db).versiones_demanda(coleccion_id, usuario.id)
