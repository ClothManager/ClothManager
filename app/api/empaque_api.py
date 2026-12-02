from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.schemas import EmpaqueCerrar, EmpaqueCorregir, EmpaqueSesionCrear
from app.core.auth_dependencies import obtener_usuario_actual
from app.core.database import get_db
from app.domain.usuario import Usuario
from app.repositories.empaque_repository import EmpaqueRepository
from app.services.empaque_service import EmpaqueService


router = APIRouter(prefix="/api/v1/produccion", tags=["Empaque por orden"])


def obtener_servicio(db: Session) -> EmpaqueService:
    return EmpaqueService(EmpaqueRepository(db))


@router.get("/ordenes/{orden_id}/empaque")
def consultar_empaque(
    orden_id: str,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).consultar(orden_id, usuario.id)


@router.post("/ordenes/{orden_id}/empaque/sesiones", status_code=status.HTTP_201_CREATED)
def registrar_sesion_empaque(
    orden_id: str,
    datos: EmpaqueSesionCrear,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).registrar_sesion(orden_id, datos.model_dump(), usuario.id)


@router.post("/ordenes/{orden_id}/empaque/cerrar")
def cerrar_empaque(
    orden_id: str,
    datos: EmpaqueCerrar,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).cerrar(orden_id, datos.model_dump(), usuario.id)


@router.patch("/empaque/sesiones/{sesion_id}/corregir")
def corregir_sesion_empaque(
    sesion_id: int,
    datos: EmpaqueCorregir,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).corregir_sesion(sesion_id, datos.model_dump(), usuario.id)
