import hashlib
import json
import os
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException, status

from app.core.permisos import validar_permiso
from app.domain.pedido_web import (
    EventoIntegracionWeb,
    PedidoWeb,
    PedidoWebCompradorSnapshot,
    PedidoWebDireccionSnapshot,
    PedidoWebLinea,
)
from app.repositories.pedido_web_repository import PedidoWebRepository


class PedidoWebService:
    MODULO = "MOD-06"
    RECURSO = "PEDIDOS_WEB"

    def __init__(self, repositorio: PedidoWebRepository):
        self.repositorio = repositorio

    def _error(self, codigo: str, message: str, http: int) -> HTTPException:
        return HTTPException(
            status_code=http,
            detail={"codigo": codigo, "message": message, "detalle": []},
        )

    def _validar_permiso_consulta(self, usuario_id: int) -> None:
        if self.repositorio.es_administrador(usuario_id):
            return
        validar_permiso(
            db=self.repositorio.db,
            usuario_id=usuario_id,
            modulo=self.MODULO,
            recurso=self.RECURSO,
            accion="CONSULTAR",
        )

    @staticmethod
    def _hash(datos: dict) -> str:
        contenido = {clave: valor for clave, valor in datos.items() if clave != "eventId"}
        canonico = json.dumps(
            contenido,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            default=lambda valor: valor.isoformat() if isinstance(valor, datetime) else str(valor),
        )
        return hashlib.sha256(canonico.encode("utf-8")).hexdigest()

    @staticmethod
    def _json_pedido(pedido: PedidoWeb, duplicado: bool = False) -> dict:
        direccion = pedido.direccion
        return {
            "id": pedido.id,
            "pedidoId": pedido.codigo,
            "platform": pedido.plataforma,
            "orderId": pedido.external_order_id,
            "eventId": pedido.external_event_id,
            "estado": pedido.estado,
            "estadoPago": pedido.estado_pago_origen,
            "estadoConciliacionPago": pedido.estado_conciliacion_pago,
            "moneda": pedido.moneda,
            "subtotal": float(pedido.subtotal),
            "descuento": float(pedido.descuento_total),
            "impuesto": float(pedido.impuesto_total),
            "envio": float(pedido.envio_total),
            "total": float(pedido.total),
            "totalPagado": float(pedido.total_pagado_origen),
            "causaRevision": pedido.causa_revision,
            "comprador": {
                "nombre": pedido.comprador.nombre,
                "correo": pedido.comprador.correo,
                "telefono": pedido.comprador.telefono,
                "externalCustomerId": pedido.comprador.identificador_cliente_externo,
            },
            "direccionEntrega": None if direccion is None else {
                "destinatario": direccion.destinatario,
                "addressLine1": direccion.direccion_linea_1,
                "addressLine2": direccion.direccion_linea_2,
                "neighborhood": direccion.barrio,
                "city": direccion.ciudad,
                "department": direccion.departamento,
                "country": direccion.pais,
                "postalCode": direccion.codigo_postal,
                "phone": direccion.telefono,
                "deliveryNote": direccion.indicacion_entrega,
            },
            "lineas": [
                {
                    "lineId": linea.external_line_id,
                    "sku": linea.sku_snapshot,
                    "nombre": linea.nombre_snapshot,
                    "referenciaId": linea.referencia_id,
                    "colorId": linea.color_id,
                    "tallaId": linea.talla_id,
                    "color": linea.color_snapshot,
                    "talla": linea.talla_snapshot,
                    "cantidad": float(linea.cantidad),
                    "precioUnitario": float(linea.precio_unitario),
                    "descuento": float(linea.descuento),
                    "impuesto": float(linea.impuesto),
                    "totalLinea": float(linea.total_linea),
                    "causaRevision": linea.causa_revision,
                }
                for linea in pedido.lineas
            ],
            "recibidoEn": pedido.recibido_en.isoformat(),
            "duplicado": duplicado,
        }

    def recibir(self, datos: dict) -> tuple[dict, int]:
        plataforma = datos["platform"].upper()
        order_id = datos["orderId"].strip()
        estado_pago = datos["paymentStatus"].strip().upper()
        event_id = datos.get("eventId")
        event_id = event_id.strip() if event_id else None
        payload_hash = self._hash(datos)

        permitidos_pago = {
            valor.strip().upper()
            for valor in os.getenv("WOOCOMMERCE_PAID_STATUSES", "PAGADO,PAID,COMPLETED").split(",")
            if valor.strip()
        }
        if estado_pago not in permitidos_pago:
            raise self._error(
                "PAYMENT_NOT_CONFIRMED",
                "El pedido no tiene un estado de pago confirmado.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        monedas_permitidas = {
            valor.strip().upper()
            for valor in os.getenv("WOOCOMMERCE_ALLOWED_CURRENCIES", "COP,USD").split(",")
            if valor.strip()
        }
        moneda = datos["currency"].upper()
        if moneda not in monedas_permitidas:
            raise self._error(
                "INVALID_CURRENCY",
                "La moneda del pedido no está habilitada para la integración.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        existente = self.repositorio.obtener_pedido_por_externo(plataforma, order_id)
        contenido_repetido = self.repositorio.existe_evento_contenido(plataforma, order_id, payload_hash)
        evento_existente = (
            self.repositorio.obtener_evento(plataforma, event_id)
            if event_id
            else None
        )
        if existente is not None:
            if contenido_repetido:
                existente_intento = self._json_pedido(existente, duplicado=True)
                return {
                    "success": True,
                    "message": "El pedido ya había sido recibido.",
                    "data": existente_intento,
                    "trace_id": str(uuid4()),
                }, status.HTTP_200_OK
            if evento_existente is None:
                self.repositorio.registrar_evento_conflicto(
                    EventoIntegracionWeb(
                        plataforma=plataforma,
                        external_event_id=event_id,
                        external_order_id=order_id,
                        hash_contenido=payload_hash,
                        estado="CONFLICTO",
                        procesado_en=datetime.now(timezone.utc),
                        causa_revision="El mismo pedido llegó con datos diferentes.",
                    )
                )
            raise self._error(
                "ORDER_CONTENT_CONFLICT",
                "El identificador del pedido ya existe con datos diferentes; no se modificó el registro original.",
                status.HTTP_409_CONFLICT,
            )

        if evento_existente is not None:
            if evento_existente.hash_contenido == payload_hash:
                pedido_evento = self.repositorio.obtener_pedido_por_externo(
                    plataforma, evento_existente.external_order_id
                )
                if pedido_evento:
                    return {
                        "success": True,
                        "message": "El pedido ya había sido recibido.",
                        "data": self._json_pedido(pedido_evento, duplicado=True),
                        "trace_id": str(uuid4()),
                    }, status.HTTP_200_OK
            raise self._error(
                "EVENT_ID_CONFLICT",
                "El identificador del evento ya fue usado con contenido diferente.",
                status.HTTP_409_CONFLICT,
            )

        causas: list[str] = []
        lineas_modelo: list[PedidoWebLinea] = []
        for linea in datos["items"]:
            variante = self.repositorio.obtener_variante_por_sku(linea["sku"])
            referencia = color = talla = None
            causa_linea = None
            if variante is None:
                causa_linea = f"SKU no encontrado en el catálogo local: {linea['sku']}"
                causas.append(causa_linea)
            else:
                referencia, color, talla = variante
            lineas_modelo.append(
                PedidoWebLinea(
                    external_line_id=linea.get("lineId"),
                    referencia_id=referencia.id if referencia else None,
                    color_id=color.id if color else None,
                    talla_id=talla.id if talla else None,
                    sku_snapshot=linea["sku"],
                    nombre_snapshot=linea["name"],
                    color_snapshot=linea.get("color"),
                    talla_snapshot=linea.get("size"),
                    cantidad=Decimal(str(linea["quantity"])),
                    precio_unitario=Decimal(str(linea["unitPrice"])),
                    descuento=Decimal(str(linea.get("discount", 0))),
                    impuesto=Decimal(str(linea.get("tax", 0))),
                    total_linea=Decimal(str(linea["lineTotal"])),
                    causa_revision=causa_linea,
                )
            )

        totales = datos["totals"]
        subtotal = Decimal(str(totales["subtotal"]))
        descuento = Decimal(str(totales.get("discount", 0)))
        impuesto = Decimal(str(totales.get("tax", 0)))
        envio = Decimal(str(totales.get("shipping", 0)))
        total = Decimal(str(totales["total"]))
        pagado = Decimal(str(totales["paid"]))
        total_lineas = sum((linea.total_linea for linea in lineas_modelo), Decimal("0"))
        total_calculado = subtotal - descuento + impuesto + envio
        if total_lineas != subtotal:
            causas.append("La suma de las líneas no coincide con el subtotal recibido.")
        if total_calculado != total:
            causas.append("Los componentes del pedido no coinciden con el total recibido.")
        if pagado != total:
            causas.append("El monto pagado no coincide con el total del pedido.")

        estado = "PENDIENTE_REVISION" if causas else "RECIBIDO"
        comprador = datos["customer"]
        pedido = PedidoWeb(
            codigo=f"TEMP-{uuid4().hex}",
            plataforma=plataforma,
            external_order_id=order_id,
            external_event_id=event_id,
            fecha_origen=datos["createdAt"],
            estado=estado,
            estado_pago_origen=estado_pago,
            estado_conciliacion_pago="PENDIENTE",
            moneda=moneda,
            subtotal=subtotal,
            descuento_total=descuento,
            impuesto_total=impuesto,
            envio_total=envio,
            total=total,
            total_pagado_origen=pagado,
            causa_revision="; ".join(causas) if causas else None,
            comprador=PedidoWebCompradorSnapshot(
                nombre=comprador["name"],
                correo=comprador.get("email"),
                telefono=comprador.get("phone"),
                identificador_cliente_externo=comprador.get("externalCustomerId"),
            ),
            lineas=lineas_modelo,
        )
        direccion = datos.get("shippingAddress")
        if direccion:
            pedido.direccion = PedidoWebDireccionSnapshot(
                destinatario=direccion["recipient"],
                direccion_linea_1=direccion["addressLine1"],
                direccion_linea_2=direccion.get("addressLine2"),
                barrio=direccion.get("neighborhood"),
                ciudad=direccion["city"],
                departamento=direccion.get("department"),
                pais=direccion["country"],
                codigo_postal=direccion.get("postalCode"),
                telefono=direccion.get("phone"),
                indicacion_entrega=direccion.get("deliveryNote"),
            )

        evento = EventoIntegracionWeb(
            plataforma=plataforma,
            external_event_id=event_id,
            external_order_id=order_id,
            hash_contenido=payload_hash,
            estado=estado,
            procesado_en=datetime.now(timezone.utc),
            causa_revision="; ".join(causas) if causas else None,
        )
        try:
            self.repositorio.agregar_pedido_y_evento(pedido, evento)
        except Exception:
            self.repositorio.deshacer()
            raise

        data = self._json_pedido(pedido)
        code = status.HTTP_202_ACCEPTED if causas else status.HTTP_201_CREATED
        return {
            "success": True,
            "message": "Pedido recibido y guardado para revisión." if causas else "Pedido web recibido correctamente.",
            "data": data,
            "trace_id": str(uuid4()),
        }, code

    def consultar(self, pedido_id: int, usuario_id: int) -> dict:
        self._validar_permiso_consulta(usuario_id)
        pedido = self.repositorio.obtener_pedido(pedido_id)
        if pedido is None:
            raise self._error("ORDER_NOT_FOUND", "El pedido web indicado no existe.", status.HTTP_404_NOT_FOUND)
        return {"success": True, "message": "Pedido web consultado correctamente.", "data": self._json_pedido(pedido), "trace_id": str(uuid4())}

    def listar(self, usuario_id: int, estado: str | None, desde, hasta, page: int, page_size: int) -> dict:
        self._validar_permiso_consulta(usuario_id)
        if desde and hasta and desde > hasta:
            raise self._error("INVALID_DATE_RANGE", "La fecha inicial no puede ser posterior a la fecha final.", status.HTTP_422_UNPROCESSABLE_ENTITY)
        pedidos, total = self.repositorio.listar_pedidos(estado, desde, hasta, page, page_size)
        return {
            "success": True,
            "message": "Pedidos web consultados correctamente.",
            "data": [self._json_pedido(pedido) for pedido in pedidos],
            "meta": {"page": page, "page_size": page_size, "total": total},
            "trace_id": str(uuid4()),
        }