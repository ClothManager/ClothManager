from datetime import date, datetime, timezone
from uuid import uuid4

from fastapi import HTTPException

from app.core.permisos import validar_permiso
from app.repositories.pedido_consulta_repository import PedidoConsultaRepository


RECURSOS_CANAL = {
    "WEB": "PEDIDOS_WEB",
    "WHATSAPP": "PEDIDOS_DETAL",
    "MAYORISTA": "PEDIDOS_MAYORISTAS",
}


class PedidoConsultaService:
    MODULO = "MOD-06"
    PERMISO_DATOS_PERSONALES = "DATOS_PERSONALES_PEDIDOS"

    def __init__(self, repositorio: PedidoConsultaRepository):
        self.repo = repositorio

    @staticmethod
    def _error(codigo: str, mensaje: str, status_code: int):
        return HTTPException(status_code=status_code, detail={"codigo": codigo, "message": mensaje, "detalle": []})

    def _autorizado(self, usuario_id: int, canal: str) -> bool:
        if self.repo.es_administrador(usuario_id):
            return True
        try:
            validar_permiso(self.repo.db, usuario_id, self.MODULO, RECURSOS_CANAL[canal], "CONSULTAR")
            return True
        except HTTPException as exc:
            if exc.status_code == 403:
                return False
            raise

    def _canales_autorizados(self, usuario_id: int, canal: str | None) -> list[str]:
        solicitados = [canal] if canal else list(RECURSOS_CANAL)
        autorizados = [c for c in solicitados if self._autorizado(usuario_id, c)]
        if not autorizados:
            raise self._error("FORBIDDEN", "El usuario no tiene permiso para consultar los pedidos solicitados.", 403)
        return autorizados

    def _puede_ver_datos_personales(self, usuario_id: int) -> bool:
        if self.repo.es_administrador(usuario_id):
            return True
        try:
            validar_permiso(self.repo.db, usuario_id, self.MODULO, self.PERMISO_DATOS_PERSONALES, "CONSULTAR")
            return True
        except HTTPException as exc:
            if exc.status_code == 403:
                return False
            raise

    @staticmethod
    def _enmascarar_texto(valor: str | None) -> str | None:
        if not valor:
            return valor
        partes = valor.split()
        return " ".join(p[:1] + "***" for p in partes)

    @staticmethod
    def _enmascarar_telefono(valor: str | None) -> str | None:
        if not valor:
            return valor
        digitos = "".join(c for c in valor if c.isdigit())
        return (digitos[:3] + "***" + digitos[-2:]) if len(digitos) > 5 else "***"

    @staticmethod
    def _enmascarar_correo(valor: str | None) -> str | None:
        if not valor or "@" not in valor:
            return "***" if valor else None
        usuario, dominio = valor.split("@", 1)
        return f"{usuario[:1]}***@{dominio}"

    @staticmethod
    def _fecha(valor):
        return valor if valor.tzinfo else valor.replace(tzinfo=timezone.utc)

    @staticmethod
    def _parsear_fecha(valor: str | None, fin: bool = False):
        if not valor:
            return None
        try:
            if len(valor) == 10:
                d = date.fromisoformat(valor)
                return datetime(d.year, d.month, d.day, 23, 59, 59, 999999, tzinfo=timezone.utc) if fin else datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
            parsed = datetime.fromisoformat(valor.replace("Z", "+00:00"))
            return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
        except ValueError as exc:
            raise PedidoConsultaService._error("INVALID_DATE", "Usa una fecha ISO YYYY-MM-DD o fecha y hora ISO 8601.", 422) from exc

    def _fecha_creacion(self, canal: str, pedido):
        if canal == "WEB":
            return pedido.recibido_en
        if canal == "WHATSAPP":
            return pedido.creado_en
        return pedido.fecha_pedido

    def _cliente(self, canal: str, pedido, datos_personales: bool):
        if canal == "WEB":
            c = pedido.comprador
            return {"nombre": c.nombre if datos_personales else self._enmascarar_texto(c.nombre),
                    "correo": c.correo if datos_personales else self._enmascarar_correo(c.correo),
                    "telefono": c.telefono if datos_personales else self._enmascarar_telefono(c.telefono),
                    "externalCustomerId": c.identificador_cliente_externo if datos_personales else ("***" if c.identificador_cliente_externo else None)}
        if canal == "WHATSAPP":
            return {"nombre": pedido.cliente_nombre if datos_personales else self._enmascarar_texto(pedido.cliente_nombre),
                    "correo": pedido.cliente_correo if datos_personales else self._enmascarar_correo(pedido.cliente_correo),
                    "telefono": pedido.cliente_telefono if datos_personales else self._enmascarar_telefono(pedido.cliente_telefono)}
        c = dict(pedido.cliente_snapshot or {})
        for campo in ("identificacion", "correo", "telefono", "nombreRazonSocial"):
            if campo in c and not datos_personales:
                c[campo] = ("***" if campo == "identificacion" else
                            self._enmascarar_correo(c[campo]) if campo == "correo" else
                            self._enmascarar_telefono(c[campo]) if campo == "telefono" else
                            self._enmascarar_texto(c[campo]))
        return c

    @staticmethod
    def _nombre_cliente(canal: str, pedido) -> str:
        if canal == "WEB":
            return pedido.comprador.nombre or ""
        if canal == "WHATSAPP":
            return pedido.cliente_nombre or ""
        return str((pedido.cliente_snapshot or {}).get("nombreRazonSocial", ""))

    @classmethod
    def _enmascarar_direccion(cls, valor):
        if isinstance(valor, dict):
            return {k: cls._enmascarar_direccion(v) for k, v in valor.items()}
        if isinstance(valor, list):
            return [cls._enmascarar_direccion(v) for v in valor]
        return "***" if valor not in (None, "") else valor
    def _resumen(self, canal: str, pedido, datos_personales: bool):
        if canal == "WEB":
            codigo, external, estado, pago = pedido.codigo, pedido.external_order_id, pedido.estado, pedido.estado_pago_origen
            conciliacion, moneda, total, responsable, cliente_id = None, pedido.moneda, pedido.total, None, None
        elif canal == "WHATSAPP":
            codigo, external, estado, pago = pedido.codigo, None, pedido.estado, None
            conciliacion, moneda, total, responsable, cliente_id = None, pedido.moneda, pedido.total, pedido.creado_por, None
        else:
            codigo, external, estado, pago = pedido.codigo, None, pedido.estado, None
            if self.repo.pedido_mayorista_cancelado(pedido.id):
                estado = "CANCELADO"
            conciliacion, moneda, total, responsable, cliente_id = None, pedido.moneda, pedido.total, pedido.creado_por, pedido.cliente_id
        fecha = self._fecha(self._fecha_creacion(canal, pedido))
        return {"id": codigo, "codigo": codigo, "canal": canal, "identificadorExterno": external,
                "clienteId": cliente_id, "cliente": self._cliente(canal, pedido, datos_personales),
                "responsableId": responsable, "fechaCreacion": fecha.isoformat(),
                "estadoPedido": estado, "estadoPago": pago, "estadoConciliacionPago": pedido.estado_conciliacion_pago if canal == "WEB" else None, "estadoIntegracion": conciliacion,
                "moneda": moneda, "total": float(total)}

    def listar(self, usuario_id: int, canal=None, codigo=None, identificador_externo=None,
               cliente_id=None, cliente=None, responsable_id=None, estado=None,
               desde=None, hasta=None, page=1, page_size=25, mostrar_datos_personales=False):
        canales = self._canales_autorizados(usuario_id, canal)
        if mostrar_datos_personales and not self._puede_ver_datos_personales(usuario_id):
            raise self._error("FORBIDDEN", "Se requiere permiso para ver datos personales completos.", 403)
        datos_personales = mostrar_datos_personales
        inicio, fin = self._parsear_fecha(desde), self._parsear_fecha(hasta, fin=True)
        if inicio and fin and inicio > fin:
            raise self._error("INVALID_DATE_RANGE", "La fecha desde no puede ser posterior a hasta.", 422)
        filas = []
        for c in canales:
            for pedido in self.repo.listar_canal(c):
                resumen = self._resumen(c, pedido, datos_personales)
                when = self._fecha(self._fecha_creacion(c, pedido))
                if codigo and codigo.casefold() not in pedido.codigo.casefold(): continue
                if identificador_externo and (not resumen["identificadorExterno"] or identificador_externo.casefold() not in resumen["identificadorExterno"].casefold()): continue
                if cliente_id and resumen["clienteId"] != cliente_id: continue
                if cliente and cliente.casefold() not in self._nombre_cliente(c, pedido).casefold(): continue
                if responsable_id and resumen["responsableId"] != responsable_id: continue
                estados = (resumen["estadoPedido"], resumen["estadoPago"], resumen["estadoConciliacionPago"], resumen["estadoIntegracion"])
                if estado and estado.upper() not in [str(x).upper() for x in estados if x]: continue
                if inicio and when < inicio: continue
                if fin and when > fin: continue
                filas.append((when, c, pedido, resumen))
        filas.sort(key=lambda item: (item[0], item[1], item[2].id), reverse=True)
        total = len(filas)
        pagina = filas[(page - 1) * page_size: page * page_size]
        return {"success": True, "message": "Pedidos consultados correctamente.",
                "data": [x[3] for x in pagina],
                "meta": {"page": page, "pageSize": page_size, "total": total}, "trace_id": str(uuid4())}

    def _resolver(self, referencia: str, canal: str | None, usuario_id: int):
        canales = self._canales_autorizados(usuario_id, canal.upper() if canal else None)
        encontrados = [(c, self.repo.obtener(c, referencia)) for c in canales]
        encontrados = [(c, p) for c, p in encontrados if p is not None]
        if not encontrados:
            raise self._error("ORDER_NOT_FOUND", "El pedido indicado no existe o no está disponible para este usuario.", 404)
        if len(encontrados) > 1:
            raise self._error("CHANNEL_REQUIRED", "El identificador es ambiguo; indica el canal del pedido.", 422)
        return encontrados[0]

    def detalle(self, referencia: str, usuario_id: int, canal=None, mostrar_datos_personales=False):
        c, p = self._resolver(referencia, canal, usuario_id)
        if mostrar_datos_personales and not self._puede_ver_datos_personales(usuario_id):
            raise self._error("FORBIDDEN", "Se requiere permiso para ver datos personales completos.", 403)
        personales = mostrar_datos_personales
        resumen = self._resumen(c, p, personales)
        lineas = []
        if c == "WEB":
            for l in p.lineas:
                lineas.append({"lineId": l.external_line_id, "sku": l.sku_snapshot, "referenciaId": l.referencia_id,
                    "referencia": l.nombre_snapshot, "colorId": l.color_id, "color": l.color_snapshot,
                    "tallaId": l.talla_id, "talla": l.talla_snapshot, "cantidad": float(l.cantidad),
                    "precioUnitario": float(l.precio_unitario), "descuento": float(l.descuento), "impuesto": float(l.impuesto),
                    "totalLinea": float(l.total_linea), "moneda": p.moneda, "causaRevision": l.causa_revision})
            d = p.direccion
            direccion = None if d is None else {"destinatario": d.destinatario, "addressLine1": d.direccion_linea_1,
                "addressLine2": d.direccion_linea_2, "neighborhood": d.barrio, "city": d.ciudad,
                "department": d.departamento, "country": d.pais, "postalCode": d.codigo_postal,
                "phone": d.telefono, "deliveryNote": d.indicacion_entrega}
            if direccion and not personales:
                direccion = {k: (self._enmascarar_texto(v) if k == "destinatario" else "***" if v else v) for k, v in direccion.items()}
            extra = {"platform": p.plataforma, "orderId": p.external_order_id,
                "eventId": p.external_event_id, "estadoPago": p.estado_pago_origen,
                "estadoConciliacionPago": p.estado_conciliacion_pago,
                "subtotal": float(p.subtotal), "descuento": float(p.descuento_total), "impuesto": float(p.impuesto_total),
                "envio": float(p.envio_total), "totalPagado": float(p.total_pagado_origen), "direccionEntrega": direccion,
                "causaRevision": p.causa_revision, "fechaOrigen": self._fecha(p.fecha_origen).isoformat()}
        elif c == "WHATSAPP":
            extra = {"estadoPago": None, "estadoEntrega": p.metodo_entrega, "referenciaConversacion": p.referencia_conversacion,
                "direccionEntrega": p.direccion_entrega if personales else self._enmascarar_direccion(p.direccion_entrega),
                "subtotal": float(p.subtotal), "motivoCancelacion": p.motivo_cancelacion,
                "creadoPor": p.creado_por, "confirmadoPor": p.confirmado_por, "confirmadoEn": p.confirmado_en.isoformat() if p.confirmado_en else None,
                "canceladoPor": p.cancelado_por, "canceladoEn": p.cancelado_en.isoformat() if p.cancelado_en else None}
            for l in p.lineas:
                lineas.append({"referenciaId": l.referencia_id, "referencia": l.referencia_snapshot, "colorId": l.color_id,
                    "color": l.color_snapshot, "tallaId": l.talla_id, "talla": l.talla_snapshot, "cantidad": float(l.cantidad),
                    "precioUnitario": float(l.precio_unitario), "totalLinea": float(l.total_linea), "moneda": l.moneda})
        else:
            extra = {"tipoMayorista": p.clasificacion_snapshot, "fechaRequerida": p.fecha_requerida.isoformat() if p.fecha_requerida else None,
                "subtotal": float(p.subtotal), "descuentoTotal": float(p.descuento_total), "impuestoTotal": float(p.impuesto_total),
                "flete": float(p.flete), "creadoPor": p.creado_por, "confirmadoPor": p.confirmado_por,
                "confirmadoEn": p.confirmado_en.isoformat() if p.confirmado_en else None}
            for l in p.lineas:
                lineas.append({"referenciaId": l.referencia_id, "referencia": l.referencia_snapshot, "colorId": l.color_id,
                    "color": l.color_snapshot, "modalidad": l.modalidad, "coleccionId": l.coleccion_id,
                    "coleccion": l.coleccion_snapshot, "cantidadesPorTalla": l.cantidades_por_talla,
                    "cantidadTotal": l.cantidad_total, "precioUnitario": float(l.precio_unitario),
                    "descuento": float(l.descuento), "totalLinea": float(l.total_linea), "moneda": l.moneda})
        return {"success": True, "message": "Pedido consultado correctamente.",
                "data": {**resumen, **extra, "lineas": lineas,
                         "total": float(p.total), "fechaRequerida": extra.get("fechaRequerida")},
                "trace_id": str(uuid4())}

    def historial(self, referencia: str, usuario_id: int, canal=None):
        c, p = self._resolver(referencia, canal, usuario_id)
        rows = self.repo.historial(c, p)
        eventos = []
        for row in rows:
            if c == "MAYORISTA":
                actor_id, fecha, accion = row.actor_id, row.fecha_hora, row.accion
                anterior, nuevo, motivo = row.estado_anterior, row.estado_nuevo, row.motivo
            elif c == "WHATSAPP":
                actor_id, fecha, accion = row.responsable_id, row.fecha, row.accion
                anterior = nuevo = None
                motivo = row.detalle
            else:
                actor_id, fecha, accion = None, row.recibido_en, "EVENTO_INTEGRACION"
                anterior = nuevo = None
                motivo = row.causa_revision
            actor = self.repo.actor(actor_id)
            eventos.append({"accion": accion, "estadoAnterior": anterior, "estadoNuevo": nuevo,
                "actorId": actor_id, "actor": actor.nombre_usuario if actor else ("WOOCOMMERCE" if c == "WEB" else "Sistema"),
                "fechaHora": self._fecha(fecha).isoformat(), "motivo": motivo})
        return {"success": True, "message": "Historial del pedido consultado correctamente.",
                "data": {"pedidoId": p.codigo, "canal": c, "eventos": eventos}, "trace_id": str(uuid4())}
