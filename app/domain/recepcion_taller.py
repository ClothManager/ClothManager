from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


class EntregaTaller(Base):
    """Evento inmutable de entrega física de prendas al taller."""

    __tablename__ = "entregas_taller"
    __table_args__ = (
        UniqueConstraint("clave_idempotencia", name="uq_entrega_taller_idempotencia"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asignacion_id: Mapped[int] = mapped_column(
        ForeignKey("asignaciones_taller.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    cantidades_entregadas_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    fecha_entrega: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    observacion: Mapped[str | None] = mapped_column(Text)
    clave_idempotencia: Mapped[str] = mapped_column(String(100), nullable=False)
    solicitud_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    entregado_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    registrado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )


class RecepcionTaller(Base):
    """Recepción parcial, inmutable y corregible mediante evento compensatorio."""

    __tablename__ = "recepciones_taller"
    __table_args__ = (
        UniqueConstraint("clave_idempotencia", name="uq_recepcion_taller_idempotencia"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asignacion_id: Mapped[int] = mapped_column(
        ForeignKey("asignaciones_taller.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    cantidades_recibidas_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    cantidades_observadas_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    cantidades_excedentes_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    observaciones_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    observacion: Mapped[str | None] = mapped_column(Text)
    fecha_recepcion: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    clave_idempotencia: Mapped[str] = mapped_column(String(100), nullable=False)
    solicitud_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    recibido_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    recibido_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
    vigente: Mapped[bool] = mapped_column(default=True, nullable=False)
    corregida_de_id: Mapped[int | None] = mapped_column(
        ForeignKey("recepciones_taller.id", ondelete="RESTRICT"), nullable=True
    )
    motivo_correccion: Mapped[str | None] = mapped_column(String(300))


class CierreRecepcionTaller(Base):
    __tablename__ = "cierres_recepcion_taller"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asignacion_id: Mapped[int] = mapped_column(
        ForeignKey("asignaciones_taller.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
        index=True,
    )
    estado: Mapped[str] = mapped_column(String(20), nullable=False)
    pendiente_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    diferencia_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    motivo: Mapped[str | None] = mapped_column(String(300))
    cerrado_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    cerrado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )


class HistorialRecepcionTaller(Base):
    __tablename__ = "historial_recepciones_taller"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asignacion_id: Mapped[int] = mapped_column(
        ForeignKey("asignaciones_taller.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    entrega_id: Mapped[int | None] = mapped_column(
        ForeignKey("entregas_taller.id", ondelete="RESTRICT"), nullable=True
    )
    recepcion_id: Mapped[int | None] = mapped_column(
        ForeignKey("recepciones_taller.id", ondelete="RESTRICT"), nullable=True
    )
    accion: Mapped[str] = mapped_column(String(30), nullable=False)
    valores_anteriores: Mapped[dict | None] = mapped_column(JSON)
    valores_nuevos: Mapped[dict] = mapped_column(JSON, nullable=False)
    actor_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    fecha_hora: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
    motivo: Mapped[str | None] = mapped_column(String(300))
