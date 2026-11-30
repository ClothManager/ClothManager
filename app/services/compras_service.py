
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4
import json

from fastapi import HTTPException, status

from app.domain.compras import (
    Bodega,
    Insumo,
    ProveedorInsumo,
    OrdenCompraInsumo,
    OrdenCompraLinea,
    RecepcionInsumo,
    RecepcionInsumoLinea,
    CompraHistorial,
    CompraOutbox,
    ExistenciaInsumo,
    MovimientoBodegaCompra,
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

    def _obtener_bodega_activa(self, bodega_id: int):
        """Obtiene una bodega y verifica que pueda recibir inventario."""
        if bodega_id is None or int(bodega_id) <= 0:
            self._error(422, "Debe indicar una bodega válida")

        bodega = self.repositorio.db.get(Bodega, int(bodega_id))

        if bodega is None:
            self._error(404, "La bodega indicada no existe")

        if str(bodega.estado).upper() != "ACTIVO":
            self._error(422, "No se pueden registrar recepciones en una bodega inactiva")

        return bodega

    # ==========================================
    # HU-026 - GESTIÓN DE BODEGAS
    # ==========================================

    def crear_bodega(self, datos, usuario_id: int):
        """Crea una bodega. Las bodegas se desactivan, no se eliminan."""
        try:
            self._obtener_usuario_activo(usuario_id)
            db = self.repositorio.db

            codigo = str(datos.codigo).strip().upper()
            nombre = str(datos.nombre).strip()
            ubicacion = (
                str(datos.ubicacion).strip()
                if getattr(datos, "ubicacion", None) is not None
                else None
            )

            if not codigo or not nombre:
                self._error(422, "El código y el nombre de la bodega son obligatorios")

            existente = (
                db.query(Bodega)
                .filter(Bodega.codigo == codigo)
                .first()
            )
            if existente is not None:
                self._error(409, "Ya existe una bodega con ese código")

            bodega = Bodega(
                codigo=codigo,
                nombre=nombre,
                ubicacion=ubicacion,
                estado="ACTIVO",
                creado_por=usuario_id,
                creado_en=self._ahora(),
                actualizado_en=self._ahora(),
            )
            db.add(bodega)
            db.flush()

            self._guardar_historial(
                entidad="BODEGA",
                entidad_id=bodega.id,
                accion="CREACION",
                actor_id=usuario_id,
                despues={
                    "codigo": bodega.codigo,
                    "nombre": bodega.nombre,
                    "ubicacion": bodega.ubicacion,
                    "estado": bodega.estado,
                },
            )
            self._confirmar()
            return bodega
        except Exception:
            self._rollback()
            raise

    def listar_bodegas(
        self,
        estado: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ):
        if page < 1 or page_size < 1 or page_size > 100:
            self._error(422, "La paginación debe estar entre 1 y 100 registros")

        consulta = self.repositorio.db.query(Bodega)
        if estado is not None:
            estado = estado.strip().upper()
            if estado not in ESTADOS_PROVEEDOR:
                self._error(422, "El estado de la bodega debe ser ACTIVO o INACTIVO")
            consulta = consulta.filter(Bodega.estado == estado)

        total = consulta.count()
        items = (
            consulta.order_by(Bodega.nombre.asc(), Bodega.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def obtener_bodega(self, bodega_id: int):
        bodega = self.repositorio.db.get(Bodega, bodega_id)
        if bodega is None:
            self._error(404, "La bodega no existe")
        return bodega

    def actualizar_bodega(
        self,
        bodega_id: int,
        datos,
        usuario_id: int,
    ):
        try:
            self._obtener_usuario_activo(usuario_id)
            bodega = self.obtener_bodega(bodega_id)
            cambios = datos.model_dump(exclude_unset=True)

            permitidos = {"nombre", "ubicacion", "estado"}
            no_permitidos = set(cambios) - permitidos
            if no_permitidos:
                self._error(422, "No se permite modificar el código ni otros campos de la bodega")

            antes = {
                "codigo": bodega.codigo,
                "nombre": bodega.nombre,
                "ubicacion": bodega.ubicacion,
                "estado": bodega.estado,
            }

            for campo, valor in cambios.items():
                if isinstance(valor, str):
                    valor = valor.strip()
                setattr(bodega, campo, valor)

            if not bodega.nombre:
                self._error(422, "El nombre de la bodega es obligatorio")
            if bodega.estado not in {"ACTIVO", "INACTIVO"}:
                self._error(422, "El estado de la bodega debe ser ACTIVO o INACTIVO")

            bodega.actualizado_en = self._ahora()
            self.repositorio.db.add(bodega)
            self.repositorio.db.flush()

            despues = {
                "codigo": bodega.codigo,
                "nombre": bodega.nombre,
                "ubicacion": bodega.ubicacion,
                "estado": bodega.estado,
            }
            self._guardar_historial(
                entidad="BODEGA",
                entidad_id=bodega.id,
                accion="ACTUALIZACION",
                actor_id=usuario_id,
                antes=antes,
                despues=despues,
            )
            self._confirmar()
            return bodega
        except Exception:
            self._rollback()
            raise

    def desactivar_bodega(self, bodega_id: int, usuario_id: int):
        """Desactivación lógica; conserva movimientos y trazabilidad."""
        try:
            self._obtener_usuario_activo(usuario_id)
            bodega = self.obtener_bodega(bodega_id)

            if bodega.estado == "INACTIVO":
                self._error(409, "La bodega ya se encuentra inactiva")

            antes = {"estado": bodega.estado}
            bodega.estado = "INACTIVO"
            bodega.actualizado_en = self._ahora()
            self.repositorio.db.add(bodega)
            self.repositorio.db.flush()

            self._guardar_historial(
                entidad="BODEGA",
                entidad_id=bodega.id,
                accion="DESACTIVACION",
                actor_id=usuario_id,
                antes=antes,
                despues={"estado": bodega.estado},
            )
            self._confirmar()
            return bodega
        except Exception:
            self._rollback()
            raise

    # ==========================================
    # HU-026 - CONSULTA DE EXISTENCIAS
    # ==========================================

    def listar_existencias(
        self,
        bodega_id: int | None = None,
        insumo_id: int | None = None,
        page: int = 1,
        page_size: int = 50,
    ):
        """Consulta existencias agrupadas por registro físico de bodega."""
        if page < 1 or page_size < 1 or page_size > 100:
            self._error(422, "La paginación debe estar entre 1 y 100 registros")

        db = self.repositorio.db
        consulta = db.query(ExistenciaInsumo)

        if bodega_id is not None:
            if db.get(Bodega, bodega_id) is None:
                self._error(404, "La bodega indicada no existe")
            consulta = consulta.filter(ExistenciaInsumo.bodega_id == bodega_id)

        if insumo_id is not None:
            consulta = consulta.filter(ExistenciaInsumo.insumo_id == insumo_id)

        total = consulta.count()
        items = (
            consulta.order_by(
                ExistenciaInsumo.bodega_id.asc(),
                ExistenciaInsumo.insumo_id.asc(),
                ExistenciaInsumo.unidad_medida_id.asc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def obtener_existencia(
        self,
        bodega_id: int,
        insumo_id: int,
        unidad_id: int,
    ):
        db = self.repositorio.db
        if db.get(Bodega, bodega_id) is None:
            self._error(404, "La bodega indicada no existe")

        existencia = (
            db.query(ExistenciaInsumo)
            .filter(
                ExistenciaInsumo.bodega_id == bodega_id,
                ExistenciaInsumo.insumo_id == insumo_id,
                ExistenciaInsumo.unidad_medida_id == unidad_id,
            )
            .first()
        )
        if existencia is None:
            self._error(404, "No existe una existencia para esos criterios")
        return existencia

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

            # Normalizar la fecha para evitar comparaciones entre
            # fechas con y sin zona horaria.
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

            # La sesión SQLAlchemy pertenece al repositorio.
            db = self.repositorio.db

            for item in datos.lineas:
                # ======================================
                # VALIDAR QUE EL INSUMO EXISTA Y ESTÉ ACTIVO
                # ======================================

                insumo = db.get(
                    Insumo,
                    item.insumo_id,
                )

                if insumo is None:
                    self._error(
                        422,
                        f"El insumo ID {item.insumo_id} no existe",
                    )

                if not insumo.activo:
                    self._error(
                        422,
                        f"El insumo {insumo.codigo} se encuentra inactivo",
                    )

                # ======================================
                # VALIDAR UNIDAD DE MEDIDA DEL CATÁLOGO
                # ======================================

                if insumo.unidad_medida_id != item.unidad_id:
                    self._error(
                        422,
                        (
                            "La unidad de medida seleccionada no corresponde "
                            f"al insumo {insumo.codigo}. "
                            f"Unidad esperada: {insumo.unidad_medida_id}."
                        ),
                    )

                # ======================================
                # VALIDAR LOS DATOS SNAPSHOT
                # ======================================

                if item.codigo_snapshot.strip() != insumo.codigo:
                    self._error(
                        422,
                        "El código del insumo no coincide con el catálogo",
                    )

                if item.nombre_snapshot.strip() != insumo.nombre:
                    self._error(
                        422,
                        "El nombre del insumo no coincide con el catálogo",
                    )

                # ======================================
                # VALIDAR CANTIDAD Y COSTO
                # ======================================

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

                # Los datos descriptivos se toman del catálogo,
                # no de valores arbitrarios enviados por el cliente.
                lineas.append(
                    {
                        "insumo_id": insumo.id,
                        "codigo_snapshot": insumo.codigo,
                        "nombre_snapshot": insumo.nombre,
                        "unidad_id": insumo.unidad_medida_id,
                        "cantidad_ordenada": cantidad,
                        "cantidad_recibida": Decimal("0"),
                        "costo_unitario": costo,
                        "subtotal": subtotal,
                    }
                )

            # ======================================
            # GENERAR CÓDIGO DE ORDEN
            # ======================================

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

            # ======================================
            # REGISTRAR LÍNEAS DE COMPRA
            # ======================================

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

            # ======================================
            # HISTORIAL
            # ======================================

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

            # La recepción siempre debe quedar asociada a una bodega activa.
            bodega = self._obtener_bodega_activa(datos.bodega_id)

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
                bodega_id=bodega.id,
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
                "bodega_id": bodega.id,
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

    def procesar_eventos_pendientes(
        self,
        limite: int = 100,
    ):
        """Integra las recepciones de compras con el inventario.

        Solo ingresa cantidades aceptadas. La restricción única sobre
        recepcion_linea_id impide registrar dos movimientos para la misma
        línea de recepción.
        """
        if limite < 1 or limite > 100:
            self._error(422, "El límite debe estar entre 1 y 100")

        db = self.repositorio.db
        eventos = self.repositorio.listar_eventos_pendientes(limite)
        event_ids = [evento.event_id for evento in eventos]

        resultados = {"procesados": 0, "errores": 0, "resultados": []}

        for event_id in event_ids:
            try:
                evento = self.repositorio.obtener_evento_outbox(event_id)
                if evento is None or evento.estado != "PENDIENTE":
                    continue

                if evento.tipo_evento != "ENTRADA_INSUMOS_COMPRA":
                    raise ValueError(
                        f"Tipo de evento no soportado: {evento.tipo_evento}"
                    )

                payload = json.loads(evento.payload)
                if payload.get("event_id") != evento.event_id:
                    raise ValueError("El event_id del payload no coincide")

                recepcion_id = int(payload["recepcion_id"])
                orden_id = int(payload["orden_id"])
                actor_id = int(payload["actor_id"])
                bodega_id = int(payload["bodega_id"])

                recepcion = db.get(RecepcionInsumo, recepcion_id)
                if recepcion is None:
                    raise ValueError(f"No existe la recepción {recepcion_id}")
                if recepcion.event_id != evento.event_id:
                    raise ValueError(
                        "La recepción no corresponde al evento de integración"
                    )

                if recepcion.bodega_id != bodega_id:
                    raise ValueError(
                        "La bodega del evento no coincide con la bodega de la recepción"
                    )

                bodega = db.get(Bodega, bodega_id)
                if bodega is None:
                    raise ValueError(
                        f"No existe la bodega {bodega_id} asociada a la recepción"
                    )

                orden = db.get(OrdenCompraInsumo, orden_id)
                if orden is None or recepcion.orden_id != orden_id:
                    raise ValueError(
                        "La orden indicada no corresponde a la recepción"
                    )

                usuario = self._obtener_usuario_activo(actor_id)

                lineas_recepcion = (
                    db.query(RecepcionInsumoLinea)
                    .filter(
                        RecepcionInsumoLinea.recepcion_id == recepcion.id
                    )
                    .all()
                )
                lineas_por_orden = {
                    linea.orden_linea_id: linea for linea in lineas_recepcion
                }

                lineas_payload = payload.get("lineas", [])
                if not isinstance(lineas_payload, list):
                    raise ValueError("El listado de líneas del evento no es válido")

                movimientos_creados = 0
                cantidad_ingresada_total = Decimal("0")
                lineas_evento_procesadas = set()

                for item in lineas_payload:
                    orden_linea_id = int(item["orden_linea_id"])

                    if orden_linea_id in lineas_evento_procesadas:
                        raise ValueError(
                            f"La línea de orden {orden_linea_id} está duplicada en el evento"
                        )
                    lineas_evento_procesadas.add(orden_linea_id)
                    linea_recepcion = lineas_por_orden.get(orden_linea_id)
                    if linea_recepcion is None:
                        raise ValueError(
                            "No se encontró la línea de recepción para la línea "
                            f"de orden {orden_linea_id}"
                        )

                    cantidad_aceptada = _decimal(
                        item.get("cantidad_aceptada")
                    )
                    if cantidad_aceptada <= 0:
                        continue

                    if cantidad_aceptada != _decimal(
                        linea_recepcion.cantidad_aceptada
                    ):
                        raise ValueError(
                            "La cantidad aceptada del evento no coincide con "
                            "la cantidad registrada en la recepción"
                        )

                    # Si el movimiento existe, no se vuelve a sumar stock.
                    movimiento_existente = (
                        db.query(MovimientoBodegaCompra)
                        .filter(
                            MovimientoBodegaCompra.recepcion_linea_id
                            == linea_recepcion.id
                        )
                        .first()
                    )
                    if movimiento_existente is not None:
                        continue

                    insumo_id = int(item["insumo_id"])
                    unidad_id = int(item["unidad_id"])
                    linea_orden = db.get(OrdenCompraLinea, orden_linea_id)

                    if linea_orden is None or linea_orden.orden_id != orden.id:
                        raise ValueError(
                            "La línea no pertenece a la orden indicada"
                        )
                    if (
                        linea_orden.insumo_id != insumo_id
                        or linea_orden.unidad_id != unidad_id
                    ):
                        raise ValueError(
                            "El insumo o la unidad no coinciden con la línea "
                            "original de la orden"
                        )

                    existencia = (
                        db.query(ExistenciaInsumo)
                        .filter(
                            ExistenciaInsumo.insumo_id == insumo_id,
                            ExistenciaInsumo.unidad_medida_id == unidad_id,
                            ExistenciaInsumo.bodega_id == bodega_id,
                        )
                        .with_for_update()
                        .first()
                    )
                    if existencia is None:
                        existencia = ExistenciaInsumo(
                            insumo_id=insumo_id,
                            unidad_medida_id=unidad_id,
                            bodega_id=bodega_id,
                            cantidad_disponible=Decimal("0"),
                            actualizado_en=self._ahora(),
                        )
                        db.add(existencia)
                        db.flush()

                    existencia.cantidad_disponible = (
                        _decimal(existencia.cantidad_disponible)
                        + cantidad_aceptada
                    )
                    existencia.actualizado_en = self._ahora()
                    db.add(existencia)

                    movimiento = MovimientoBodegaCompra(
                        tipo_movimiento="ENTRADA",
                        bodega_id=bodega_id,
                        orden_id=orden.id,
                        recepcion_id=recepcion.id,
                        recepcion_linea_id=linea_recepcion.id,
                        insumo_id=insumo_id,
                        cantidad=cantidad_aceptada,
                        unidad_medida_id=unidad_id,
                        fecha_hora=recepcion.fecha_recepcion,
                        usuario_id=usuario.id,
                    )
                    db.add(movimiento)
                    db.flush()

                    movimientos_creados += 1
                    cantidad_ingresada_total += cantidad_aceptada

                # Existencias, movimientos, recepción y evento se confirman
                # en una sola transacción.
                recepcion.estado = "CONFIRMADA"
                evento.estado = "PROCESADO"
                evento.procesado_en = self._ahora()
                db.add(recepcion)
                db.add(evento)

                self._guardar_historial(
                    entidad="RECEPCION",
                    entidad_id=recepcion.id,
                    accion="INTEGRACION_INVENTARIO",
                    actor_id=usuario.id,
                    despues={
                        "event_id": evento.event_id,
                        "estado": recepcion.estado,
                        "movimientos_creados": movimientos_creados,
                        "cantidad_ingresada": cantidad_ingresada_total,
                    },
                )
                self._confirmar()

                resultados["procesados"] += 1
                resultados["resultados"].append({
                    "event_id": event_id,
                    "estado": "PROCESADO",
                    "movimientos_creados": movimientos_creados,
                    "cantidad_ingresada": str(cantidad_ingresada_total),
                })

            except Exception as exc:
                # Ningún incremento parcial sobrevive a un error.
                self._rollback()

                # Se registra el fallo en una transacción separada.
                try:
                    evento_error = self.repositorio.obtener_evento_outbox(
                        event_id
                    )
                    if evento_error is not None:
                        evento_error.intentos = int(
                            evento_error.intentos or 0
                        ) + 1
                        evento_error.estado = "ERROR"
                        db.add(evento_error)

                        try:
                            payload_error = json.loads(evento_error.payload)
                            recepcion_error = db.get(
                                RecepcionInsumo,
                                int(payload_error["recepcion_id"]),
                            )
                            if recepcion_error is not None:
                                recepcion_error.estado = "ERROR_INTEGRACION"
                                db.add(recepcion_error)
                        except (KeyError, TypeError, ValueError,
                                json.JSONDecodeError):
                            pass

                        self._confirmar()
                except Exception:
                    self._rollback()

                resultados["errores"] += 1
                resultados["resultados"].append({
                    "event_id": event_id,
                    "estado": "ERROR",
                    "detalle": str(exc),
                })

        return resultados
