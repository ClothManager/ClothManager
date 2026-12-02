from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.schemas import FusionadoCerrar, FusionadoSesionCorregir, FusionadoSesionCrear
from app.core.auth_dependencies import obtener_usuario_actual
from app.core.database import get_db
from app.domain.usuario import Usuario
from app.repositories.fusionado_repository import FusionadoRepository
from app.services.fusionado_service import FusionadoService


router = APIRouter(
    prefix="/api/v1/produccion",
    tags=["Registro de cantidades fusionadas"],
)


def obtener_servicio(db: Session) -> FusionadoService:
    return FusionadoService(FusionadoRepository(db))


@router.get("/ordenes-trazo/{orden_id}/fusionado")
def consultar_fusionado(
    orden_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).consultar(orden_id, usuario.id)


@router.post(
    "/ordenes-trazo/{orden_id}/fusionado/sesiones",
    status_code=status.HTTP_201_CREATED,
)
def registrar_sesion_fusionado(
    orden_id: int,
    datos: FusionadoSesionCrear,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).registrar(
        orden_id, datos.model_dump(), usuario.id
    )


@router.post("/ordenes-trazo/{orden_id}/fusionado/cerrar")
def cerrar_fusionado(
    orden_id: int,
    datos: FusionadoCerrar,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).cerrar(orden_id, datos.model_dump(), usuario.id)


@router.patch("/fusionado/sesiones/{sesion_id}/corregir")
def corregir_sesion_fusionado(
    sesion_id: int,
    datos: FusionadoSesionCorregir,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).corregir(
        sesion_id, datos.model_dump(), usuario.id
    )
