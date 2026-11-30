
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4
import json

from fastapi import HTTPException, status

from app.domain.compras import (
    ProveedorInsumo,
    OrdenCompraInsumo,
    OrdenCompraLinea,
    RecepcionInsumo,
    RecepcionInsumoLinea,
    CompraHistorial,
    CompraOutbox,
)
from app.domain.usuario import Usuario
from app.repositories.compras_repository import ComprasRepository


ESTADOS_PROVEEDOR = {"ACTIVO", "INACTIVO"}

ESTADOS_ORDEN = {
    "BORRADOR",
    "PENDIENTE_APROBACION",
    "APROBADA",
    "ENVIADA",
    "RECIBIDA_PARCIAL",
    "RECIBIDA",
    "CANCELADA",
}

ESTADOS_RECEPCION = {
    "PENDIENTE_INTEGRACION",
    "CONFIRMADA",
    "ERROR_INTEGRACION",
}


# Colombia mantiene UTC-5 durante todo el año.
ZONA_HORARIA_COLOMBIA = timezone(timedelta(hours=-5))


def _normalizar_fecha_utc(valor: datetime) -> datetime:
    """Normaliza una fecha a UTC.

    Las fechas sin zona horaria recibidas desde la API se interpretan
    como hora local de Colombia. Las fechas que ya incluyen zona
    horaria conservan su instante real y se convierten a UTC.
    """
    if valor is None:
        return None

    if valor.tzinfo is None or valor.utcoffset() is None:
        valor = valor.replace(tzinfo=ZONA_HORARIA_COLOMBIA)

    return valor.astimezone(timezone.utc)


def _decimal(valor) -> Decimal:
    return Decimal(str(valor if valor is not None else 0))


def _json_seguro(valor):
    if isinstance(valor, Decimal):
        return str(valor)

    if isinstance(valor, datetime):
        return valor.isoformat()

    if isinstance(valor, dict):
        return {
            str(k): _json_seguro(v)
            for k, v in valor.items()
        }

    if isinstance(valor, (list, tuple)):
        return [_json_seguro(v) for v in valor]

    return valor


