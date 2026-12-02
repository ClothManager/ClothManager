from datetime import date, datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


class AsignacionTaller(Base):
    __tablename__ = "asignaciones_taller"
    __table_args__ = (
        UniqueConstraint("clave_idempotencia", name="uq_asignacion_taller_idempotencia"),
        CheckConstraint(
            "estado IN ('PROGRAMADA', 'EN_TRANSITO', 'RECIBIDA_PARCIAL', "
            "'RECIBIDA', 'DIFERENCIA', 'CANCELADA')",
            name="ck_asignacion_taller_estado",
        ),
        CheckConstraint("version >= 1", name="ck_asignacion_taller_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    orden_trazo_id: Mapped[int] = mapped_column(
        ForeignKey("ordenes_trazo.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    orden_codigo_snapshot: Mapped[str] = mapped_column(String(30), nullable=False)
    etapa: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    taller_id: Mapped[int] = mapped_column(
        ForeignKey("proveedores.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    taller_codigo_snapshot: Mapped[str] = mapped_column(String(40), nullable=False)
    taller_nombre_snapshot: Mapped[str] = mapped_column(String(160), nullable=False)
    cantidades_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    total_unidades: Mapped[int] = mapped_column(Integer, nullable=False)
    fecha_entrega_planeada: Mapped[date] = mapped_column(Date, nullable=False)
    fecha_retorno_comprometida: Mapped[date] = mapped_column(Date, nullable=False)
    estado: Mapped[str] = mapped_column(String(20), default="PROGRAMADA", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    observacion: Mapped[str | None] = mapped_column(Text)
    clave_idempotencia: Mapped[str] = mapped_column(String(100), nullable=False)
    hash_solicitud: Mapped[str] = mapped_column(String(64), nullable=False)
    resultado_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    asignado_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    asignado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )


class HistorialAsignacionTaller(Base):
    __tablename__ = "historial_asignaciones_taller"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asignacion_id: Mapped[int] = mapped_column(
        ForeignKey("asignaciones_taller.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    accion: Mapped[str] = mapped_column(String(30), nullable=False)
    valores_anteriores: Mapped[dict | None] = mapped_column(JSON)
    valores_nuevos: Mapped[dict] = mapped_column(JSON, nullable=False)
    actor_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    fecha_hora: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
    motivo: Mapped[str | None] = mapped_column(Text)
