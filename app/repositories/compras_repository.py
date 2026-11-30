
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.domain.compras import (
    Bodega,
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


class ComprasRepository:
    """
    Acceso a datos del módulo de compras e insumos - HU-026.

    Gestiona consultas, inserciones y actualizaciones de:
    - Proveedores de insumos.
    - Órdenes de compra.
    - Líneas de órdenes.
    - Recepciones de insumos.
    - Historial de compras.
    - Eventos pendientes de integración (Outbox).

    Las reglas de negocio, permisos, transiciones de estado,
    idempotencia y validaciones de inventario deben implementarse
    en ComprasService.
    """

    def __init__(self, db: Session):
        self.db = db

    # ==========================================
    # BODEGAS
    # ==========================================

    def obtener_bodega_por_id(self, bodega_id: int) -> Bodega | None:
        return self.db.get(Bodega, bodega_id)

    def obtener_bodega_por_codigo(self, codigo: str) -> Bodega | None:
        return (
            self.db.query(Bodega)
            .filter(Bodega.codigo == codigo.strip().upper())
            .first()
        )

    def listar_bodegas(
        self,
        estado: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> list[Bodega]:
        consulta = self.db.query(Bodega)
        if estado:
            consulta = consulta.filter(Bodega.estado == estado.strip().upper())
        return (
            consulta.order_by(Bodega.nombre.asc(), Bodega.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )

    def contar_bodegas(self, estado: str | None = None) -> int:
        consulta = self.db.query(func.count(Bodega.id))
        if estado:
            consulta = consulta.filter(Bodega.estado == estado.strip().upper())
        return consulta.scalar() or 0

    def agregar_bodega(self, bodega: Bodega) -> Bodega:
        self.db.add(bodega)
        self.db.flush()
        return bodega

    def actualizar_bodega(self, bodega: Bodega) -> Bodega:
        self.db.add(bodega)
        self.db.flush()
        return bodega

    # ==========================================
    # EXISTENCIAS Y MOVIMIENTOS DE BODEGA
    # ==========================================

    def obtener_existencia(
        self,
        bodega_id: int,
        insumo_id: int,
        unidad_id: int,
    ) -> ExistenciaInsumo | None:
        return (
            self.db.query(ExistenciaInsumo)
            .filter(
                ExistenciaInsumo.bodega_id == bodega_id,
                ExistenciaInsumo.insumo_id == insumo_id,
                ExistenciaInsumo.unidad_medida_id == unidad_id,
            )
            .first()
        )

    def listar_existencias(
        self,
        bodega_id: int | None = None,
        insumo_id: int | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> list[ExistenciaInsumo]:
        consulta = self.db.query(ExistenciaInsumo)
        if bodega_id is not None:
            consulta = consulta.filter(ExistenciaInsumo.bodega_id == bodega_id)
        if insumo_id is not None:
            consulta = consulta.filter(ExistenciaInsumo.insumo_id == insumo_id)
        return (
            consulta.order_by(
                ExistenciaInsumo.bodega_id.asc(),
                ExistenciaInsumo.insumo_id.asc(),
                ExistenciaInsumo.unidad_medida_id.asc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )

    def contar_existencias(
        self,
        bodega_id: int | None = None,
        insumo_id: int | None = None,
    ) -> int:
        consulta = self.db.query(func.count(ExistenciaInsumo.id))
        if bodega_id is not None:
            consulta = consulta.filter(ExistenciaInsumo.bodega_id == bodega_id)
        if insumo_id is not None:
            consulta = consulta.filter(ExistenciaInsumo.insumo_id == insumo_id)
        return consulta.scalar() or 0

    def agregar_existencia(self, existencia: ExistenciaInsumo) -> ExistenciaInsumo:
        self.db.add(existencia)
        self.db.flush()
        return existencia

    def actualizar_existencia(
        self,
        existencia: ExistenciaInsumo,
    ) -> ExistenciaInsumo:
        self.db.add(existencia)
        self.db.flush()
        return existencia

    def obtener_movimiento_por_linea_recepcion(
        self,
        recepcion_linea_id: int,
    ) -> MovimientoBodegaCompra | None:
        return (
            self.db.query(MovimientoBodegaCompra)
            .filter(
                MovimientoBodegaCompra.recepcion_linea_id == recepcion_linea_id
            )
            .first()
        )

    def listar_movimientos_bodega(
        self,
        bodega_id: int | None = None,
        insumo_id: int | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> list[MovimientoBodegaCompra]:
        consulta = self.db.query(MovimientoBodegaCompra)
        if bodega_id is not None:
            consulta = consulta.filter(MovimientoBodegaCompra.bodega_id == bodega_id)
        if insumo_id is not None:
            consulta = consulta.filter(MovimientoBodegaCompra.insumo_id == insumo_id)
        return (
            consulta.order_by(
                MovimientoBodegaCompra.fecha_hora.desc(),
                MovimientoBodegaCompra.id.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )

    # ==========================================
    # CONSULTAS DE PROVEEDORES
    # ==========================================

    def obtener_proveedor_por_id(
        self,
        proveedor_id: int,
    ) -> ProveedorInsumo | None:
        return self.db.get(ProveedorInsumo, proveedor_id)

    def obtener_proveedor_por_codigo(
        self,
        codigo: str,
    ) -> ProveedorInsumo | None:
        return (
            self.db.query(ProveedorInsumo)
            .filter(ProveedorInsumo.codigo == codigo.strip().upper())
            .first()
        )

    def listar_proveedores(
        self,
        estado: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> list[ProveedorInsumo]:
        consulta = self.db.query(ProveedorInsumo)

        if estado:
            consulta = consulta.filter(
                ProveedorInsumo.estado == estado.strip().upper()
            )

        return (
            consulta
            .order_by(ProveedorInsumo.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )

    def contar_proveedores(
        self,
        estado: str | None = None,
    ) -> int:
        consulta = self.db.query(func.count(ProveedorInsumo.id))

        if estado:
            consulta = consulta.filter(
                ProveedorInsumo.estado == estado.strip().upper()
            )

        return consulta.scalar() or 0

    # ==========================================
    # INSERCIONES Y ACTUALIZACIONES DE PROVEEDORES
    # ==========================================

    def agregar_proveedor(
        self,
        proveedor: ProveedorInsumo,
    ) -> ProveedorInsumo:
        self.db.add(proveedor)
        self.db.flush()
        return proveedor

    def actualizar_proveedor(
        self,
        proveedor: ProveedorInsumo,
    ) -> ProveedorInsumo:
        self.db.add(proveedor)
        self.db.flush()
        return proveedor

    # ==========================================
    # CONSULTAS DE ÓRDENES DE COMPRA
    # ==========================================

    def obtener_orden_por_id(
        self,
        orden_id: int,
    ) -> OrdenCompraInsumo | None:
        return self.db.get(OrdenCompraInsumo, orden_id)

    def obtener_orden_por_codigo(
        self,
        codigo: str,
    ) -> OrdenCompraInsumo | None:
        return (
            self.db.query(OrdenCompraInsumo)
            .filter(OrdenCompraInsumo.codigo == codigo)
            .first()
        )

    def listar_ordenes(
        self,
        proveedor_id: int | None = None,
        estado: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> list[OrdenCompraInsumo]:
        consulta = self.db.query(OrdenCompraInsumo)

        if proveedor_id is not None:
            consulta = consulta.filter(
                OrdenCompraInsumo.proveedor_id == proveedor_id
            )

        if estado:
            consulta = consulta.filter(
                OrdenCompraInsumo.estado == estado.strip().upper()
            )

        return (
            consulta
            .order_by(OrdenCompraInsumo.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )

    def contar_ordenes(
        self,
        proveedor_id: int | None = None,
        estado: str | None = None,
    ) -> int:
        consulta = self.db.query(func.count(OrdenCompraInsumo.id))

        if proveedor_id is not None:
            consulta = consulta.filter(
                OrdenCompraInsumo.proveedor_id == proveedor_id
            )

        if estado:
            consulta = consulta.filter(
                OrdenCompraInsumo.estado == estado.strip().upper()
            )

        return consulta.scalar() or 0

    # ==========================================
    # CONSULTAS DE LÍNEAS DE COMPRA
    # ==========================================

    def obtener_linea_compra(
        self,
        linea_id: int,
    ) -> OrdenCompraLinea | None:
        return self.db.get(OrdenCompraLinea, linea_id)

    def listar_lineas_compra(
        self,
        orden_id: int,
    ) -> list[OrdenCompraLinea]:
        return (
            self.db.query(OrdenCompraLinea)
            .filter(OrdenCompraLinea.orden_id == orden_id)
            .order_by(OrdenCompraLinea.id.asc())
            .all()
        )

    # ==========================================
    # INSERCIONES DE ÓRDENES Y LÍNEAS
    # ==========================================

    def agregar_orden(
        self,
        orden: OrdenCompraInsumo,
    ) -> OrdenCompraInsumo:
        self.db.add(orden)
        self.db.flush()
        return orden

    def agregar_linea_compra(
        self,
        linea: OrdenCompraLinea,
    ) -> OrdenCompraLinea:
        self.db.add(linea)
        self.db.flush()
        return linea

    def agregar_lineas_compra(
        self,
        lineas: list[OrdenCompraLinea],
    ) -> list[OrdenCompraLinea]:
        if not lineas:
            return []

        self.db.add_all(lineas)
        self.db.flush()
        return lineas

    def actualizar_orden(
        self,
        orden: OrdenCompraInsumo,
    ) -> OrdenCompraInsumo:
        self.db.add(orden)
        self.db.flush()
        return orden

    def actualizar_linea_compra(
        self,
        linea: OrdenCompraLinea,
    ) -> OrdenCompraLinea:
        self.db.add(linea)
        self.db.flush()
        return linea

    # ==========================================
    # CONSULTAS DE RECEPCIONES
    # ==========================================

    def obtener_recepcion_por_id(
        self,
        recepcion_id: int,
    ) -> RecepcionInsumo | None:
        return self.db.get(RecepcionInsumo, recepcion_id)

    def obtener_recepcion_por_event_id(
        self,
        event_id: str,
    ) -> RecepcionInsumo | None:
        return (
            self.db.query(RecepcionInsumo)
            .filter(RecepcionInsumo.event_id == event_id)
            .first()
        )

    def listar_recepciones(
        self,
        proveedor_id: int | None = None,
        estado: str | None = None,
        desde: datetime | None = None,
        hasta: datetime | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> list[RecepcionInsumo]:
        consulta = self.db.query(RecepcionInsumo)

        if proveedor_id is not None:
            consulta = consulta.join(
                OrdenCompraInsumo,
                OrdenCompraInsumo.id == RecepcionInsumo.orden_id,
            ).filter(
                OrdenCompraInsumo.proveedor_id == proveedor_id
            )

        if estado:
            consulta = consulta.filter(
                RecepcionInsumo.estado == estado.strip().upper()
            )

        if desde is not None:
            consulta = consulta.filter(
                RecepcionInsumo.fecha_recepcion >= desde
            )

        if hasta is not None:
            consulta = consulta.filter(
                RecepcionInsumo.fecha_recepcion <= hasta
            )

        return (
            consulta
            .order_by(RecepcionInsumo.fecha_recepcion.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )

    def contar_recepciones(
        self,
        proveedor_id: int | None = None,
        estado: str | None = None,
        desde: datetime | None = None,
        hasta: datetime | None = None,
    ) -> int:
        consulta = self.db.query(
            func.count(RecepcionInsumo.id)
        )

        if proveedor_id is not None:
            consulta = consulta.join(
                OrdenCompraInsumo,
                OrdenCompraInsumo.id == RecepcionInsumo.orden_id,
            ).filter(
                OrdenCompraInsumo.proveedor_id == proveedor_id
            )

        if estado:
            consulta = consulta.filter(
                RecepcionInsumo.estado == estado.strip().upper()
            )

        if desde is not None:
            consulta = consulta.filter(
                RecepcionInsumo.fecha_recepcion >= desde
            )

        if hasta is not None:
            consulta = consulta.filter(
                RecepcionInsumo.fecha_recepcion <= hasta
            )

        return consulta.scalar() or 0

    # ==========================================
    # CONSULTAS DE LÍNEAS DE RECEPCIÓN
    # ==========================================

    def listar_lineas_recepcion(
        self,
        recepcion_id: int,
    ) -> list[RecepcionInsumoLinea]:
        return (
            self.db.query(RecepcionInsumoLinea)
            .filter(
                RecepcionInsumoLinea.recepcion_id == recepcion_id
            )
            .order_by(RecepcionInsumoLinea.id.asc())
            .all()
        )

    def sumar_cantidad_aceptada_por_linea(
        self,
        orden_id: int,
    ) -> dict[int, Decimal]:
        """
        Suma las cantidades aceptadas de todas las recepciones
        asociadas a cada línea de una orden de compra.

        No incluye cantidades en cuarentena ni cantidades rechazadas.
        """
        resultados = (
            self.db.query(
                RecepcionInsumoLinea.orden_linea_id,
                func.coalesce(
                    func.sum(RecepcionInsumoLinea.cantidad_aceptada),
                    0,
                ).label("total_aceptado"),
            )
            .join(
                RecepcionInsumo,
                RecepcionInsumo.id == RecepcionInsumoLinea.recepcion_id,
            )
            .filter(
                RecepcionInsumo.orden_id == orden_id
            )
            .group_by(
                RecepcionInsumoLinea.orden_linea_id
            )
            .all()
        )

        return {
            linea_id: Decimal(str(total_aceptado))
            for linea_id, total_aceptado in resultados
        }

    # ==========================================
    # INSERCIONES DE RECEPCIONES
    # ==========================================

    def agregar_recepcion(
        self,
        recepcion: RecepcionInsumo,
    ) -> RecepcionInsumo:
        self.db.add(recepcion)
        self.db.flush()
        return recepcion

    def agregar_linea_recepcion(
        self,
        linea: RecepcionInsumoLinea,
    ) -> RecepcionInsumoLinea:
        self.db.add(linea)
        self.db.flush()
        return linea

    def agregar_lineas_recepcion(
        self,
        lineas: list[RecepcionInsumoLinea],
    ) -> list[RecepcionInsumoLinea]:
        if not lineas:
            return []

        self.db.add_all(lineas)
        self.db.flush()
        return lineas

    # ==========================================
    # ACTUALIZACIONES DE RECEPCIONES
    # ==========================================

    def actualizar_recepcion(
        self,
        recepcion: RecepcionInsumo,
    ) -> RecepcionInsumo:
        self.db.add(recepcion)
        self.db.flush()
        return recepcion

    # ==========================================
    # HISTORIAL DE COMPRAS
    # ==========================================

    def agregar_historial(
        self,
        historial: CompraHistorial,
    ) -> CompraHistorial:
        self.db.add(historial)
        self.db.flush()
        return historial

    def listar_historial(
        self,
        entidad: str,
        entidad_id: int,
    ) -> list[CompraHistorial]:
        return (
            self.db.query(CompraHistorial)
            .filter(
                CompraHistorial.entidad == entidad,
                CompraHistorial.entidad_id == entidad_id,
            )
            .order_by(
                CompraHistorial.fecha.desc(),
                CompraHistorial.id.desc(),
            )
            .all()
        )

    # ==========================================
    # OUTBOX - INTEGRACIÓN MOD-02 / MOD-09
    # ==========================================

    def agregar_evento_outbox(
        self,
        evento: CompraOutbox,
    ) -> CompraOutbox:
        self.db.add(evento)
        self.db.flush()
        return evento

    def obtener_evento_outbox(
        self,
        event_id: str,
    ) -> CompraOutbox | None:
        return (
            self.db.query(CompraOutbox)
            .filter(CompraOutbox.event_id == event_id)
            .first()
        )

    def listar_eventos_pendientes(
        self,
        limite: int = 100,
    ) -> list[CompraOutbox]:
        return (
            self.db.query(CompraOutbox)
            .filter(CompraOutbox.estado == "PENDIENTE")
            .order_by(
                CompraOutbox.creado_en.asc(),
                CompraOutbox.id.asc(),
            )
            .limit(limite)
            .all()
        )

    def actualizar_evento_outbox(
        self,
        evento: CompraOutbox,
    ) -> CompraOutbox:
        self.db.add(evento)
        self.db.flush()
        return evento

    # ==========================================
    # TRANSACCIONES
    # ==========================================

    def guardar_cambios(self) -> None:
        self.db.commit()

    def deshacer_cambios(self) -> None:
        self.db.rollback()