class ComprasService:

    def __init__(self, repositorio: ComprasRepository):
        self.repositorio = repositorio

    # ==========================================
    # UTILIDADES
    # ==========================================

    def _ahora(self):
        return datetime.now(timezone.utc)

    def _error(self, codigo: int, mensaje: str):
        raise HTTPException(
            status_code=codigo,
            detail=mensaje,
        )

    def _obtener_usuario_activo(self, usuario_id: int):
        usuario = self.repositorio.db.get(
            Usuario,
            usuario_id,
        )

        if usuario is None or usuario.estado != "ACTIVO":
            self._error(
                422,
                "El usuario no existe o está inactivo",
            )

        return usuario

    def _obtener_proveedor(self, proveedor_id: int):
        proveedor = (
            self.repositorio.obtener_proveedor_por_id(
                proveedor_id
            )
        )

        if proveedor is None:
            self._error(404, "El proveedor no existe")

        return proveedor

    def _obtener_orden(self, orden_id: int):
        orden = self.repositorio.obtener_orden_por_id(
            orden_id
        )

        if orden is None:
            self._error(404, "La orden de compra no existe")

        return orden

    def _guardar_historial(
        self,
        entidad: str,
        entidad_id: int,
        accion: str,
        actor_id: int,
        antes=None,
        despues=None,
        motivo=None,
    ):
        historial = CompraHistorial(
            entidad=entidad,
            entidad_id=entidad_id,
            accion=accion,
            antes=json.dumps(
                _json_seguro(antes),
                ensure_ascii=False,
            ) if antes is not None else None,
            despues=json.dumps(
                _json_seguro(despues),
                ensure_ascii=False,
            ) if despues is not None else None,
            actor_id=actor_id,
            motivo=motivo,
            fecha=self._ahora(),
        )

        self.repositorio.agregar_historial(historial)

    def _confirmar(self):
        self.repositorio.guardar_cambios()

    def _rollback(self):
        self.repositorio.deshacer_cambios()

    # ==========================================
    # PROVEEDORES
    # ==========================================

    def crear_proveedor(
        self,
        datos,
        usuario_id: int,
    ):
        try:
            self._obtener_usuario_activo(usuario_id)

            codigo = datos.codigo.strip().upper()

            existente = (
                self.repositorio.obtener_proveedor_por_codigo(
                    codigo
                )
            )

            if existente:
                self._error(
                    409,
                    "Ya existe un proveedor con ese código",
                )

            proveedor = ProveedorInsumo(
                codigo=codigo,
                tipo_documento=datos.tipo_documento.strip().upper(),
                numero_documento=datos.numero_documento.strip(),
                nombre=datos.nombre.strip(),
                contacto=datos.contacto,
                email=datos.email,
                telefono=datos.telefono,
                pais=datos.pais.strip(),
                direccion=datos.direccion,
                condiciones_pago=datos.condiciones_pago,
                estado="ACTIVO",
                creado_por=usuario_id,
                creado_en=self._ahora(),
                version=1,
            )

            self.repositorio.agregar_proveedor(proveedor)

            self._guardar_historial(
                entidad="PROVEEDOR",
                entidad_id=proveedor.id,
                accion="CREACION",
                actor_id=usuario_id,
                despues={
                    "codigo": proveedor.codigo,
                    "nombre": proveedor.nombre,
                    "estado": proveedor.estado,
                },
            )

            self._confirmar()
            return proveedor

        except Exception:
            self._rollback()
            raise

    def listar_proveedores(
        self,
        estado=None,
        page=1,
        page_size=50,
    ):
        if page_size > 100:
            self._error(
                422,
                "El tamaño máximo de página es 100",
            )

        if estado is not None:
            estado = estado.strip().upper()

            if estado not in ESTADOS_PROVEEDOR:
                self._error(
                    422,
                    "El estado del proveedor no es válido",
                )

        proveedores = self.repositorio.listar_proveedores(
            estado=estado,
            page=page,
            page_size=page_size,
        )

        total = self.repositorio.contar_proveedores(
            estado=estado,
        )

        return {
            "items": proveedores,
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def actualizar_proveedor(
        self,
        proveedor_id: int,
        datos,
        usuario_id: int,
    ):
        try:
            self._obtener_usuario_activo(usuario_id)

            proveedor = self._obtener_proveedor(
                proveedor_id
            )

            antes = {
                "nombre": proveedor.nombre,
                "contacto": proveedor.contacto,
                "email": proveedor.email,
                "telefono": proveedor.telefono,
                "pais": proveedor.pais,
                "direccion": proveedor.direccion,
                "condiciones_pago": proveedor.condiciones_pago,
                "estado": proveedor.estado,
            }

            cambios = datos.model_dump(
                exclude_unset=True
            )

            for campo, valor in cambios.items():
                if isinstance(valor, str):
                    valor = valor.strip()

                setattr(proveedor, campo, valor)

            if proveedor.estado not in ESTADOS_PROVEEDOR:
                self._error(
                    422,
                    "El estado del proveedor no es válido",
                )

            proveedor.actualizado_en = self._ahora()
            proveedor.version += 1

            despues = {
                "nombre": proveedor.nombre,
                "contacto": proveedor.contacto,
                "email": proveedor.email,
                "telefono": proveedor.telefono,
                "pais": proveedor.pais,
                "direccion": proveedor.direccion,
                "condiciones_pago": proveedor.condiciones_pago,
                "estado": proveedor.estado,
            }

            self.repositorio.actualizar_proveedor(
                proveedor
            )

            self._guardar_historial(
                entidad="PROVEEDOR",
                entidad_id=proveedor.id,
                accion="ACTUALIZACION",
                actor_id=usuario_id,
                antes=antes,
                despues=despues,
            )

            self._confirmar()
            return proveedor

        except Exception:
            self._rollback()
            raise

    # ==========================================
    # ÓRDENES DE COMPRA
    # ==========================================

    def crear_orden(
        self,
        datos,
        usuario_id: int,
    ):
        try:
            self._obtener_usuario_activo(usuario_id)

            proveedor = self._obtener_proveedor(
                datos.proveedor_id
            )

            if proveedor.estado != "ACTIVO":
                self._error(
                    422,
                    "No se puede crear una orden para un proveedor inactivo",
                )

            # Normalizar antes de comparar para evitar el error:
            # TypeError: can't compare offset-naive and offset-aware datetimes.
            fecha_requerida_utc = _normalizar_fecha_utc(
                datos.fecha_requerida
            )

            if fecha_requerida_utc <= self._ahora():
                self._error(
                    422,
                    "La fecha requerida debe ser futura",
                )

            total = Decimal("0")
            lineas = []

            for item in datos.lineas:
                cantidad = _decimal(
                    item.cantidad_ordenada
                )

                costo = _decimal(
                    item.costo_unitario
                )

                if cantidad <= 0 or costo < 0:
                    self._error(
                        422,
                        "La cantidad o el costo de una línea no es válido",
                    )

                subtotal = (cantidad * costo).quantize(
                    Decimal("0.01")
                )

                total += subtotal

                lineas.append(
                    {
                        "insumo_id": item.insumo_id,
                        "codigo_snapshot": item.codigo_snapshot,
                        "nombre_snapshot": item.nombre_snapshot,
                        "unidad_id": item.unidad_id,
                        "cantidad_ordenada": cantidad,
                        "cantidad_recibida": Decimal("0"),
                        "costo_unitario": costo,
                        "subtotal": subtotal,
                    }
                )

            codigo = (
                "OC-"
                + self._ahora().strftime("%Y%m%d")
                + "-"
                + uuid4().hex[:8].upper()
            )

            orden = OrdenCompraInsumo(
                codigo=codigo,
                proveedor_id=proveedor.id,
                estado="BORRADOR",
                moneda=datos.moneda,
                fecha_solicitud=self._ahora(),
                fecha_requerida=fecha_requerida_utc,
                subtotal=total,
                total=total,
                solicitada_por=usuario_id,
                creado_en=self._ahora(),
                version=1,
            )

            self.repositorio.agregar_orden(orden)

            objetos_linea = []

            for item in lineas:
                objetos_linea.append(
                    OrdenCompraLinea(
                        orden_id=orden.id,
                        **item,
                    )
                )

            self.repositorio.agregar_lineas_compra(
                objetos_linea
            )

            self._guardar_historial(
                entidad="ORDEN_COMPRA",
                entidad_id=orden.id,
                accion="CREACION",
                actor_id=usuario_id,
                despues={
                    "codigo": orden.codigo,
                    "proveedor_id": orden.proveedor_id,
                    "estado": orden.estado,
                    "total": orden.total,
                    "moneda": orden.moneda,
                    "lineas": lineas,
                },
            )

            self._confirmar()
            return orden

        except Exception:
            self._rollback()
            raise

    def listar_ordenes(
        self,
        proveedor_id=None,
        estado=None,
        page=1,
        page_size=50,
    ):
        if page_size > 100:
            self._error(
                422,
                "El tamaño máximo de página es 100",
            )

        if estado is not None:
            estado = estado.strip().upper()

            if estado not in ESTADOS_ORDEN:
                self._error(
                    422,
                    "El estado de la orden no es válido",
                )

        ordenes = self.repositorio.listar_ordenes(
            proveedor_id=proveedor_id,
            estado=estado,
            page=page,
            page_size=page_size,
        )

        total = self.repositorio.contar_ordenes(
            proveedor_id=proveedor_id,
            estado=estado,
        )

        return {
            "items": ordenes,
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def obtener_orden(self, orden_id: int):
        orden = self._obtener_orden(orden_id)

        lineas = self.repositorio.listar_lineas_compra(
            orden_id
        )

        return {
            "orden": orden,
            "lineas": lineas,
        }

    # ==========================================
    # FLUJO DE APROBACIÓN
    # ==========================================

    def solicitar_aprobacion(
        self,
        orden_id: int,
        usuario_id: int,
    ):
        try:
            self._obtener_usuario_activo(usuario_id)

            orden = self._obtener_orden(orden_id)

            if orden.estado != "BORRADOR":
                self._error(
                    422,
                    "Solo se pueden enviar a aprobación órdenes en borrador",
                )

            lineas = self.repositorio.listar_lineas_compra(
                orden.id
            )

            if not lineas:
                self._error(
                    422,
                    "La orden debe tener al menos una línea",
                )

            antes = {"estado": orden.estado}

            orden.estado = "PENDIENTE_APROBACION"
            orden.version += 1

            self.repositorio.actualizar_orden(orden)

            self._guardar_historial(
                entidad="ORDEN_COMPRA",
                entidad_id=orden.id,
                accion="SOLICITUD_APROBACION",
                actor_id=usuario_id,
                antes=antes,
                despues={"estado": orden.estado},
            )

            self._confirmar()
            return orden

        except Exception:
            self._rollback()
            raise

    def aprobar_orden(
        self,
        orden_id: int,
        usuario_id: int,
        motivo=None,
    ):
        try:
            self._obtener_usuario_activo(usuario_id)

            orden = self._obtener_orden(orden_id)

            if orden.estado != "PENDIENTE_APROBACION":
                self._error(
                    422,
                    "La orden no está pendiente de aprobación",
                )

            if orden.solicitada_por == usuario_id:
                self._error(
                    403,
                    "El solicitante no puede aprobar su propia orden",
                )

            antes = {
                "estado": orden.estado,
                "aprobada_por": orden.aprobada_por,
            }

            orden.estado = "APROBADA"
            orden.aprobada_por = usuario_id
            orden.aprobada_en = self._ahora()
            orden.version += 1

            self.repositorio.actualizar_orden(orden)

            self._guardar_historial(
                entidad="ORDEN_COMPRA",
                entidad_id=orden.id,
                accion="APROBACION",
                actor_id=usuario_id,
                antes=antes,
                despues={
                    "estado": orden.estado,
                    "aprobada_por": usuario_id,
                    "aprobada_en": orden.aprobada_en,
                },
                motivo=motivo,
            )

            self._confirmar()
            return orden

        except Exception:
            self._rollback()
            raise

    def enviar_orden(
        self,
        orden_id: int,
        usuario_id: int,
        motivo=None,
    ):
        try:
            self._obtener_usuario_activo(usuario_id)

            orden = self._obtener_orden(orden_id)

            if orden.estado != "APROBADA":
                self._error(
                    422,
                    "Solo se pueden enviar órdenes aprobadas",
                )

            antes = {"estado": orden.estado}

            orden.estado = "ENVIADA"
            orden.enviada_en = self._ahora()
            orden.version += 1

            self.repositorio.actualizar_orden(orden)

            self._guardar_historial(
                entidad="ORDEN_COMPRA",
                entidad_id=orden.id,
                accion="ENVIO",
                actor_id=usuario_id,
                antes=antes,
                despues={
                    "estado": orden.estado,
                    "enviada_en": orden.enviada_en,
                },
                motivo=motivo,
            )

            self._confirmar()
            return orden

        except Exception:
            self._rollback()
            raise

    # ==========================================
    # CANCELACIÓN
    # ==========================================

    def cancelar_orden(
        self,
        orden_id: int,
        usuario_id: int,
        motivo: str,
    ):
        try:
            self._obtener_usuario_activo(usuario_id)

            orden = self._obtener_orden(orden_id)

            if orden.estado in {
                "RECIBIDA",
                "CANCELADA",
            }:
                self._error(
                    422,
                    "La orden no puede cancelarse en su estado actual",
                )

            lineas = self.repositorio.listar_lineas_compra(
                orden.id
            )

            antes = {
                "estado": orden.estado,
                "motivo_cancelacion": orden.motivo_cancelacion,
            }

            orden.estado = "CANCELADA"
            orden.motivo_cancelacion = motivo.strip()
            orden.version += 1

            self.repositorio.actualizar_orden(orden)

            self._guardar_historial(
                entidad="ORDEN_COMPRA",
                entidad_id=orden.id,
                accion="CANCELACION",
                actor_id=usuario_id,
                antes=antes,
                despues={
                    "estado": orden.estado,
                    "motivo_cancelacion": orden.motivo_cancelacion,
                    "cantidades_recibidas": [
                        {
                            "linea_id": linea.id,
                            "cantidad_recibida": linea.cantidad_recibida,
                        }
                        for linea in lineas
                    ],
                },
                motivo=motivo,
            )

            self._confirmar()
            return orden

        except Exception:
            self._rollback()
            raise

    # ==========================================
    # RECEPCIÓN DE INSUMOS
    # ==========================================

    def registrar_recepcion(
        self,
        datos,
        usuario_id: int,
    ):
        try:
            self._obtener_usuario_activo(usuario_id)

            # Idempotencia: un event_id no puede procesarse dos veces.
            existente = (
                self.repositorio.obtener_recepcion_por_event_id(
                    datos.event_id
                )
            )

            if existente is not None:
                return existente

            orden = self._obtener_orden(datos.orden_id)

            if orden.estado not in {
                "APROBADA",
                "ENVIADA",
                "RECIBIDA_PARCIAL",
            }:
                self._error(
                    422,
                    "La orden no está habilitada para recibir insumos",
                )

            if not datos.lineas:
                self._error(
                    422,
                    "La recepción debe contener al menos una línea",
                )

            lineas_orden = {
                linea.id: linea
                for linea in self.repositorio.listar_lineas_compra(
                    orden.id
                )
            }

            lineas_recepcion = []
            lineas_procesadas = set()
            cantidades_recibidas_solicitud = {}

            for item in datos.lineas:
                linea = lineas_orden.get(item.orden_linea_id)

                if linea is None:
                    self._error(
                        422,
                        "Una línea de recepción no pertenece a esta orden",
                    )

                if item.orden_linea_id in lineas_procesadas:
                    self._error(
                        422,
                        "Una línea de la orden no puede repetirse en la misma recepción",
                    )

                lineas_procesadas.add(item.orden_linea_id)

                recibida = _decimal(item.cantidad_recibida)
                aceptada = _decimal(item.cantidad_aceptada)
                cuarentena = _decimal(item.cantidad_cuarentena)

                if recibida <= 0:
                    self._error(
                        422,
                        "La cantidad recibida debe ser mayor que cero",
                    )

                if aceptada < 0 or cuarentena < 0:
                    self._error(
                        422,
                        "Las cantidades aceptada y en cuarentena no pueden ser negativas",
                    )

                if aceptada + cuarentena > recibida:
                    self._error(
                        422,
                        "Las cantidades aceptada y en cuarentena superan la recibida",
                    )

                restante = (
                    _decimal(linea.cantidad_ordenada)
                    - _decimal(linea.cantidad_recibida)
                )

                if restante < 0:
                    restante = Decimal("0")

                if aceptada > restante:
                    self._error(
                        422,
                        "La cantidad aceptada supera el saldo pendiente de la orden",
                    )

                if recibida > restante and not item.diferencia:
                    self._error(
                        422,
                        "El excedente recibido debe registrarse como SOBRANTE",
                    )

                if item.diferencia == "SOBRANTE":
                    excedente = recibida - restante

                    if cuarentena < excedente:
                        self._error(
                            422,
                            "El excedente debe permanecer en cuarentena",
                        )

                lineas_recepcion.append(
                    RecepcionInsumoLinea(
                        orden_linea_id=linea.id,
                        cantidad_recibida=recibida,
                        cantidad_aceptada=aceptada,
                        cantidad_cuarentena=cuarentena,
                        diferencia=item.diferencia,
                        motivo=item.motivo,
                        lote=item.lote,
                    )
                )

                cantidades_recibidas_solicitud[linea.id] = recibida

            recepcion = RecepcionInsumo(
                orden_id=orden.id,
                bodega_id=datos.bodega_id,
                event_id=datos.event_id,
                proveedor_documento=datos.proveedor_documento,
                fecha_recepcion=datos.fecha_recepcion,
                recibida_por=usuario_id,
                observacion=datos.observacion,
                estado="PENDIENTE_INTEGRACION",
                creado_en=self._ahora(),
            )

            self.repositorio.agregar_recepcion(recepcion)

            for linea_recepcion in lineas_recepcion:
                linea_recepcion.recepcion_id = recepcion.id

            self.repositorio.agregar_lineas_recepcion(
                lineas_recepcion
            )

            # Este campo conserva la cantidad física recibida,
            # no la cantidad aceptada.
            for linea_id, cantidad_recibida in (
                cantidades_recibidas_solicitud.items()
            ):
                linea = lineas_orden[linea_id]

                linea.cantidad_recibida = (
                    _decimal(linea.cantidad_recibida)
                    + cantidad_recibida
                )

                self.repositorio.actualizar_linea_compra(linea)

            # Solo las cantidades aceptadas se envían al módulo de inventario.
            payload = {
                "event_id": datos.event_id,
                "tipo": "ENTRADA_INSUMOS_COMPRA",
                "modulo_origen": "MOD-03",
                "modulo_destino": "MOD-02",
                "orden_id": orden.id,
                "orden_codigo": orden.codigo,
                "recepcion_id": recepcion.id,
                "bodega_id": datos.bodega_id,
                "fecha_recepcion": datos.fecha_recepcion,
                "actor_id": usuario_id,
                "lineas": [
                    {
                        "orden_linea_id": item.orden_linea_id,
                        "insumo_id": lineas_orden[
                            item.orden_linea_id
                        ].insumo_id,
                        "unidad_id": lineas_orden[
                            item.orden_linea_id
                        ].unidad_id,
                        "cantidad_aceptada": item.cantidad_aceptada,
                        "costo_unitario": lineas_orden[
                            item.orden_linea_id
                        ].costo_unitario,
                        "lote": item.lote,
                    }
                    for item in datos.lineas
                    if _decimal(item.cantidad_aceptada) > 0
                ],
            }

            evento = CompraOutbox(
                event_id=datos.event_id,
                tipo_evento="ENTRADA_INSUMOS_COMPRA",
                payload=json.dumps(
                    _json_seguro(payload),
                    ensure_ascii=False,
                ),
                estado="PENDIENTE",
                intentos=0,
                creado_en=self._ahora(),
            )

            self.repositorio.agregar_evento_outbox(evento)

            # El estado de la orden se calcula con el total aceptado
            # acumulado en todas las recepciones, no con el recibido físico.
            cantidades_aceptadas = (
                self.repositorio.sumar_cantidad_aceptada_por_linea(
                    orden.id
                )
            )

            todas_completas = True
            alguna_aceptada = False

            for linea in lineas_orden.values():
                cantidad_aceptada_acumulada = _decimal(
                    cantidades_aceptadas.get(linea.id, 0)
                )

                if cantidad_aceptada_acumulada > 0:
                    alguna_aceptada = True

                if cantidad_aceptada_acumulada < _decimal(
                    linea.cantidad_ordenada
                ):
                    todas_completas = False

            antes = {"estado": orden.estado}

            if todas_completas:
                orden.estado = "RECIBIDA"
            elif alguna_aceptada:
                orden.estado = "RECIBIDA_PARCIAL"

            orden.version += 1
            self.repositorio.actualizar_orden(orden)

            self._guardar_historial(
                entidad="RECEPCION",
                entidad_id=recepcion.id,
                accion="REGISTRO_RECEPCION",
                actor_id=usuario_id,
                despues={
                    "orden_id": orden.id,
                    "event_id": datos.event_id,
                    "estado": recepcion.estado,
                    "lineas": payload["lineas"],
                },
            )

            self._guardar_historial(
                entidad="ORDEN_COMPRA",
                entidad_id=orden.id,
                accion="ACTUALIZACION_RECEPCION",
                actor_id=usuario_id,
                antes=antes,
                despues={"estado": orden.estado},
            )

            self._confirmar()
            return recepcion

        except Exception:
            self._rollback()
            raise


    # ==========================================
    # CONSULTA DE RECEPCIONES
    # ==========================================

    def listar_recepciones(
        self,
        proveedor_id=None,
        estado=None,
        desde=None,
        hasta=None,
        page=1,
        page_size=50,
    ):
        if page_size > 100:
            self._error(
                422,
                "El tamaño máximo de página es 100",
            )

        if desde and hasta and desde > hasta:
            self._error(
                422,
                "La fecha inicial no puede ser posterior a la fecha final",
            )

        recepciones = self.repositorio.listar_recepciones(
            proveedor_id=proveedor_id,
            estado=estado,
            desde=desde,
            hasta=hasta,
            page=page,
            page_size=page_size,
        )

        total = self.repositorio.contar_recepciones(
            proveedor_id=proveedor_id,
            estado=estado,
            desde=desde,
            hasta=hasta,
        )

        return {
            "items": recepciones,
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def obtener_recepcion(self, recepcion_id: int):
        recepcion = (
            self.repositorio.obtener_recepcion_por_id(
                recepcion_id
            )
        )

        if recepcion is None:
            self._error(
                404,
                "La recepción no existe",
            )

        lineas = self.repositorio.listar_lineas_recepcion(
            recepcion.id
        )

        return {
            "recepcion": recepcion,
            "lineas": lineas,
        }

    # ==========================================
    # HISTORIAL
    # ==========================================

    def consultar_historial(
        self,
        entidad: str,
        entidad_id: int,
    ):
        entidad = entidad.strip().upper()

        if entidad not in {
            "PROVEEDOR",
            "ORDEN_COMPRA",
            "RECEPCION",
        }:
            self._error(
                422,
                "El tipo de entidad no es válido",
            )

        return self.repositorio.listar_historial(
            entidad,
            entidad_id,
        )

    # ==========================================
    # EVENTOS DE INTEGRACIÓN
    # ==========================================

    def listar_eventos_pendientes(
        self,
        limite: int = 100,
    ):
        if limite < 1 or limite > 100:
            self._error(
                422,
                "El límite debe estar entre 1 y 100",
            )

        return self.repositorio.listar_eventos_pendientes(
            limite
        )
