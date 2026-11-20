
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def fecha_actual():
    return datetime.now(timezone.utc)


class OrdenProduccion(Base):
    __tablename__ = "orden_produccion"

    __table_args__ = (
        CheckConstraint(
            "tipo IN ('PROPIA', 'MAQUILA')",
            name="ck_orden_tipo",
        ),
        CheckConstraint(
            "prioridad IN ('BAJA', 'NORMAL', 'ALTA', 'URGENTE')",
            name="ck_orden_prioridad",
        ),
        CheckConstraint(
            "estado IN ('BORRADOR', 'PLANIFICADA', "
            "'PLANIFICADA_CON_FALTANTES', 'BLOQUEADA', "
            "'LISTA', 'EN_PROCESO', 'PAUSADA', "
            "'COMPLETADA', 'CANCELADA')",
            name="ck_orden_estado",
        ),
        CheckConstraint(
            "cantidad_planificada > 0",
            name="ck_orden_cantidad_positiva",
        ),
        CheckConstraint(
            "cantidad_producida >= 0",
            name="ck_orden_cantidad_producida",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    codigo: Mapped[str] = mapped_column(
        String(40), unique=True, nullable=False, index=True
    )

    tipo: Mapped[str] = mapped_column(String(15), nullable=False)

    # Referencias lógicas a otros módulos.
    coleccion_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cliente_maquila_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pedido_origen_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    prioridad: Mapped[str] = mapped_column(
        String(15), default="NORMAL", nullable=False
    )

    estado: Mapped[str] = mapped_column(
        String(30), default="BORRADOR", nullable=False
    )

    fecha_solicitud: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=fecha_actual, nullable=False
    )

    fecha_inicio_programada: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    fecha_fin_programada: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    fecha_inicio_real: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    fecha_fin_real: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    responsable_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id"), nullable=True
    )

    cantidad_planificada: Mapped[float] = mapped_column(
        Numeric(12, 2), nullable=False
    )

    cantidad_producida: Mapped[float] = mapped_column(
        Numeric(12, 2), default=0, nullable=False
    )

    version: Mapped[int] = mapped_column(
        Integer, default=1, nullable=False
    )

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=fecha_actual, nullable=False
    )

    actualizado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    creado_por: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id"), nullable=True
    )

    motivo_cancelacion: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )


class OrdenProduccionLinea(Base):
    __tablename__ = "orden_produccion_linea"

    __table_args__ = (
        CheckConstraint(
            "cantidad_objetivo > 0",
            name="ck_linea_cantidad_objetivo",
        ),
        CheckConstraint(
            "cantidad_buena >= 0",
            name="ck_linea_cantidad_buena",
        ),
        CheckConstraint(
            "cantidad_rechazada >= 0",
            name="ck_linea_cantidad_rechazada",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    orden_id: Mapped[int] = mapped_column(
        ForeignKey("orden_produccion.id"), nullable=False, index=True
    )

    # Referencias lógicas al catálogo de MOD-02.
    producto_id: Mapped[int] = mapped_column(Integer, nullable=False)
    variante_id: Mapped[int] = mapped_column(Integer, nullable=False)

    sku_snapshot: Mapped[str] = mapped_column(
        String(80), nullable=False
    )

    cantidad_objetivo: Mapped[float] = mapped_column(
        Numeric(12, 2), nullable=False
    )

    cantidad_buena: Mapped[float] = mapped_column(
        Numeric(12, 2), default=0, nullable=False
    )

    cantidad_rechazada: Mapped[float] = mapped_column(
        Numeric(12, 2), default=0, nullable=False
    )

    unidad_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    costo_unitario_snapshot: Mapped[float | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )

    version: Mapped[int] = mapped_column(
        Integer, default=1, nullable=False
    )


class OrdenEtapaProgramacion(Base):
    __tablename__ = "orden_etapa_programacion"

    __table_args__ = (
        CheckConstraint(
            "etapa IN ('TRAZO', 'CORTE', 'FUSIONADO', "
            "'ENSAMBLE', 'CALIDAD', 'EMPAQUE', 'BODEGA')",
            name="ck_etapa_produccion",
        ),
        CheckConstraint(
            "secuencia > 0",
            name="ck_etapa_secuencia",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    linea_id: Mapped[int] = mapped_column(
        ForeignKey("orden_produccion_linea.id"),
        nullable=False,
        index=True,
    )

    etapa: Mapped[str] = mapped_column(String(20), nullable=False)
    secuencia: Mapped[int] = mapped_column(Integer, nullable=False)

    responsable_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id"), nullable=True
    )

    taller_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    fecha_inicio_programada: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    fecha_fin_programada: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    capacidad_asignada: Mapped[float | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )

    estado: Mapped[str] = mapped_column(
        String(20), default="PENDIENTE", nullable=False
    )

    motivo_reprogramacion: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    version: Mapped[int] = mapped_column(
        Integer, default=1, nullable=False
    )


class OrdenHistorial(Base):
    __tablename__ = "orden_historial"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    orden_id: Mapped[int] = mapped_column(
        ForeignKey("orden_produccion.id"), nullable=False, index=True
    )

    accion: Mapped[str] = mapped_column(String(50), nullable=False)

    antes: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    despues: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    actor_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id"), nullable=True
    )

    fecha: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=fecha_actual, nullable=False
    )

    motivo: Mapped[str | None] = mapped_column(Text, nullable=True)
    trace_id: Mapped[str | None] = mapped_column(String(80), nullable=True)


class OrdenInsumoReserva(Base):
    __tablename__ = "orden_insumo_reserva"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    orden_id: Mapped[int] = mapped_column(
        ForeignKey("orden_produccion.id"), nullable=False, index=True
    )

    # Referencias lógicas a inventario y reservas de MOD-02.
    insumo_id: Mapped[int] = mapped_column(Integer, nullable=False)
    bodega_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reserva_modulo_id: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )

    cantidad_requerida: Mapped[float] = mapped_column(
        Numeric(12, 2), nullable=False
    )

    cantidad_reservada: Mapped[float] = mapped_column(
        Numeric(12, 2), default=0, nullable=False
    )

    estado: Mapped[str] = mapped_column(
        String(20), default="PENDIENTE", nullable=False
    )

    version: Mapped[int] = mapped_column(
        Integer, default=1, nullable=False
    )
