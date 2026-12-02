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


class CasoRevisionPrenda(Base):
    __tablename__ = "casos_revision_prenda"
    __table_args__ = (
        UniqueConstraint("codigo", name="uq_caso_revision_prenda_codigo"),
        CheckConstraint(
            "estado IN ('EN_REVISION', 'EN_PROCESO', 'RESUELTO', "
            "'RESUELTO_PARCIAL', 'RESUELTO_CON_DANO')",
            name="ck_caso_revision_prenda_estado",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    codigo: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    orden_trazo_id: Mapped[int] = mapped_column(
        ForeignKey("ordenes_trazo.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    orden_codigo_snapshot: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    tipo_origen: Mapped[str] = mapped_column(String(15), nullable=False)
    asignacion_taller_id: Mapped[int | None] = mapped_column(
        ForeignKey("asignaciones_taller.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    lote_fusionado_id: Mapped[int | None] = mapped_column(
        ForeignKey("lotes_fusionado.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    recepcion_origen_id: Mapped[int | None] = mapped_column(
        ForeignKey("recepciones_taller.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    lote_origen_id: Mapped[str] = mapped_column(String(80), nullable=False)
    etapa_origen: Mapped[str] = mapped_column(String(30), nullable=False)
    referencia_id: Mapped[int] = mapped_column(
        ForeignKey("referencias.id", ondelete="RESTRICT"), nullable=False
    )
    referencia_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    color_id: Mapped[int] = mapped_column(
        ForeignKey("colores.id", ondelete="RESTRICT"), nullable=False
    )
    color_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    motivo_codigo: Mapped[str] = mapped_column(String(40), nullable=False)
    descripcion: Mapped[str] = mapped_column(Text, nullable=False)
    evidencia: Mapped[str | None] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(String(25), default="EN_REVISION", nullable=False)
    reportado_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    reportado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )


class CasoRevisionDetalleTalla(Base):
    __tablename__ = "casos_revision_detalle_talla"
    __table_args__ = (
        UniqueConstraint("caso_revision_id", "talla", name="uq_revision_caso_talla"),
        CheckConstraint("talla IN ('S', 'M', 'L', 'XL', 'XXL')", name="ck_revision_talla"),
        CheckConstraint(
            "cantidad_en_revision >= 0 AND cantidad_en_arreglo >= 0 "
            "AND cantidad_pendiente_verificacion >= 0 "
            "AND cantidad_reparada_liberada >= 0 AND cantidad_danada >= 0",
            name="ck_revision_cantidades_no_negativas",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    caso_revision_id: Mapped[int] = mapped_column(
        ForeignKey("casos_revision_prenda.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    talla: Mapped[str] = mapped_column(String(5), nullable=False)
    cantidad_en_revision: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cantidad_en_arreglo: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cantidad_pendiente_verificacion: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cantidad_reparada_liberada: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cantidad_danada: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class EventoRevisionPrenda(Base):
    __tablename__ = "eventos_revision_prenda"
    __table_args__ = (
        UniqueConstraint("clave_idempotencia", name="uq_evento_revision_idempotencia"),
        CheckConstraint("cantidad_total > 0", name="ck_evento_revision_cantidad"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    caso_revision_id: Mapped[int] = mapped_column(
        ForeignKey("casos_revision_prenda.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    accion: Mapped[str] = mapped_column(String(35), nullable=False)
    estado_origen: Mapped[str | None] = mapped_column(String(25))
    estado_destino: Mapped[str | None] = mapped_column(String(25))
    cantidades_por_talla: Mapped[dict] = mapped_column(JSON, nullable=False)
    cantidad_total: Mapped[int] = mapped_column(Integer, nullable=False)
    resultado: Mapped[str | None] = mapped_column(String(30))
    motivo: Mapped[str] = mapped_column(String(500), nullable=False)
    evidencia: Mapped[str | None] = mapped_column(Text)
    actor_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    responsable_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True)
    fecha_hora: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
    clave_idempotencia: Mapped[str] = mapped_column(String(100), nullable=False)
    solicitud_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    correccion_de_id: Mapped[int | None] = mapped_column(
        ForeignKey("eventos_revision_prenda.id", ondelete="RESTRICT"), nullable=True
    )
