from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.schemas import PedidoMayoristaActualizar, PedidoMayoristaCrear
from app.core.auth_dependencies import obtener_usuario_actual
from app.core.database import get_db
from app.domain.usuario import Usuario
from app.repositories.pedido_mayorista_repository import PedidoMayoristaRepository
from app.services.pedido_mayorista_service import PedidoMayoristaService

router = APIRouter(prefix="/api/v1/mayoristas/pedidos", tags=["Pedidos mayoristas"])


def servicio(db: Session) -> PedidoMayoristaService:
    return PedidoMayoristaService(PedidoMayoristaRepository(db))


@router.post("", status_code=status.HTTP_201_CREATED)
def crear(datos: PedidoMayoristaCrear, usuario: Usuario = Depends(obtener_usuario_actual), db: Session = Depends(get_db)):
    return servicio(db).crear(datos.model_dump(by_alias=False), usuario.id)


@router.get("")
def listar(cliente_id: int | None = Query(None, gt=0, alias="clienteId"), estado: str | None = Query(None, pattern="^(BORRADOR|CONFIRMADO)$"), modalidad: str | None = Query(None, pattern="^(DISPONIBLE|PREVENTA)$"), desde: date | None = None, hasta: date | None = None, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100, alias="pageSize"), usuario: Usuario = Depends(obtener_usuario_actual), db: Session = Depends(get_db)):
    if desde and hasta and desde > hasta:
        from fastapi import HTTPException
        raise HTTPException(status_code=422, detail={"codigo": "INVALID_DATE_RANGE", "message": "La fecha desde no puede ser posterior a hasta.", "detalle": []})
    desde_dt = datetime.combine(desde, time.min, tzinfo=timezone.utc) if desde else None
    hasta_dt = datetime.combine(hasta, time.max, tzinfo=timezone.utc) if hasta else None
    return servicio(db).listar(usuario.id, cliente_id, estado, modalidad, desde_dt, hasta_dt, page, page_size)


@router.get("/{pedido_id}")
def consultar(pedido_id: int, usuario: Usuario = Depends(obtener_usuario_actual), db: Session = Depends(get_db)):
    return servicio(db).consultar(pedido_id, usuario.id)


@router.patch("/{pedido_id}")
def actualizar(pedido_id: int, datos: PedidoMayoristaActualizar, usuario: Usuario = Depends(obtener_usuario_actual), db: Session = Depends(get_db)):
    return servicio(db).actualizar(pedido_id, datos.model_dump(by_alias=False), usuario.id)


@router.post("/{pedido_id}/confirmar")
def confirmar(pedido_id: int, usuario: Usuario = Depends(obtener_usuario_actual), db: Session = Depends(get_db)):
    return servicio(db).confirmar(pedido_id, usuario.id)


@router.get("/{pedido_id}/historial")
def historial(pedido_id: int, usuario: Usuario = Depends(obtener_usuario_actual), db: Session = Depends(get_db)):
    return servicio(db).historial(pedido_id, usuario.id)
