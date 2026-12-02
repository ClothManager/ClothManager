from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException, status

from app.core.permisos import validar_permiso
from app.repositories.precio_cliente_repository import (
    PrecioClienteRepository,
)


class PrecioClienteService:
    MODULO = "MOD-06"
    RECURSO = "PRECIOS_MAYORISTAS"

    def __init__(self, repositorio: PrecioClienteRepository):
        self.repositorio = repositorio

    def _error(
        self,
        codigo: str,
        message: str,
        codigo_http: int,
    ) -> HTTPException:
        return HTTPException(
            status_code=codigo_http,
            detail={
                "codigo": codigo,
                "message": message,
                "detalle": [],
            },
        )

    def _validar_permiso(self, usuario_id: int) -> None:
        if self.repositorio.es_administrador(usuario_id):
            return

        validar_permiso(
            db=self.repositorio.db,
            usuario_id=usuario_id,
            modulo=self.MODULO,
            recurso=self.RECURSO,
            accion="CONSULTAR",
        )

    def resolver(
        self,
        cliente_id: int,
        referencia_id: int,
        usuario_id: int,
    ) -> dict:
        self._validar_permiso(usuario_id)

        cliente = self.repositorio.obtener_cliente(cliente_id)
        if cliente is None:
            raise self._error(
                "CUSTOMER_NOT_FOUND",
                "El cliente mayorista indicado no existe.",
                status.HTTP_404_NOT_FOUND,
            )

        if cliente.estado != "ACTIVO":
            raise self._error(
                "CUSTOMER_INACTIVE",
                "El cliente está inactivo y no puede usarse en pedidos nuevos.",
                status.HTTP_409_CONFLICT,
            )

        clasificacion = self.repositorio.obtener_clasificacion_activa(
            cliente.tipo_mayorista_id
        )
        if (
            clasificacion is None
            or clasificacion.codigo not in {"NACIONAL", "EXPORTACION"}
        ):
            raise self._error(
                "INVALID_CUSTOMER_TYPE",
                "El cliente no tiene una clasificación mayorista vigente.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        referencia = self.repositorio.obtener_referencia(referencia_id)
        if referencia is None:
            raise self._error(
                "REFERENCE_NOT_FOUND",
                "La referencia indicada no existe.",
                status.HTTP_404_NOT_FOUND,
            )

        if not referencia.activo:
            raise self._error(
                "INVALID_REFERENCE",
                "La referencia está inactiva y no está disponible.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        precios = self.repositorio.obtener_precios(referencia_id)
        if precios is None:
            raise self._error(
                "PRICE_NOT_CONFIGURED",
                "La referencia no tiene precios configurados.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        if clasificacion.codigo == "NACIONAL":
            tipo_precio = "MAYORISTA_NACIONAL"
            importe = precios.precio_mayorista_nacional
        else:
            tipo_precio = "MAYORISTA_EXPORTACION"
            importe = precios.precio_mayorista_exportacion

        if (
            importe is None
            or not isinstance(importe, Decimal)
            or not importe.is_finite()
            or importe < 0
        ):
            raise self._error(
                "PRICE_NOT_CONFIGURED",
                "No hay un precio mayorista válido para esta clasificación.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        if not self.repositorio.moneda_activa(precios.moneda):
            raise self._error(
                "INVALID_CURRENCY",
                "La moneda del precio no existe o está inactiva.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        return {
            "success": True,
            "message": "Precio aplicable consultado correctamente.",
            "data": {
                "clienteId": cliente.id,
                "tipoMayorista": clasificacion.codigo,
                "referenciaId": referencia.id,
                "tipoPrecio": tipo_precio,
                "precioUnitario": float(importe),
                "moneda": precios.moneda,
            },
            "trace_id": str(uuid4()),
        }