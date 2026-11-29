from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.auth_dependencies import obtener_usuario_actual
from app.core.database import get_db
from app.domain.usuario import Usuario
from app.repositories.pedido_consulta_repository import PedidoConsultaRepository
from app.services.pedido_consulta_service import PedidoConsultaService

router = APIRouter(prefix="/api/v1/pedidos", tags=["Consulta unificada de pedidos"])


def _servicio(db: Session) -> PedidoConsultaService:
    return PedidoConsultaService(PedidoConsultaRepository(db))


@router.get("")
def listar_pedidos(
    canal: str | None = Query(None, pattern="^(WEB|WHATSAPP|MAYORISTA)$"),
    codigo: str | None = Query(None, max_length=40),
    identificador_externo: str | None = Query(None, alias="identificadorExterno", max_length=120),
    cliente_id: int | None = Query(None, alias="clienteId", gt=0),
    cliente: str | None = Query(None, max_length=160),
    responsable_id: int | None = Query(None, alias="responsableId", gt=0),
    estado: str | None = Query(None, max_length=40),
    desde: str | None = Query(None),
    hasta: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100, alias="pageSize"),
    mostrar_datos_personales: bool = Query(False, alias="mostrarDatosPersonales"),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return _servicio(db).listar(usuario.id, canal, codigo, identificador_externo, cliente_id,
        cliente, responsable_id, estado, desde, hasta, page, page_size, mostrar_datos_personales)


@router.get("/{pedido_ref}/historial")
def consultar_historial(
    pedido_ref: str,
    canal: str | None = Query(None, pattern="^(WEB|WHATSAPP|MAYORISTA)$"),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return _servicio(db).historial(pedido_ref, usuario.id, canal)


@router.get("/{pedido_ref}")
def consultar_detalle(
    pedido_ref: str,
    canal: str | None = Query(None, pattern="^(WEB|WHATSAPP|MAYORISTA)$"),
    mostrar_datos_personales: bool = Query(False, alias="mostrarDatosPersonales"),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return _servicio(db).detalle(pedido_ref, usuario.id, canal, mostrar_datos_personales)
