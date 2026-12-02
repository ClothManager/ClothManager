from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.schemas import RevisionPrendaAccion, RevisionPrendaCorregir, RevisionPrendaEnviar
from app.core.auth_dependencies import obtener_usuario_actual
from app.core.database import get_db
from app.domain.usuario import Usuario
from app.repositories.revision_prenda_repository import RevisionPrendaRepository
from app.services.revision_prenda_service import RevisionPrendaService


router = APIRouter(
    prefix="/api/v1/produccion",
    tags=["Revisión, arreglo y prendas dañadas"],
)


def obtener_servicio(db: Session) -> RevisionPrendaService:
    return RevisionPrendaService(RevisionPrendaRepository(db))


@router.get("/ordenes/{orden_id}/revisiones-prenda")
def consultar_revisiones_prenda(
    orden_id: str,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).consultar(orden_id, usuario.id)


@router.post(
    "/ordenes/{orden_id}/revisiones-prenda",
    status_code=status.HTTP_201_CREATED,
)
def enviar_prendas_a_revision(
    orden_id: str,
    datos: RevisionPrendaEnviar,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).enviar_revision(orden_id, datos.model_dump(), usuario.id)


@router.post(
    "/revisiones-prenda/{caso_id}/acciones",
    status_code=status.HTTP_201_CREATED,
)
def registrar_accion_revision_prenda(
    caso_id: int,
    datos: RevisionPrendaAccion,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).registrar_accion(caso_id, datos.model_dump(), usuario.id)


@router.patch("/revisiones-prenda/{caso_id}/corregir")
def corregir_decision_revision_prenda(
    caso_id: int,
    datos: RevisionPrendaCorregir,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).corregir(caso_id, datos.model_dump(), usuario.id)
