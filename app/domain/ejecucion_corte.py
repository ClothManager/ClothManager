from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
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


class AsignacionCortador(Base):
    __tablename__ = "asignaciones_cortadores_trazo"
    __table_args__ = (
        UniqueConstraint(
            "orden_trazo_id",
            "cortador_id",
            name="uq_asignacion_cortador_orden",
        ),
        CheckConstraint(
            "estado IN ('ACTIVA', 'COMPLETADA', 'CANCELADA')",
            name="ck_asignacion_cortador_estado",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    orden_trazo_id: Mapped[int] = mapped_column(
        ForeignKey("ordenes_trazo.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    cortador_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    cortador_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    cantidades_objetivo_por_talla: Mapped[dict] = mapped_column(
        JSON, nullable=False
    )
    estado: Mapped[str] = mapped_column(
        String(15), default="ACTIVA", nullable=False
    )
    asignado_por: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id"), nullable=False
    )
    asignado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )


class RegistroCorte(Base):
    __tablename__ = "registros_corte_trazo"
    __table_args__ = (
        UniqueConstraint(
            "clave_idempotencia",
            name="uq_registro_corte_idempotencia",
        ),
        CheckConstraint("total_reporte > 0", name="ck_registro_corte_total"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    orden_trazo_id: Mapped[int] = mapped_column(
        ForeignKey("ordenes_trazo.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    asignacion_id: Mapped[int] = mapped_column(
        ForeignKey("asignaciones_cortadores_trazo.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    cortador_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    cantidades_cortadas_por_talla: Mapped[dict] = mapped_column(
        JSON, nullable=False
    )
    total_reporte: Mapped[int] = mapped_column(Integer, nullable=False)
    registrado_por: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id"), nullable=False
    )
    registrado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
    clave_idempotencia: Mapped[str] = mapped_column(
        String(100), nullable=False
    )
    hash_solicitud: Mapped[str] = mapped_column(String(64), nullable=False)
    observacion: Mapped[str | None] = mapped_column(String(300), nullable=True)
    motivo_excedente: Mapped[str | None] = mapped_column(Text, nullable=True)
    resultado_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)


class CierreCorte(Base):
    __tablename__ = "cierres_corte_trazo"
    __table_args__ = (
        UniqueConstraint("orden_trazo_id", name="uq_cierre_corte_orden"),
        CheckConstraint(
            "estado IN ('COMPLETO', 'PARCIAL', 'CERRADO_CON_DIFERENCIA')",
            name="ck_cierre_corte_estado",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    orden_trazo_id: Mapped[int] = mapped_column(
        ForeignKey("ordenes_trazo.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    estado: Mapped[str] = mapped_column(String(25), nullable=False)
    objetivo_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    asignado_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    cortado_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    faltante_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    cerrado_por: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id"), nullable=False
    )
    cerrado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
    motivo_diferencia: Mapped[str | None] = mapped_column(String(300), nullable=True)
