from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


class PedidoMayorista(Base):
    __tablename__ = "pedidos_mayoristas"
    __table_args__ = (
        CheckConstraint("estado IN ('BORRADOR', 'CONFIRMADO')", name="ck_pedido_mayorista_estado"),
        CheckConstraint("subtotal >= 0 AND descuento_total >= 0 AND impuesto_total >= 0 AND flete >= 0 AND total >= 0", name="ck_pedido_mayorista_importes"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    codigo: Mapped[str] = mapped_column(String(30), unique=True, index=True, nullable=False)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes_mayoristas.id", ondelete="RESTRICT"), nullable=False, index=True)
    cliente_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    clasificacion_snapshot: Mapped[str] = mapped_column(String(30), nullable=False)
    estado: Mapped[str] = mapped_column(String(20), default="BORRADOR", nullable=False, index=True)
    moneda: Mapped[str] = mapped_column(String(3), nullable=False)
    fecha_pedido: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)
    fecha_requerida: Mapped[date | None] = mapped_column(Date, nullable=True)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    descuento_total: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"), nullable=False)
    impuesto_total: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"), nullable=False)
    flete: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    creado_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    confirmado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True)
    confirmado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    hash_solicitud: Mapped[str] = mapped_column(String(64), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, onupdate=ahora_utc, nullable=False)
    lineas: Mapped[list["PedidoMayoristaLinea"]] = relationship(back_populates="pedido", cascade="all, delete-orphan", order_by="PedidoMayoristaLinea.id")


class PedidoMayoristaLinea(Base):
    __tablename__ = "pedidos_mayoristas_lineas"
    __table_args__ = (
        CheckConstraint("modalidad IN ('DISPONIBLE', 'PREVENTA')", name="ck_pedido_mayorista_modalidad"),
        CheckConstraint("cantidad_total > 0 AND precio_unitario >= 0 AND descuento >= 0 AND total_linea >= 0", name="ck_pedido_mayorista_linea_importes"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos_mayoristas.id", ondelete="CASCADE"), nullable=False, index=True)
    referencia_id: Mapped[int] = mapped_column(ForeignKey("referencias.id", ondelete="RESTRICT"), nullable=False)
    color_id: Mapped[int] = mapped_column(ForeignKey("colores.id", ondelete="RESTRICT"), nullable=False)
    modalidad: Mapped[str] = mapped_column(String(20), nullable=False)
    coleccion_id: Mapped[int | None] = mapped_column(ForeignKey("colecciones.id", ondelete="RESTRICT"), nullable=True)
    referencia_snapshot: Mapped[str] = mapped_column(String(100), nullable=False)
    color_snapshot: Mapped[str] = mapped_column(String(60), nullable=False)
    coleccion_snapshot: Mapped[str | None] = mapped_column(String(100), nullable=True)
    cantidades_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    cantidad_total: Mapped[int] = mapped_column(Integer, nullable=False)
    precio_unitario: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    descuento: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"), nullable=False)
    total_linea: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    moneda: Mapped[str] = mapped_column(String(3), nullable=False)
    disponibilidad_verificada: Mapped[bool] = mapped_column(default=False, nullable=False)
    pedido: Mapped[PedidoMayorista] = relationship(back_populates="lineas")


class HistorialPedidoMayorista(Base):
    __tablename__ = "historial_pedidos_mayoristas"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos_mayoristas.id", ondelete="CASCADE"), nullable=False, index=True)
    accion: Mapped[str] = mapped_column(String(30), nullable=False)
    estado_anterior: Mapped[str | None] = mapped_column(String(20), nullable=True)
    estado_nuevo: Mapped[str | None] = mapped_column(String(20), nullable=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    fecha_hora: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)
    motivo: Mapped[str | None] = mapped_column(Text, nullable=True)
