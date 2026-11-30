
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Table,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, engine


# ============================================================
# MODELO REFLEJADO: CATÁLOGO DE INSUMOS EXISTENTE (MOD-09)
# ============================================================
# La tabla `insumos` ya existe físicamente en dev.db.
# Se refleja su estructura real para registrarla en Base.metadata
# sin inventar columnas, restricciones ni valores por defecto.
# Esto permite resolver las ForeignKey("insumos.id") de HU-026.

class Insumo(Base):
    __table__ = Table(
        "insumos",
        Base.metadata,
        autoload_with=engine,
        resolve_fks=False,
    )


def fecha_actual():
    return datetime.now(timezone.utc)


# ============================================================
# HU-026: PROVEEDORES DE INSUMOS
# ============================================================

class ProveedorInsumo(Base):
    __tablename__ = "proveedores_insumos"

    __table_args__ = (
        CheckConstraint(
            "estado IN ('ACTIVO', 'INACTIVO')",
            name="ck_proveedor_insumo_estado",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    codigo: Mapped[str] = mapped_column(
        String(30), unique=True, nullable=False, index=True
    )
    tipo_documento: Mapped[str] = mapped_column(String(20), nullable=False)
    numero_documento: Mapped[str] = mapped_column(String(40), nullable=False)
    nombre: Mapped[str] = mapped_column(String(160), nullable=False)
    contacto: Mapped[str | None] = mapped_column(String(120), nullable=True)
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    telefono: Mapped[str | None] = mapped_column(String(30), nullable=True)
    pais: Mapped[str] = mapped_column(String(80), nullable=False)
    direccion: Mapped[str | None] = mapped_column(String(300), nullable=True)
    condiciones_pago: Mapped[str | None] = mapped_column(String(250), nullable=True)
    estado: Mapped[str] = mapped_column(
        String(12), default="ACTIVO", nullable=False
    )
    creado_por: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id"), nullable=True
    )
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=fecha_actual, nullable=False
    )
    actualizado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


# ============================================================
# HU-026: ÓRDENES DE COMPRA
# ============================================================

class OrdenCompraInsumo(Base):
    __tablename__ = "ordenes_compra_insumos"

    __table_args__ = (
        CheckConstraint(
            "estado IN ('BORRADOR', 'PENDIENTE_APROBACION', 'APROBADA', "
            "'ENVIADA', 'RECIBIDA_PARCIAL', 'RECIBIDA', 'CANCELADA')",
            name="ck_orden_compra_estado",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    codigo: Mapped[str] = mapped_column(
        String(40), unique=True, nullable=False, index=True
    )
    proveedor_id: Mapped[int] = mapped_column(
        ForeignKey("proveedores_insumos.id"), nullable=False, index=True
    )
    estado: Mapped[str] = mapped_column(
        String(30), default="BORRADOR", nullable=False
    )
    moneda: Mapped[str] = mapped_column(String(3), nullable=False)
    fecha_solicitud: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=fecha_actual, nullable=False
    )
    fecha_requerida: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), default=Decimal("0"), nullable=False
    )
    total: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), default=Decimal("0"), nullable=False
    )
    solicitada_por: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id"), nullable=False
    )
    aprobada_por: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id"), nullable=True
    )
    aprobada_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    enviada_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    motivo_cancelacion: Mapped[str | None] = mapped_column(Text, nullable=True)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=fecha_actual, nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


# ============================================================
# HU-026: DETALLE DE ÓRDENES DE COMPRA
# ============================================================

