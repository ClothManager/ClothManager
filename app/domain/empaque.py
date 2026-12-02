from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


class LoteEmpaque(Base):
    __tablename__ = "lotes_empaque"
    __table_args__ = (
        UniqueConstraint("orden_trazo_id", name="uq_lote_empaque_orden"),
        CheckConstraint("estado IN ('ABIERTO', 'PARCIAL', 'COMPLETO')", name="ck_lote_empaque_estado"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    orden_trazo_id: Mapped[int] = mapped_column(ForeignKey("ordenes_trazo.id", ondelete="RESTRICT"), nullable=False, index=True)
    estado: Mapped[str] = mapped_column(String(20), default="ABIERTO", nullable=False)
    aprobado_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    iniciado_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    iniciado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)
    cerrado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    cerrado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    estado_cierre: Mapped[str | None] = mapped_column(String(20))
    motivo_cierre: Mapped[str | None] = mapped_column(String(300))


class SesionEmpaque(Base):
    __tablename__ = "sesiones_empaque"
    __table_args__ = (
        UniqueConstraint("clave_idempotencia", name="uq_sesion_empaque_idempotencia"),
        CheckConstraint("accion IN ('REGISTRAR', 'CORREGIR', 'ANULAR')", name="ck_sesion_empaque_accion"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lote_empaque_id: Mapped[int] = mapped_column(ForeignKey("lotes_empaque.id", ondelete="RESTRICT"), nullable=False, index=True)
    origen_tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    origen_id: Mapped[str] = mapped_column(String(100), nullable=False)
    cantidades_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    paquetes_snapshot: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    observacion: Mapped[str | None] = mapped_column(String(300))
    accion: Mapped[str] = mapped_column(String(20), default="REGISTRAR", nullable=False)
    vigente: Mapped[bool] = mapped_column(default=True, nullable=False, index=True)
    corregida_de_id: Mapped[int | None] = mapped_column(ForeignKey("sesiones_empaque.id", ondelete="RESTRICT"))
    motivo_correccion: Mapped[str | None] = mapped_column(String(300))
    clave_idempotencia: Mapped[str] = mapped_column(String(100), nullable=False)
    solicitud_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    registrado_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    registrado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)


class PaqueteProduccion(Base):
    __tablename__ = "paquetes_produccion"
    __table_args__ = (
        UniqueConstraint("lote_empaque_id", "codigo", name="uq_paquete_empaque_codigo"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lote_empaque_id: Mapped[int] = mapped_column(ForeignKey("lotes_empaque.id", ondelete="RESTRICT"), nullable=False, index=True)
    sesion_empaque_id: Mapped[int] = mapped_column(ForeignKey("sesiones_empaque.id", ondelete="RESTRICT"), nullable=False, index=True)
    codigo: Mapped[str] = mapped_column(String(50), nullable=False)
    tipo_empaque: Mapped[str | None] = mapped_column(String(40))
    cantidades_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    etiqueta: Mapped[str | None] = mapped_column(String(200))
    creado_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)


class HistorialEmpaque(Base):
    __tablename__ = "historial_empaque"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lote_empaque_id: Mapped[int] = mapped_column(ForeignKey("lotes_empaque.id", ondelete="RESTRICT"), nullable=False, index=True)
    sesion_empaque_id: Mapped[int | None] = mapped_column(ForeignKey("sesiones_empaque.id", ondelete="RESTRICT"))
    accion: Mapped[str] = mapped_column(String(30), nullable=False)
    valores_anteriores: Mapped[dict | None] = mapped_column(JSON)
    valores_nuevos: Mapped[dict] = mapped_column(JSON, nullable=False)
    actor_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    fecha_hora: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)
    motivo: Mapped[str | None] = mapped_column(Text)
