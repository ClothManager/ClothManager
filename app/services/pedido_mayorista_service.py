import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError

from app.core.permisos import validar_permiso
from app.domain.pedido_mayorista import PedidoMayorista, PedidoMayoristaLinea
from app.repositories.pedido_mayorista_repository import PedidoMayoristaRepository


class PedidoMayoristaService:
    MODULO = "MOD-06"
    RECURSO = "PEDIDOS_MAYORISTAS"
    TALLAS = ("S", "M", "L", "XL", "XXL")
    ZONA_COLOMBIA = timezone(timedelta(hours=-5))

    def __init__(self, repo: PedidoMayoristaRepository): self.repo = repo

    def _error(self, code, message, http):
        return HTTPException(status_code=http, detail={"codigo": code, "message": message, "detalle": []})

    def _permiso(self, user_id, action):
        if not self.repo.es_administrador(user_id):
            validar_permiso(self.repo.db, user_id, self.MODULO, self.RECURSO, action)

    def _cliente(self, cliente_id):
        cliente = self.repo.cliente(cliente_id)
        if cliente is None: raise self._error("CUSTOMER_NOT_FOUND", "El cliente mayorista no existe.", 404)
        if cliente.estado != "ACTIVO": raise self._error("CUSTOMER_INACTIVE", "El cliente mayorista está inactivo.", 422)
        tipo = self.repo.clasificacion(cliente.tipo_mayorista_id)
        if tipo is None or tipo.codigo not in ("NACIONAL", "EXPORTACION"):
            raise self._error("INVALID_CUSTOMER_TYPE", "La clasificación mayorista del cliente no es válida.", 422)
        return cliente, tipo

    def _precios_y_lineas(self, datos, tipo):
        lineas = []
        subtotal = Decimal("0.00")
        modalidad_vista = set()
        for entrada in datos["lineas"]:
            refcolor = self.repo.referencia_color(entrada["referencia_id"], entrada["color_id"])
            if refcolor is None: raise self._error("REFERENCE_OR_COLOR_NOT_FOUND", "La referencia o el color indicado no existe o no corresponde.", 404)
            referencia, color = refcolor
            if not referencia.activo or not color.activo: raise self._error("INVALID_REFERENCE_COLOR", "La referencia y el color deben estar activos.", 422)
            tallas = entrada["cantidades_por_talla"]
            if not tallas or set(tallas) - set(self.TALLAS): raise self._error("INVALID_SIZE", "Solo se permiten las tallas S, M, L, XL y XXL.", 422)
            if any(type(cantidad) is not int or cantidad < 0 for cantidad in tallas.values()) or not any(c > 0 for c in tallas.values()):
                raise self._error("INVALID_SIZE_QUANTITY", "Las cantidades deben ser enteros no negativos y al menos una talla debe tener unidades.", 422)
            matriz = {t: int(tallas.get(t, 0)) for t in self.TALLAS}
            modalidad = entrada["modalidad"]
            modalidad_vista.add(modalidad)
            coleccion = None
            if modalidad == "PREVENTA":
                coleccion_id = entrada.get("coleccion_id")
                if not coleccion_id: raise self._error("COLLECTION_REQUIRED", "La línea de preventa requiere una colección.", 422)
                coleccion = self.repo.coleccion(coleccion_id)
                if coleccion is None: raise self._error("COLLECTION_NOT_FOUND", "La colección indicada no existe.", 404)
                hoy = datetime.now(self.ZONA_COLOMBIA).date()
                if coleccion.estado != "EN_CURSO" or not (coleccion.fecha_inicio_preventa <= hoy <= coleccion.fecha_cierre_preventa):
                    raise self._error("PREORDER_CLOSED", "La preventa de la colección no está abierta hoy.", 422)
                if referencia.coleccion_id != coleccion.id:
                    raise self._error("INVALID_COLLECTION_REFERENCE", "La referencia no pertenece a la colección seleccionada.", 422)
            elif modalidad != "DISPONIBLE":
                raise self._error("INVALID_MODALITY", "La modalidad debe ser DISPONIBLE o PREVENTA.", 422)
            elif entrada.get("coleccion_id") is not None:
                raise self._error("INVALID_COLLECTION", "Una línea DISPONIBLE no debe incluir colección.", 422)
            precio = self.repo.precio(referencia.id)
            if precio is None: raise self._error("PRICE_NOT_AVAILABLE", "La referencia no tiene precio configurado.", 422)
            valor = precio.precio_mayorista_nacional if tipo.codigo == "NACIONAL" else precio.precio_mayorista_exportacion
            if valor is None or Decimal(valor) < 0: raise self._error("PRICE_NOT_AVAILABLE", "No hay precio mayorista aplicable a esta referencia.", 422)
            if not self.repo.moneda_activa(precio.moneda): raise self._error("INVALID_CURRENCY", "La moneda del precio no existe o está inactiva.", 422)
            if precio.moneda != datos["moneda"]: raise self._error("MIXED_CURRENCY", "La moneda solicitada debe coincidir con la moneda de todas las tarifas aplicadas.", 422)
            cantidad_total = sum(matriz.values())
            total_linea = (Decimal(valor) * cantidad_total).quantize(Decimal("0.01"))
            subtotal += total_linea
            lineas.append(PedidoMayoristaLinea(referencia_id=referencia.id, color_id=color.id, modalidad=modalidad,
                coleccion_id=coleccion.id if coleccion else None, referencia_snapshot=referencia.nombre_referencia,
                color_snapshot=color.nombre, coleccion_snapshot=coleccion.nombre if coleccion else None,
                cantidades_por_talla=matriz, cantidad_total=cantidad_total, precio_unitario=Decimal(valor),
                descuento=Decimal("0"), total_linea=total_linea, moneda=precio.moneda, disponibilidad_verificada=False))
        return lineas, subtotal.quantize(Decimal("0.01")), modalidad_vista

    def _set_datos(self, pedido, datos):
        cliente, tipo = self._cliente(datos["cliente_id"])
        moneda = datos["moneda"].upper()
        if not self.repo.moneda_activa(moneda): raise self._error("INVALID_CURRENCY", "La moneda solicitada no existe o está inactiva.", 422)
        lines, subtotal, modalidades = self._precios_y_lineas(datos, tipo)
        pedido.cliente_id = cliente.id
        pedido.cliente_snapshot = {"identificacion": cliente.identificacion, "nombreRazonSocial": cliente.nombre_razon_social, "correo": cliente.correo, "telefono": cliente.telefono}
        pedido.clasificacion_snapshot = tipo.codigo
        pedido.moneda = moneda
        pedido.fecha_requerida = datos.get("fecha_requerida")
        pedido.lineas = lines
        pedido.subtotal = subtotal
        pedido.descuento_total = Decimal("0")
        pedido.impuesto_total = Decimal("0")
        pedido.flete = Decimal("0")
        pedido.total = subtotal

    def crear(self, datos, usuario_id):
        self._permiso(usuario_id, "CREAR")
        hash_body = hashlib.sha256(json.dumps(datos, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()
        anterior = self.repo.por_idempotencia(datos["idempotency_key"])
        if anterior:
            if anterior.hash_solicitud != hash_body: raise self._error("DUPLICATE_REQUEST", "La clave de idempotencia se usó con un contenido diferente.", 409)
            return self._respuesta(anterior, "El pedido original ya había sido registrado.", duplicado=True)
        pedido = PedidoMayorista(codigo="PENDIENTE", estado="BORRADOR", moneda=datos["moneda"].upper(), subtotal=Decimal("0"), total=Decimal("0"), idempotency_key=datos["idempotency_key"], hash_solicitud=hash_body, creado_por=usuario_id, cliente_snapshot={}, clasificacion_snapshot="")
        try:
            self._set_datos(pedido, datos)
            self.repo.agregar(pedido)
            pedido.codigo = f"MAY-{pedido.id:04d}"
            self.repo.registrar_historial(pedido.id, usuario_id, "CREADO", nuevo="BORRADOR")
            self.repo.guardar()
        except HTTPException:
            self.repo.deshacer(); raise
        except IntegrityError as exc:
            self.repo.deshacer(); raise self._error("DUPLICATE_REQUEST", "La clave de idempotencia ya fue procesada.", 409) from exc
        return self._respuesta(pedido, "Borrador de pedido mayorista creado correctamente.")

    def actualizar(self, pedido_id, datos, usuario_id):
        self._permiso(usuario_id, "MODIFICAR")
        pedido = self.repo.pedido(pedido_id)
        if pedido is None: raise self._error("ORDER_NOT_FOUND", "El pedido mayorista no existe.", 404)
        if pedido.estado != "BORRADOR": raise self._error("INVALID_ORDER_STATE", "Solo se pueden modificar pedidos en estado BORRADOR.", 409)
        estado = pedido.estado
        try:
            self._set_datos(pedido, datos)
            self.repo.registrar_historial(pedido.id, usuario_id, "ACTUALIZADO", anterior=estado, nuevo=estado)
            self.repo.guardar()
        except HTTPException:
            self.repo.deshacer(); raise
        return self._respuesta(pedido, "Borrador de pedido mayorista actualizado correctamente.")

    def confirmar(self, pedido_id, usuario_id):
        self._permiso(usuario_id, "CONFIRMAR")
        pedido = self.repo.pedido(pedido_id)
        if pedido is None: raise self._error("ORDER_NOT_FOUND", "El pedido mayorista no existe.", 404)
        if self.repo.pedido_cancelado(pedido.id): raise self._error("ORDER_CANCELLED", "El pedido fue cancelado y no puede confirmarse nuevamente.", 409)
        if pedido.estado == "CONFIRMADO": return self._respuesta(pedido, "El pedido ya estaba confirmado.", duplicado=True)
        cliente, tipo = self._cliente(pedido.cliente_id)
        if tipo.codigo != pedido.clasificacion_snapshot: raise self._error("CUSTOMER_CLASSIFICATION_CHANGED", "Cambió la clasificación del cliente; actualiza el borrador para revisar los precios.", 409)
        for linea in pedido.lineas:
            if linea.modalidad == "DISPONIBLE": raise self._error("STOCK_NOT_VERIFIED", "No se puede confirmar: la disponibilidad de prendas por referencia, color y talla todavía no está conectada al inventario de producto.", 422)
            coleccion = self.repo.coleccion(linea.coleccion_id) if linea.coleccion_id else None
            hoy = datetime.now(self.ZONA_COLOMBIA).date()
            if coleccion is None or coleccion.estado != "EN_CURSO" or not (coleccion.fecha_inicio_preventa <= hoy <= coleccion.fecha_cierre_preventa):
                raise self._error("PREORDER_CLOSED", "La colección de una línea de preventa ya no está abierta.", 422)
        previo = pedido.estado
        pedido.estado = "CONFIRMADO"; pedido.confirmado_por = usuario_id; pedido.confirmado_en = datetime.now(timezone.utc)
        self.repo.registrar_historial(pedido.id, usuario_id, "CONFIRMADO", anterior=previo, nuevo=pedido.estado, motivo="Sin reserva de inventario ni consolidación de demanda.")
        self.repo.guardar()
        return self._respuesta(pedido, "Pedido mayorista confirmado correctamente.")

    def consultar(self, pedido_id, usuario_id):
        self._permiso(usuario_id, "CONSULTAR")
        pedido = self.repo.pedido(pedido_id)
        if pedido is None: raise self._error("ORDER_NOT_FOUND", "El pedido mayorista no existe.", 404)
        return self._respuesta(pedido, "Pedido mayorista consultado correctamente.")

    def listar(self, usuario_id, cliente_id=None, estado=None, modalidad=None, desde=None, hasta=None, page=1, page_size=50):
        self._permiso(usuario_id, "CONSULTAR")
        rows, total = self.repo.listar(cliente_id, estado, modalidad, desde, hasta, page, page_size)
        return {"success": True, "message": "Pedidos mayoristas consultados correctamente.", "data": [self._representar(p) for p in rows], "meta": {"page": page, "page_size": page_size, "total": total}, "trace_id": str(uuid4())}

    def historial(self, pedido_id, usuario_id):
        self._permiso(usuario_id, "CONSULTAR")
        if self.repo.pedido(pedido_id) is None: raise self._error("ORDER_NOT_FOUND", "El pedido mayorista no existe.", 404)
        return {"success": True, "message": "Historial consultado correctamente.", "data": [{"accion": h.accion, "estadoAnterior": h.estado_anterior, "estadoNuevo": h.estado_nuevo, "actorId": h.actor_id, "fecha": h.fecha_hora.isoformat(), "motivo": h.motivo} for h in self.repo.historial(pedido_id)], "trace_id": str(uuid4())}

    def _representar(self, p):
        modalidades = sorted({linea.modalidad for linea in p.lineas})
        estado = "CANCELADO" if self.repo.pedido_cancelado(p.id) else p.estado
        return {"pedidoId": p.codigo, "id": p.id, "clienteId": p.cliente_id, "cliente": p.cliente_snapshot, "tipoMayorista": p.clasificacion_snapshot, "estado": estado, "modalidades": modalidades, "moneda": p.moneda,
                "fechaPedido": p.fecha_pedido.isoformat(), "fechaRequerida": p.fecha_requerida.isoformat() if p.fecha_requerida else None,
                "lineas": [{"id": l.id, "referenciaId": l.referencia_id, "referencia": l.referencia_snapshot, "colorId": l.color_id, "color": l.color_snapshot,
                            "modalidad": l.modalidad, "coleccionId": l.coleccion_id, "coleccion": l.coleccion_snapshot,
                            "cantidadesPorTalla": l.cantidades_por_talla, "cantidadTotal": l.cantidad_total, "precioUnitario": float(l.precio_unitario),
                            "descuento": float(l.descuento), "totalLinea": float(l.total_linea), "moneda": l.moneda,
                            "disponibilidadVerificada": l.disponibilidad_verificada} for l in p.lineas],
                "subtotal": float(p.subtotal), "descuentoTotal": float(p.descuento_total), "impuestoTotal": float(p.impuesto_total), "flete": float(p.flete), "total": float(p.total),
                "creadoPor": p.creado_por, "confirmadoPor": p.confirmado_por, "confirmadoEn": p.confirmado_en.isoformat() if p.confirmado_en else None,
                "creadoEn": p.creado_en.isoformat(), "actualizadoEn": p.actualizado_en.isoformat()}

    def _respuesta(self, p, message, duplicado=False):
        return {"success": True, "message": message, "data": {**self._representar(p), "duplicado": duplicado,
                "inventarioReservado": False, "demandaConsolidada": False}, "trace_id": str(uuid4())}
