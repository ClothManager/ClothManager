from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


class PedidoWeb(Base):
    __tablename__ = "pedidos_web"
    __table_args__ = (
        UniqueConstraint("plataforma", "external_order_id", name="uq_pedido_web_plataforma_order"),
        CheckConstraint("estado IN ('RECIBIDO', 'PENDIENTE_REVISION')", name="ck_pedido_web_estado"),
        CheckConstraint("subtotal >= 0 AND descuento_total >= 0 AND impuesto_total >= 0 AND envio_total >= 0 AND total >= 0 AND total_pagado_origen >= 0", name="ck_pedido_web_importes_no_negativos"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    codigo: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    plataforma: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    external_order_id: Mapped[str] = mapped_column(String(100), nullable=False)
    external_event_id: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    fecha_origen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    estado: Mapped[str] = mapped_column(String(30), nullable=False)
    estado_pago_origen: Mapped[str] = mapped_column(String(40), nullable=False)
    estado_conciliacion_pago: Mapped[str] = mapped_column(String(30), default="PENDIENTE", nullable=False)
    moneda: Mapped[str] = mapped_column(String(3), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    descuento_total: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    impuesto_total: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    envio_total: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    total_pagado_origen: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    causa_revision: Mapped[str | None] = mapped_column(Text, nullable=True)
    recibido_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)

    comprador: Mapped["PedidoWebCompradorSnapshot"] = relationship(back_populates="pedido", uselist=False, cascade="all, delete-orphan")
    direccion: Mapped["PedidoWebDireccionSnapshot | None"] = relationship(back_populates="pedido", uselist=False, cascade="all, delete-orphan")
    lineas: Mapped[list["PedidoWebLinea"]] = relationship(back_populates="pedido", cascade="all, delete-orphan")


class PedidoWebCompradorSnapshot(Base):
    __tablename__ = "pedidos_web_compradores"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos_web.id", ondelete="CASCADE"), unique=True, nullable=False)
    nombre: Mapped[str] = mapped_column(String(160), nullable=False)
    correo: Mapped[str | None] = mapped_column(String(254), nullable=True)
    telefono: Mapped[str | None] = mapped_column(String(30), nullable=True)
    identificador_cliente_externo: Mapped[str | None] = mapped_column(String(100), nullable=True)
    pedido: Mapped[PedidoWeb] = relationship(back_populates="comprador")


class PedidoWebDireccionSnapshot(Base):
    __tablename__ = "pedidos_web_direcciones"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos_web.id", ondelete="CASCADE"), unique=True, nullable=False)
    destinatario: Mapped[str] = mapped_column(String(160), nullable=False)
    direccion_linea_1: Mapped[str] = mapped_column(String(200), nullable=False)
    direccion_linea_2: Mapped[str | None] = mapped_column(String(200), nullable=True)
    barrio: Mapped[str | None] = mapped_column(String(100), nullable=True)
    ciudad: Mapped[str] = mapped_column(String(100), nullable=False)
    departamento: Mapped[str | None] = mapped_column(String(100), nullable=True)
    pais: Mapped[str] = mapped_column(String(100), nullable=False)
    codigo_postal: Mapped[str | None] = mapped_column(String(20), nullable=True)
    telefono: Mapped[str | None] = mapped_column(String(30), nullable=True)
    indicacion_entrega: Mapped[str | None] = mapped_column(String(300), nullable=True)
    pedido: Mapped[PedidoWeb] = relationship(back_populates="direccion")


class PedidoWebLinea(Base):
    __tablename__ = "pedidos_web_lineas"
    __table_args__ = (
        CheckConstraint("cantidad > 0", name="ck_pedido_web_linea_cantidad"),
        CheckConstraint("precio_unitario >= 0 AND descuento >= 0 AND impuesto >= 0 AND total_linea >= 0", name="ck_pedido_web_linea_importes"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos_web.id", ondelete="CASCADE"), nullable=False, index=True)
    external_line_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    referencia_id: Mapped[int | None] = mapped_column(ForeignKey("referencias.id", ondelete="RESTRICT"), nullable=True)
    color_id: Mapped[int | None] = mapped_column(ForeignKey("colores.id", ondelete="RESTRICT"), nullable=True)
    talla_id: Mapped[int | None] = mapped_column(ForeignKey("tallas.id", ondelete="RESTRICT"), nullable=True)
    sku_snapshot: Mapped[str] = mapped_column(String(50), nullable=False)
    nombre_snapshot: Mapped[str] = mapped_column(String(150), nullable=False)
    color_snapshot: Mapped[str | None] = mapped_column(String(60), nullable=True)
    talla_snapshot: Mapped[str | None] = mapped_column(String(10), nullable=True)
    cantidad: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    precio_unitario: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    descuento: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    impuesto: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    total_linea: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    causa_revision: Mapped[str | None] = mapped_column(String(250), nullable=True)
    pedido: Mapped[PedidoWeb] = relationship(back_populates="lineas")


class EventoIntegracionWeb(Base):
    __tablename__ = "eventos_integracion_web"
    __table_args__ = (
        UniqueConstraint("plataforma", "external_event_id", name="uq_evento_integracion_plataforma_evento"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plataforma: Mapped[str] = mapped_column(String(30), nullable=False)
    external_event_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    external_order_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    hash_contenido: Mapped[str] = mapped_column(String(64), nullable=False)
    estado: Mapped[str] = mapped_column(String(30), nullable=False)
    recibido_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)
    procesado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    intentos: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    causa_revision: Mapped[str | None] = mapped_column(Text, nullable=True)