class OrdenCompraLinea(Base):
    __tablename__ = "ordenes_compra_lineas"

    __table_args__ = (
        CheckConstraint(
            "cantidad_ordenada > 0",
            name="ck_compra_cantidad_positiva",
        ),
        CheckConstraint(
            "cantidad_recibida >= 0",
            name="ck_compra_cantidad_recibida",
        ),
        CheckConstraint(
            "costo_unitario >= 0",
            name="ck_compra_costo_positivo",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    orden_id: Mapped[int] = mapped_column(
        ForeignKey("ordenes_compra_insumos.id"), nullable=False, index=True
    )

    # Referencia lógica al catálogo de insumos de MOD-09.
    insumo_id: Mapped[int] = mapped_column(Integer, nullable=False)
    codigo_snapshot: Mapped[str] = mapped_column(String(80), nullable=False)
    nombre_snapshot: Mapped[str] = mapped_column(String(160), nullable=False)
    unidad_id: Mapped[int] = mapped_column(Integer, nullable=False)

    cantidad_ordenada: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False
    )
    cantidad_recibida: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), default=Decimal("0"), nullable=False
    )
    costo_unitario: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False
    )
    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False
    )


# ============================================================
# HU-026: BODEGAS
# ============================================================

class Bodega(Base):
    __tablename__ = "bodegas"

    __table_args__ = (
        CheckConstraint(
            "estado IN ('ACTIVO', 'INACTIVO')",
            name="ck_bodega_estado",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    codigo: Mapped[str] = mapped_column(
        String(30), unique=True, nullable=False, index=True
    )
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    ubicacion: Mapped[str | None] = mapped_column(String(250), nullable=True)
    estado: Mapped[str] = mapped_column(
        String(12), default="ACTIVO", nullable=False
    )
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=fecha_actual, nullable=False
    )
    creado_por: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id"), nullable=True
    )
    actualizado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


# ============================================================
# HU-026: RECEPCIONES DE INSUMOS
# ============================================================

class RecepcionInsumo(Base):
    __tablename__ = "recepciones_insumos"

    __table_args__ = (
        UniqueConstraint("event_id", name="uq_recepcion_event_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    orden_id: Mapped[int] = mapped_column(
        ForeignKey("ordenes_compra_insumos.id"), nullable=False, index=True
    )
    bodega_id: Mapped[int] = mapped_column(
        ForeignKey("bodegas.id"), nullable=False, index=True
    )
    event_id: Mapped[str] = mapped_column(String(80), nullable=False)
    proveedor_documento: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    fecha_recepcion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=fecha_actual, nullable=False
    )
    recibida_por: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id"), nullable=False
    )
    observacion: Mapped[str | None] = mapped_column(Text, nullable=True)
    estado: Mapped[str] = mapped_column(
        String(20), default="CONFIRMADA", nullable=False
    )
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=fecha_actual, nullable=False
    )


# ============================================================
# HU-026: LÍNEAS DE RECEPCIÓN
# ============================================================

class RecepcionInsumoLinea(Base):
    __tablename__ = "recepciones_insumos_lineas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    recepcion_id: Mapped[int] = mapped_column(
        ForeignKey("recepciones_insumos.id"), nullable=False, index=True
    )
    orden_linea_id: Mapped[int] = mapped_column(
        ForeignKey("ordenes_compra_lineas.id"), nullable=False, index=True
    )
    cantidad_recibida: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False
    )
    cantidad_aceptada: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False
    )
    cantidad_cuarentena: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), default=Decimal("0"), nullable=False
    )
    diferencia: Mapped[str | None] = mapped_column(String(30), nullable=True)
    motivo: Mapped[str | None] = mapped_column(String(300), nullable=True)
    lote: Mapped[str | None] = mapped_column(String(80), nullable=True)


# ============================================================
# HU-026: HISTORIAL Y AUDITORÍA DE COMPRAS
# ============================================================

class CompraHistorial(Base):
    __tablename__ = "compras_historial"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    entidad: Mapped[str] = mapped_column(String(40), nullable=False)
    entidad_id: Mapped[int] = mapped_column(Integer, nullable=False)
    accion: Mapped[str] = mapped_column(String(50), nullable=False)
    antes: Mapped[str | None] = mapped_column(Text, nullable=True)
    despues: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id"), nullable=True
    )
    motivo: Mapped[str | None] = mapped_column(Text, nullable=True)
    fecha: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=fecha_actual, nullable=False
    )


