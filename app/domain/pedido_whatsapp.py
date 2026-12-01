from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


class PedidoWhatsApp(Base):
    __tablename__ = "pedidos_whatsapp"
    __table_args__ = (
        CheckConstraint("estado IN ('BORRADOR', 'CONFIRMADO', 'CANCELADO')", name="ck_pedido_whatsapp_estado"),
        CheckConstraint("subtotal >= 0 AND total >= 0", name="ck_pedido_whatsapp_importes"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    codigo: Mapped[str] = mapped_column(String(30), unique=True, index=True, nullable=False)
    cliente_nombre: Mapped[str] = mapped_column(String(160), nullable=False)
    cliente_telefono: Mapped[str] = mapped_column(String(30), nullable=False)
    cliente_correo: Mapped[str | None] = mapped_column(String(254), nullable=True)
    referencia_conversacion: Mapped[str | None] = mapped_column(String(120), nullable=True)
    metodo_entrega: Mapped[str] = mapped_column(String(20), nullable=False)
    direccion_entrega: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    moneda: Mapped[str] = mapped_column(String(3), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    estado: Mapped[str] = mapped_column(String(20), default="BORRADOR", nullable=False, index=True)
    motivo_cancelacion: Mapped[str | None] = mapped_column(String(250), nullable=True)
    creado_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False, index=True)
    confirmado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True)
    confirmado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True)
    cancelado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    clave_idempotencia: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, onupdate=ahora_utc, nullable=False)
    lineas: Mapped[list["PedidoWhatsAppLinea"]] = relationship(back_populates="pedido", cascade="all, delete-orphan", order_by="PedidoWhatsAppLinea.id")


class PedidoWhatsAppLinea(Base):
    __tablename__ = "pedidos_whatsapp_lineas"
    __table_args__ = (
        CheckConstraint("cantidad > 0", name="ck_pedido_whatsapp_linea_cantidad"),
        CheckConstraint("precio_unitario >= 0 AND total_linea >= 0", name="ck_pedido_whatsapp_linea_importes"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos_whatsapp.id", ondelete="CASCADE"), nullable=False, index=True)
    referencia_id: Mapped[int] = mapped_column(ForeignKey("referencias.id", ondelete="RESTRICT"), nullable=False)
    talla_id: Mapped[int] = mapped_column(ForeignKey("tallas.id", ondelete="RESTRICT"), nullable=False)
    color_id: Mapped[int] = mapped_column(ForeignKey("colores.id", ondelete="RESTRICT"), nullable=False)
    referencia_snapshot: Mapped[str] = mapped_column(String(100), nullable=False)
    talla_snapshot: Mapped[str] = mapped_column(String(10), nullable=False)
    color_snapshot: Mapped[str] = mapped_column(String(60), nullable=False)
    cantidad: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    precio_unitario: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    total_linea: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    moneda: Mapped[str] = mapped_column(String(3), nullable=False)
    pedido: Mapped[PedidoWhatsApp] = relationship(back_populates="lineas")


class HistorialPedidoWhatsApp(Base):
    __tablename__ = "historial_pedidos_whatsapp"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos_whatsapp.id", ondelete="CASCADE"), nullable=False, index=True)
    accion: Mapped[str] = mapped_column(String(30), nullable=False)
    responsable_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    detalle: Mapped[str | None] = mapped_column(Text, nullable=True)
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)
