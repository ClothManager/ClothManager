from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.orm import Session

from app.api.schemas import PedidoWhatsAppCrear, PedidoWhatsAppCancelar
from app.core.auth_dependencies import obtener_usuario_actual
from app.core.database import get_db
from app.domain.usuario import Usuario
from app.repositories.pedido_whatsapp_repository import PedidoWhatsAppRepository
from app.services.pedido_whatsapp_service import PedidoWhatsAppService

router = APIRouter(prefix="/api/v1/pedidos/whatsapp", tags=["Pedidos por WhatsApp"])


def servicio(db: Session) -> PedidoWhatsAppService:
    return PedidoWhatsAppService(PedidoWhatsAppRepository(db))


@router.post("", status_code=status.HTTP_201_CREATED)
def crear(datos: PedidoWhatsAppCrear, usuario: Usuario = Depends(obtener_usuario_actual), db: Session = Depends(get_db)):
    return servicio(db).crear(datos.model_dump(by_alias=False), usuario.id)


@router.get("")
def listar(estado: str | None = Query(None, pattern="^(BORRADOR|CONFIRMADO|CANCELADO)$"), cliente: str | None = Query(None, max_length=160), responsable_id: int | None = Query(None, gt=0), desde: str | None = None, hasta: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100), usuario: Usuario = Depends(obtener_usuario_actual), db: Session = Depends(get_db)):
    from datetime import date, datetime, time, timezone
    try:
        inicio = datetime.combine(date.fromisoformat(desde), time.min, tzinfo=timezone.utc) if desde else None
        fin = datetime.combine(date.fromisoformat(hasta), time.max, tzinfo=timezone.utc) if hasta else None
    except ValueError as exc:
        from fastapi import HTTPException
        raise HTTPException(status_code=422, detail={"codigo": "INVALID_DATE", "message": "Usa fechas ISO YYYY-MM-DD.", "detalle": []}) from exc
    if inicio and fin and inicio > fin:
        from fastapi import HTTPException
        raise HTTPException(status_code=422, detail={"codigo": "INVALID_DATE_RANGE", "message": "La fecha desde no puede ser posterior a hasta.", "detalle": []})
    return servicio(db).listar(usuario.id, estado, cliente, responsable_id, inicio, fin, page, page_size)


@router.get("/{pedido_id}")
def consultar(pedido_id: int, usuario: Usuario = Depends(obtener_usuario_actual), db: Session = Depends(get_db)):
    return servicio(db).consultar(pedido_id, usuario.id)


@router.patch("/{pedido_id}")
def actualizar(pedido_id: int, datos: PedidoWhatsAppCrear, usuario: Usuario = Depends(obtener_usuario_actual), db: Session = Depends(get_db)):
    return servicio(db).actualizar(pedido_id, datos.model_dump(by_alias=False), usuario.id)


@router.post("/{pedido_id}/confirmar")
def confirmar(pedido_id: int, idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=120), usuario: Usuario = Depends(obtener_usuario_actual), db: Session = Depends(get_db)):
    return servicio(db).confirmar(pedido_id, idempotency_key.strip(), usuario.id)


@router.post("/{pedido_id}/cancelar")
def cancelar(pedido_id: int, datos: PedidoWhatsAppCancelar, usuario: Usuario = Depends(obtener_usuario_actual), db: Session = Depends(get_db)):
    return servicio(db).cancelar(pedido_id, datos.motivo, usuario.id)


@router.get("/{pedido_id}/historial")
def historial(pedido_id: int, usuario: Usuario = Depends(obtener_usuario_actual), db: Session = Depends(get_db)):
    return servicio(db).historial(pedido_id, usuario.id)
