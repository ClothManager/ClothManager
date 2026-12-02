from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.schemas import (
    ClienteMayoristaActualizar,
    ClienteMayoristaCrear,
    ClienteMayoristaEstadoActualizar,
)
from app.core.auth_dependencies import obtener_usuario_actual
from app.core.database import get_db
from app.domain.usuario import Usuario
from app.repositories.cliente_mayorista_repository import (
    ClienteMayoristaRepository,
)
from app.services.cliente_mayorista_service import (
    ClienteMayoristaService,
)


router = APIRouter(
    prefix="/api/v1/clientes-mayoristas",
    tags=["Clientes mayoristas"],
)


def obtener_servicio(db: Session) -> ClienteMayoristaService:
    return ClienteMayoristaService(
        ClienteMayoristaRepository(db)
    )


@router.post("", status_code=status.HTTP_201_CREATED)
def crear_cliente_mayorista(
    datos: ClienteMayoristaCrear,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).crear(
        datos.model_dump(),
        usuario.id,
    )


@router.get("")
def listar_clientes_mayoristas(
    buscar: str | None = Query(default=None, max_length=120),
    tipo_mayorista_id: int | None = Query(default=None, gt=0),
    estado: str | None = Query(default=None, pattern="^(ACTIVO|INACTIVO)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).listar(
        usuario_id=usuario.id,
        buscar=buscar,
        tipo_mayorista_id=tipo_mayorista_id,
        estado=estado,
        page=page,
        page_size=page_size,
    )


@router.get("/{cliente_id}")
def consultar_cliente_mayorista(
    cliente_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).consultar(
        cliente_id=cliente_id,
        usuario_id=usuario.id,
    )


@router.patch("/{cliente_id}")
def actualizar_cliente_mayorista(
    cliente_id: int,
    datos: ClienteMayoristaActualizar,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).actualizar(
        cliente_id=cliente_id,
        datos=datos.model_dump(exclude_unset=True),
        responsable_id=usuario.id,
    )


@router.patch("/{cliente_id}/estado")
def cambiar_estado_cliente_mayorista(
    cliente_id: int,
    datos: ClienteMayoristaEstadoActualizar,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return obtener_servicio(db).cambiar_estado(
        cliente_id=cliente_id,
        estado=datos.estado,
        version=datos.version,
        responsable_id=usuario.id,
    )