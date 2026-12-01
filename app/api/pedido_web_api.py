import base64
import hashlib
import hmac
import os
from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.schemas import PedidoWebWebhookEntrada
from app.core.auth_dependencies import obtener_usuario_actual
from app.core.database import get_db
from app.domain.usuario import Usuario
from app.repositories.pedido_web_repository import PedidoWebRepository
from app.services.pedido_web_service import PedidoWebService


router = APIRouter(tags=["Pedidos web WooCommerce"])


def _parsear_fecha(valor: str | None, es_fin: bool):
    if not valor:
        return None
    if len(valor) == 10:
        fecha = date.fromisoformat(valor)
        hora = time.max if es_fin else time.min
        return datetime.combine(fecha, hora, tzinfo=timezone.utc)
    fecha_hora = datetime.fromisoformat(valor)
    return fecha_hora.replace(tzinfo=timezone.utc) if fecha_hora.tzinfo is None else fecha_hora


def validar_firma_webhook(body: bytes, firma: str | None) -> None:
    secreto = os.getenv("WOOCOMMERCE_WEBHOOK_SECRET", "").strip()
    if not secreto or secreto == "define-una-clave-secreta-larga":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "codigo": "WEBHOOK_NOT_CONFIGURED",
                "message": "La autenticación del webhook de WooCommerce no está configurada.",
                "detalle": [],
            },
        )
    if not firma:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "codigo": "INVALID_WEBHOOK_SIGNATURE",
                "message": "Falta la firma del webhook.",
                "detalle": [],
            },
        )
    calculada = base64.b64encode(
        hmac.new(secreto.encode("utf-8"), body, hashlib.sha256).digest()
    ).decode("ascii")
    if not hmac.compare_digest(calculada, firma.strip()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "codigo": "INVALID_WEBHOOK_SIGNATURE",
                "message": "La firma del webhook no es válida.",
                "detalle": [],
            },
        )


@router.post("/api/v1/integraciones/woocommerce/pedidos")
async def recibir_pedido_woocommerce(
    datos: PedidoWebWebhookEntrada,
    request: Request,
    firma: str | None = Header(default=None, alias="X-WC-Webhook-Signature"),
    db: Session = Depends(get_db),
):
    validar_firma_webhook(await request.body(), firma)
    payload = datos.model_dump(mode="python", by_alias=True)
    respuesta, codigo = PedidoWebService(PedidoWebRepository(db)).recibir(payload)
    return JSONResponse(status_code=codigo, content=respuesta)


@router.get("/api/v1/pedidos-web/{pedido_id}")
def consultar_pedido_web(
    pedido_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    return PedidoWebService(PedidoWebRepository(db)).consultar(pedido_id, usuario.id)


@router.get("/api/v1/pedidos-web")
def listar_pedidos_web(
    estado: str | None = Query(default=None, max_length=30),
    desde: str | None = Query(default=None),
    hasta: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    try:
        desde_dt = _parsear_fecha(desde, es_fin=False)
        hasta_dt = _parsear_fecha(hasta, es_fin=True)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "codigo": "INVALID_DATE",
                "message": "Usa fechas ISO 8601 para los filtros.",
                "detalle": [],
            },
        ) from exc
    return PedidoWebService(PedidoWebRepository(db)).listar(
        usuario_id=usuario.id,
        estado=estado.strip().upper() if estado else None,
        desde=desde_dt,
        hasta=hasta_dt,
        page=page,
        page_size=page_size,
    )