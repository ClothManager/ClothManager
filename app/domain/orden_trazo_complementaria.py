from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


class OrdenTrazoComplementaria(Base):
    __tablename__ = "ordenes_trazo_complementarias"
    __table_args__ = (
        UniqueConstraint("codigo", name="uq_orden_trazo_complementaria_codigo"),
        UniqueConstraint(
            "clave_idempotencia",
            name="uq_orden_trazo_complementaria_idempotencia",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    codigo: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    orden_origen_id: Mapped[int] = mapped_column(
        ForeignKey("ordenes_trazo.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    coleccion_id: Mapped[int] = mapped_column(
        ForeignKey("colecciones.id", ondelete="RESTRICT"), nullable=False
    )
    referencia_id: Mapped[int] = mapped_column(
        ForeignKey("referencias.id", ondelete="RESTRICT"), nullable=False
    )
    color_id: Mapped[int] = mapped_column(
        ForeignKey("colores.id", ondelete="RESTRICT"), nullable=False
    )
    orden_origen_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    cantidades_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    total_unidades: Mapped[int] = mapped_column(Integer, nullable=False)
    estado: Mapped[str] = mapped_column(
        String(25), default="PENDIENTE", nullable=False, index=True
    )
    motivo: Mapped[str | None] = mapped_column(String(300), nullable=True)
    clave_idempotencia: Mapped[str] = mapped_column(String(100), nullable=False)
    hash_solicitud: Mapped[str] = mapped_column(String(64), nullable=False)
    creada_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    creada_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
    cancelada_por: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id"), nullable=True
    )
    cancelada_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    motivo_cancelacion: Mapped[str | None] = mapped_column(Text, nullable=True)
    historial: Mapped[list["HistorialOrdenTrazoComplementaria"]] = relationship(
        back_populates="orden",
        cascade="all, delete-orphan",
        order_by="HistorialOrdenTrazoComplementaria.id",
    )


class HistorialOrdenTrazoComplementaria(Base):
    __tablename__ = "historial_ordenes_trazo_complementarias"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    orden_complementaria_id: Mapped[int] = mapped_column(
        ForeignKey("ordenes_trazo_complementarias.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    accion: Mapped[str] = mapped_column(String(20), nullable=False)
    estado_anterior: Mapped[str | None] = mapped_column(String(25), nullable=True)
    estado_nuevo: Mapped[str] = mapped_column(String(25), nullable=False)
    cantidades_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    actor_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    fecha_hora: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
    motivo: Mapped[str | None] = mapped_column(String(300), nullable=True)
    orden: Mapped[OrdenTrazoComplementaria] = relationship(back_populates="historial")
