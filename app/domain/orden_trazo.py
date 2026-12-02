from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


class OrdenTrazo(Base):
    __tablename__ = "ordenes_trazo"
    __table_args__ = (
        UniqueConstraint("codigo", name="uq_orden_trazo_codigo"),
        UniqueConstraint(
            "coleccion_id",
            "version_plan_id",
            "referencia_id",
            "color_id",
            name="uq_orden_trazo_plan_variante",
        ),
        CheckConstraint(
            "estado IN ('PENDIENTE_TRAZO', 'TRAZO_ASIGNADO', 'EN_CORTE', "
            "'CORTE_COMPLETADO', 'CORTE_COMPLETO', 'CORTE_PARCIAL', "
            "'CORTE_CERRADO_DIFERENCIA', 'CANCELADA')",
            name="ck_orden_trazo_estado",
        ),
        CheckConstraint("cantidad_total > 0", name="ck_orden_trazo_total"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    codigo: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    coleccion_id: Mapped[int] = mapped_column(
        ForeignKey("colecciones.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    referencia_id: Mapped[int] = mapped_column(
        ForeignKey("referencias.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    color_id: Mapped[int] = mapped_column(
        ForeignKey("colores.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    version_plan_id: Mapped[int] = mapped_column(
        ForeignKey("planes_produccion_coleccion_snapshot.id", ondelete="RESTRICT"),
        nullable=False,
    )
    numero_version_plan: Mapped[int] = mapped_column(Integer, nullable=False)
    coleccion_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    referencia_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    color_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    hash_plan_snapshot: Mapped[str] = mapped_column(String(64), nullable=False)
    estado: Mapped[str] = mapped_column(
        String(25), default="PENDIENTE_TRAZO", nullable=False, index=True
    )
    cantidad_total: Mapped[int] = mapped_column(Integer, nullable=False)
    observacion: Mapped[str | None] = mapped_column(String(300), nullable=True)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
    creado_por: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id"), nullable=False
    )
    tallas: Mapped[list["OrdenTrazoTalla"]] = relationship(
        back_populates="orden",
        cascade="all, delete-orphan",
        order_by="OrdenTrazoTalla.id",
    )


class OrdenTrazoTalla(Base):
    __tablename__ = "ordenes_trazo_tallas"
    __table_args__ = (
        UniqueConstraint(
            "orden_trazo_id",
            "talla",
            name="uq_orden_trazo_talla",
        ),
        CheckConstraint(
            "talla IN ('S', 'M', 'L', 'XL', 'XXL')",
            name="ck_orden_trazo_talla_codigo",
        ),
        CheckConstraint(
            "cantidad_objetivo >= 0 AND cantidad_mayorista >= 0",
            name="ck_orden_trazo_talla_cantidades",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    orden_trazo_id: Mapped[int] = mapped_column(
        ForeignKey("ordenes_trazo.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    talla: Mapped[str] = mapped_column(String(5), nullable=False)
    cantidad_objetivo: Mapped[int] = mapped_column(Integer, nullable=False)
    cantidad_mayorista: Mapped[int] = mapped_column(Integer, nullable=False)
    orden: Mapped[OrdenTrazo] = relationship(back_populates="tallas")
