from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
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


class LoteFusionado(Base):
    __tablename__ = "lotes_fusionado"
    __table_args__ = (
        UniqueConstraint("orden_trazo_id", name="uq_lote_fusionado_orden"),
        CheckConstraint(
            "estado IN ('EN_PROCESO', 'PARCIAL', 'CERRADO')",
            name="ck_lote_fusionado_estado",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    orden_trazo_id: Mapped[int] = mapped_column(
        ForeignKey("ordenes_trazo.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    cierre_corte_id: Mapped[int] = mapped_column(
        ForeignKey("cierres_corte_trazo.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    registros_corte_ids: Mapped[list] = mapped_column(JSON, nullable=False)
    codigo_orden_snapshot: Mapped[str] = mapped_column(String(30), nullable=False)
    coleccion_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    referencia_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    color_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    recibido_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    estado: Mapped[str] = mapped_column(String(20), default="EN_PROCESO", nullable=False)
    iniciado_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    iniciado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
    cerrado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    cerrado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    estado_cierre: Mapped[str | None] = mapped_column(String(15))
    motivo_cierre: Mapped[str | None] = mapped_column(Text)


class RegistroFusionado(Base):
    __tablename__ = "registros_fusionado"
    __table_args__ = (
        UniqueConstraint("clave_idempotencia", name="uq_fusionado_idempotencia"),
        CheckConstraint(
            "total_procesado >= 0 AND total_observado >= 0 "
            "AND total_procesado + total_observado > 0",
            name="ck_fusionado_totales",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lote_id: Mapped[int] = mapped_column(
        ForeignKey("lotes_fusionado.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    cantidades_procesadas_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    cantidades_observadas_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    total_procesado: Mapped[int] = mapped_column(Integer, nullable=False)
    total_observado: Mapped[int] = mapped_column(Integer, nullable=False)
    motivo_observacion: Mapped[str | None] = mapped_column(Text)
    clave_idempotencia: Mapped[str] = mapped_column(String(100), nullable=False)
    hash_solicitud: Mapped[str] = mapped_column(String(64), nullable=False)
    registrado_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    registrado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
    vigente: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    corregido_de_id: Mapped[int | None] = mapped_column(
        ForeignKey("registros_fusionado.id", ondelete="RESTRICT")
    )
    motivo_correccion: Mapped[str | None] = mapped_column(Text)
    resultado_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)


class HistorialFusionado(Base):
    __tablename__ = "historial_fusionado"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lote_id: Mapped[int] = mapped_column(
        ForeignKey("lotes_fusionado.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    registro_id: Mapped[int | None] = mapped_column(
        ForeignKey("registros_fusionado.id", ondelete="RESTRICT")
    )
    accion: Mapped[str] = mapped_column(String(30), nullable=False)
    estado_anterior: Mapped[str | None] = mapped_column(String(20))
    estado_nuevo: Mapped[str | None] = mapped_column(String(20))
    cantidades_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    actor_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    fecha_hora: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
    motivo: Mapped[str | None] = mapped_column(Text)
