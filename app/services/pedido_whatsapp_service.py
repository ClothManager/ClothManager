from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError

from app.core.permisos import validar_permiso
from app.domain.pedido_whatsapp import PedidoWhatsApp, PedidoWhatsAppLinea
from app.repositories.pedido_whatsapp_repository import PedidoWhatsAppRepository


class PedidoWhatsAppService:
    MODULO = "MOD-06"
    RECURSO = "PEDIDOS_DETAL"

    def __init__(self, repositorio: PedidoWhatsAppRepository):
        self.repositorio = repositorio

    def _permiso(self, usuario_id: int, accion: str):
        if self.repositorio.permiso_administrativo(usuario_id):
            return
        validar_permiso(self.repositorio.db, usuario_id, self.MODULO, self.RECURSO, accion)

    @staticmethod
    def _error(codigo: str, mensaje: str, http: int):
        return HTTPException(status_code=http, detail={"codigo": codigo, "message": mensaje, "detalle": []})

    def _armar_lineas(self, entradas):
        lineas = []
        moneda = None
        subtotal = Decimal("0.00")
        for entrada in entradas:
            variante = self.repositorio.buscar_variante(entrada["referencia_id"], entrada["talla_id"])
            if variante is None:
                raise self._error("INVALID_VARIANT", "La referencia debe estar activa y tener precio y plan para la talla seleccionada.", status.HTTP_422_UNPROCESSABLE_ENTITY)
            referencia, color, talla, precio = variante
            if moneda is not None and moneda != precio.moneda:
                raise self._error("MIXED_CURRENCY", "Todas las líneas deben usar la misma moneda.", status.HTTP_422_UNPROCESSABLE_ENTITY)
            moneda = precio.moneda
            cantidad = Decimal(str(entrada["cantidad"]))
            unitario = Decimal(precio.precio_detal)
            total_linea = (cantidad * unitario).quantize(Decimal("0.01"))
            subtotal += total_linea
            lineas.append(PedidoWhatsAppLinea(
                referencia_id=referencia.id, talla_id=talla.id, color_id=color.id,
                referencia_snapshot=referencia.nombre_referencia, talla_snapshot=talla.codigo,
                color_snapshot=color.nombre, cantidad=cantidad, precio_unitario=unitario,
                total_linea=total_linea, moneda=moneda,
            ))
        if not lineas:
            raise self._error("EMPTY_ORDER", "El pedido debe tener al menos una línea.", status.HTTP_422_UNPROCESSABLE_ENTITY)
        if self.repositorio.obtener_moneda_activa(moneda) is None:
            raise self._error("INVALID_CURRENCY", "La moneda del precio no existe o está inactiva.", status.HTTP_422_UNPROCESSABLE_ENTITY)
        return lineas, moneda, subtotal.quantize(Decimal("0.01"))

    @staticmethod
    def _direccion_valida(datos):
        metodo = datos["metodo_entrega"]
        direccion = datos.get("direccion_entrega")
        if metodo == "DOMICILIO" and not direccion:
            raise PedidoWhatsAppService._error("ADDRESS_REQUIRED", "Para entrega a domicilio debes registrar la dirección.", status.HTTP_422_UNPROCESSABLE_ENTITY)
        return direccion

    def _actualizar_datos(self, pedido, datos):
        direccion = self._direccion_valida(datos)
        lineas, moneda, subtotal = self._armar_lineas(datos["lineas"])
        pedido.cliente_nombre = datos["cliente"]["nombre"]
        pedido.cliente_telefono = datos["cliente"]["telefono"]
        pedido.cliente_correo = datos["cliente"].get("correo")
        pedido.referencia_conversacion = datos.get("referencia_conversacion")
        pedido.metodo_entrega = datos["metodo_entrega"]
        pedido.direccion_entrega = direccion
        pedido.moneda = moneda
        pedido.subtotal = subtotal
        pedido.total = subtotal
        pedido.lineas = lineas

    def crear(self, datos: dict, usuario_id: int):
        self._permiso(usuario_id, "CREAR")
        pedido = PedidoWhatsApp(codigo="PENDIENTE", cliente_nombre="", cliente_telefono="", metodo_entrega="RETIRO", moneda="COP", subtotal=0, total=0, creado_por=usuario_id)
        try:
            self._actualizar_datos(pedido, datos)
            self.repositorio.agregar(pedido)
            pedido.codigo = f"WHA-{pedido.id:06d}"
            self.repositorio.registrar_historial(pedido.id, usuario_id, "CREADO", "Pedido creado como borrador.")
            self.repositorio.guardar()
        except HTTPException:
            self.repositorio.deshacer()
            raise
        except IntegrityError as exc:
            self.repositorio.deshacer()
            raise self._error("ORDER_CREATE_FAILED", "No fue posible crear el pedido.", status.HTTP_409_CONFLICT) from exc
        return self._respuesta(pedido, "Borrador de pedido creado correctamente.")

    def actualizar(self, pedido_id: int, datos: dict, usuario_id: int):
        self._permiso(usuario_id, "MODIFICAR")
        pedido = self.repositorio.obtener(pedido_id)
        if pedido is None: raise self._error("ORDER_NOT_FOUND", "El pedido indicado no existe.", 404)
        if pedido.estado != "BORRADOR": raise self._error("ORDER_NOT_EDITABLE", "Solo se pueden editar pedidos en estado BORRADOR.", 409)
        try:
            self._actualizar_datos(pedido, datos)
            self.repositorio.registrar_historial(pedido.id, usuario_id, "ACTUALIZADO", "Se actualizaron datos y líneas del borrador.")
            self.repositorio.guardar()
        except HTTPException:
            self.repositorio.deshacer(); raise
        return self._respuesta(pedido, "Borrador de pedido actualizado correctamente.")

    def confirmar(self, pedido_id: int, clave: str, usuario_id: int):
        self._permiso(usuario_id, "CONFIRMAR")
        repetido = self.repositorio.obtener_por_clave(clave)
        if len(clave.strip()) < 8: raise self._error("INVALID_IDEMPOTENCY_KEY", "La clave de idempotencia debe tener al menos 8 caracteres.", status.HTTP_422_UNPROCESSABLE_ENTITY)
        if repetido:
            if repetido.id != pedido_id: raise self._error("IDEMPOTENCY_KEY_REUSED", "La clave de idempotencia ya fue usada en otro pedido.", 409)
            return self._respuesta(repetido, "La confirmación ya había sido registrada.", duplicado=True)
        pedido = self.repositorio.obtener(pedido_id)
        if pedido is None: raise self._error("ORDER_NOT_FOUND", "El pedido indicado no existe.", 404)
        if pedido.estado == "CONFIRMADO": raise self._error("ORDER_ALREADY_CONFIRMED", "El pedido ya fue confirmado con otra solicitud.", 409)
        if pedido.estado != "BORRADOR": raise self._error("ORDER_NOT_CONFIRMABLE", "Solo se pueden confirmar pedidos en estado BORRADOR.", 409)
        pedido.estado = "CONFIRMADO"
        pedido.confirmado_por = usuario_id
        from datetime import datetime, timezone
        pedido.confirmado_en = datetime.now(timezone.utc)
        pedido.clave_idempotencia = clave
        self.repositorio.registrar_historial(pedido.id, usuario_id, "CONFIRMADO", "Acuerdo de venta confirmado; no reserva ni descuenta inventario.")
        try: self.repositorio.guardar()
        except IntegrityError as exc:
            self.repositorio.deshacer()
            raise self._error("IDEMPOTENCY_KEY_REUSED", "La clave de idempotencia ya fue utilizada.", 409) from exc
        return self._respuesta(pedido, "Pedido confirmado correctamente.")

    def cancelar(self, pedido_id: int, motivo: str, usuario_id: int):
        self._permiso(usuario_id, "CANCELAR")
        pedido = self.repositorio.obtener(pedido_id)
        if pedido is None: raise self._error("ORDER_NOT_FOUND", "El pedido indicado no existe.", 404)
        if pedido.estado == "CANCELADO": raise self._error("ORDER_ALREADY_CANCELLED", "El pedido ya está cancelado.", 409)
        from datetime import datetime, timezone
        pedido.estado = "CANCELADO"; pedido.motivo_cancelacion = motivo; pedido.cancelado_por = usuario_id; pedido.cancelado_en = datetime.now(timezone.utc)
        self.repositorio.registrar_historial(pedido.id, usuario_id, "CANCELADO", motivo)
        self.repositorio.guardar()
        return self._respuesta(pedido, "Pedido cancelado correctamente.")

    def consultar(self, pedido_id: int, usuario_id: int):
        self._permiso(usuario_id, "CONSULTAR")
        pedido = self.repositorio.obtener(pedido_id)
        if pedido is None: raise self._error("ORDER_NOT_FOUND", "El pedido indicado no existe.", 404)
        return self._respuesta(pedido, "Pedido consultado correctamente.")

    def listar(self, usuario_id: int, estado=None, cliente=None, responsable=None, desde=None, hasta=None, page=1, page_size=50):
        self._permiso(usuario_id, "CONSULTAR")
        rows, total = self.repositorio.listar(estado, cliente, responsable, desde, hasta, page, page_size)
        return {"success": True, "message": "Pedidos de WhatsApp consultados correctamente.", "data": [self._representar(x) for x in rows], "meta": {"page": page, "page_size": page_size, "total": total}, "trace_id": str(uuid4())}

    def historial(self, pedido_id: int, usuario_id: int):
        self._permiso(usuario_id, "CONSULTAR")
        if self.repositorio.obtener(pedido_id) is None: raise self._error("ORDER_NOT_FOUND", "El pedido indicado no existe.", 404)
        rows = self.repositorio.historial(pedido_id)
        return {"success": True, "message": "Historial consultado correctamente.", "data": [{"accion": x.accion, "responsableId": x.responsable_id, "detalle": x.detalle, "fecha": x.fecha.isoformat()} for x in rows], "trace_id": str(uuid4())}

    def _representar(self, pedido):
        return {"id": pedido.id, "codigo": pedido.codigo, "canal": "WHATSAPP", "cliente": {"nombre": pedido.cliente_nombre, "telefono": pedido.cliente_telefono, "correo": pedido.cliente_correo}, "referenciaConversacion": pedido.referencia_conversacion, "metodoEntrega": pedido.metodo_entrega, "direccionEntrega": pedido.direccion_entrega, "lineas": [{"referenciaId": l.referencia_id, "referencia": l.referencia_snapshot, "colorId": l.color_id, "color": l.color_snapshot, "tallaId": l.talla_id, "talla": l.talla_snapshot, "cantidad": float(l.cantidad), "precioUnitario": float(l.precio_unitario), "totalLinea": float(l.total_linea), "moneda": l.moneda} for l in pedido.lineas], "moneda": pedido.moneda, "subtotal": float(pedido.subtotal), "total": float(pedido.total), "estado": pedido.estado, "motivoCancelacion": pedido.motivo_cancelacion, "creadoPor": pedido.creado_por, "confirmadoPor": pedido.confirmado_por, "confirmadoEn": pedido.confirmado_en.isoformat() if pedido.confirmado_en else None, "canceladoPor": pedido.cancelado_por, "canceladoEn": pedido.cancelado_en.isoformat() if pedido.cancelado_en else None, "creadoEn": pedido.creado_en.isoformat(), "actualizadoEn": pedido.actualizado_en.isoformat()}

    def _respuesta(self, pedido, mensaje, duplicado=False):
        return {"success": True, "message": mensaje, "data": {**self._representar(pedido), "duplicado": duplicado}, "trace_id": str(uuid4())}