# ============================================================
# HU-026: OUTBOX DE INTEGRACIÓN
# ============================================================

class CompraOutbox(Base):
    __tablename__ = "compras_outbox"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    event_id: Mapped[str] = mapped_column(
        String(80), unique=True, nullable=False
    )
    tipo_evento: Mapped[str] = mapped_column(String(80), nullable=False)
    payload: Mapped[str] = mapped_column(Text, nullable=False)
    estado: Mapped[str] = mapped_column(
        String(20), default="PENDIENTE", nullable=False
    )
    intentos: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=fecha_actual, nullable=False
    )
    procesado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


# ============================================================
# HU-026: EXISTENCIAS DE INSUMOS
# Representa la tabla existencias_insumos ya existente.
# No se debe crear una tabla duplicada.
# ============================================================

class ExistenciaInsumo(Base):
    __tablename__ = "existencias_insumos"

    __table_args__ = (
        UniqueConstraint(
            "insumo_id",
            "unidad_medida_id",
            "bodega_id",
            name="uq_existencia_insumo_unidad_bodega",
        ),
        CheckConstraint(
            "cantidad_disponible >= 0",
            name="ck_existencia_cantidad_no_negativa",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    insumo_id: Mapped[int] = mapped_column(
        ForeignKey("insumos.id"),
        nullable=False,
    )
    unidad_medida_id: Mapped[int] = mapped_column(
        ForeignKey("valores_parametro.id"),
        nullable=False,
    )
    bodega_id: Mapped[int] = mapped_column(
        ForeignKey("bodegas.id"),
        nullable=False,
        index=True,
    )
    cantidad_disponible: Mapped[Decimal] = mapped_column(
        Numeric(14, 3),
        default=Decimal("0"),
        nullable=False,
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=fecha_actual,
        nullable=False,
    )


# ============================================================
# HU-026: MOVIMIENTOS DE BODEGA PARA COMPRAS
# Tabla independiente de la estructura antigua.
# Cada línea de recepción puede generar un solo movimiento.
# ============================================================

class MovimientoBodegaCompra(Base):
    __tablename__ = "movimientos_bodega_compras"

    __table_args__ = (
        UniqueConstraint(
            "recepcion_linea_id",
            name="uq_movimiento_compra_recepcion_linea",
        ),
        CheckConstraint(
            "cantidad > 0",
            name="ck_movimiento_compra_cantidad_positiva",
        ),
        CheckConstraint(
            "tipo_movimiento = 'ENTRADA'",
            name="ck_movimiento_compra_tipo",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    tipo_movimiento: Mapped[str] = mapped_column(
        String(12),
        default="ENTRADA",
        nullable=False,
    )

    orden_id: Mapped[int] = mapped_column(
        ForeignKey("ordenes_compra_insumos.id"),
        nullable=False,
        index=True,
    )
    recepcion_id: Mapped[int] = mapped_column(
        ForeignKey("recepciones_insumos.id"),
        nullable=False,
        index=True,
    )
    recepcion_linea_id: Mapped[int] = mapped_column(
        ForeignKey("recepciones_insumos_lineas.id"),
        nullable=False,
        index=True,
    )

    insumo_id: Mapped[int] = mapped_column(
        ForeignKey("insumos.id"),
        nullable=False,
    )
    bodega_id: Mapped[int] = mapped_column(
        ForeignKey("bodegas.id"),
        nullable=False,
        index=True,
    )
    cantidad: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        nullable=False,
    )
    unidad_medida_id: Mapped[int] = mapped_column(
        ForeignKey("valores_parametro.id"),
        nullable=False,
    )

    fecha_hora: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=fecha_actual,
        nullable=False,
    )
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id"),
        nullable=False,
    )
