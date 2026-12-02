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
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


TALLAS_PLAN = ("S", "M", "L", "XL", "XXL")
CANALES_PROPIOS = ("WEB", "WHATSAPP")


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


class ProyeccionVentaLocal(Base):
    __tablename__ = "proyecciones_venta_local"
    __table_args__ = (
        UniqueConstraint(
            "coleccion_id",
            "referencia_id",
            "color_id",
            "talla",
            "canal",
            name="uq_proyeccion_local_variante_canal",
        ),
        CheckConstraint(
            "talla IN ('S', 'M', 'L', 'XL', 'XXL')",
            name="ck_proyeccion_local_talla",
        ),
        CheckConstraint(
            "canal IN ('WEB', 'WHATSAPP')",
            name="ck_proyeccion_local_canal",
        ),
        CheckConstraint(
            "cantidad >= 0",
            name="ck_proyeccion_local_cantidad",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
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
    talla: Mapped[str] = mapped_column(String(5), nullable=False)
    canal: Mapped[str] = mapped_column(String(20), nullable=False)
    cantidad: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    motivo: Mapped[str] = mapped_column(String(300), nullable=False)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id"),
        nullable=False,
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=ahora_utc,
        nullable=False,
    )


class ProyeccionVentaLocalHistorial(Base):
    __tablename__ = "proyecciones_venta_local_historial"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    proyeccion_id: Mapped[int] = mapped_column(
        ForeignKey("proyecciones_venta_local.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    cantidad_anterior: Mapped[int] = mapped_column(Integer, nullable=False)
    cantidad_nueva: Mapped[int] = mapped_column(Integer, nullable=False)
    motivo: Mapped[str] = mapped_column(String(300), nullable=False)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id"),
        nullable=False,
    )
    fecha_hora: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=ahora_utc,
        nullable=False,
    )
    clave_idempotencia: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
    )
    hash_solicitud: Mapped[str] = mapped_column(String(64), nullable=False)


class PlanProduccionColeccion(Base):
    __tablename__ = "planes_produccion_coleccion"
    __table_args__ = (
        UniqueConstraint(
            "coleccion_id",
            "numero_version",
            name="uq_plan_produccion_coleccion_version",
        ),
        UniqueConstraint(
            "clave_idempotencia",
            name="uq_plan_produccion_idempotencia",
        ),
        CheckConstraint(
            "estado IN ('VIGENTE', 'CONGELADO')",
            name="ck_plan_produccion_estado",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    coleccion_id: Mapped[int] = mapped_column(
        ForeignKey("colecciones.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    consolidado_mayorista_id: Mapped[int] = mapped_column(
        ForeignKey("versiones_demanda_preventa.id", ondelete="RESTRICT"),
        nullable=False,
    )
    numero_version: Mapped[int] = mapped_column(Integer, nullable=False)
    version_anterior_id: Mapped[int | None] = mapped_column(
        ForeignKey("planes_produccion_coleccion.id", ondelete="RESTRICT"),
        nullable=True,
    )
    estado: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="VIGENTE",
    )
    total_mayorista: Mapped[int] = mapped_column(Integer, nullable=False)
    total_propio_web: Mapped[int] = mapped_column(Integer, nullable=False)
    total_propio_whatsapp: Mapped[int] = mapped_column(Integer, nullable=False)
    total_planeado: Mapped[int] = mapped_column(Integer, nullable=False)
    motivo: Mapped[str] = mapped_column(String(300), nullable=False)
    clave_idempotencia: Mapped[str] = mapped_column(String(100), nullable=False)
    generado_por: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id"),
        nullable=False,
    )
    generado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=ahora_utc,
        nullable=False,
    )


class PlanProduccionColeccionDetalle(Base):
    __tablename__ = "planes_produccion_coleccion_detalle"
    __table_args__ = (
        UniqueConstraint(
            "plan_id",
            "referencia_id",
            "color_id",
            "talla",
            name="uq_plan_produccion_detalle_variante",
        ),
        CheckConstraint(
            "talla IN ('S', 'M', 'L', 'XL', 'XXL')",
            name="ck_plan_produccion_detalle_talla",
        ),
        CheckConstraint(
            "cantidad_mayorista >= 0 AND "
            "cantidad_propia_web >= 0 AND "
            "cantidad_propia_whatsapp >= 0 AND "
            "cantidad_total_planeada >= 0",
            name="ck_plan_produccion_detalle_cantidades",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("planes_produccion_coleccion.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    referencia_id: Mapped[int] = mapped_column(
        ForeignKey("referencias.id", ondelete="RESTRICT"),
        nullable=False,
    )
    color_id: Mapped[int] = mapped_column(
        ForeignKey("colores.id", ondelete="RESTRICT"),
        nullable=False,
    )
    talla: Mapped[str] = mapped_column(String(5), nullable=False)
    cantidad_mayorista: Mapped[int] = mapped_column(Integer, nullable=False)
    cantidad_propia_web: Mapped[int] = mapped_column(Integer, nullable=False)
    cantidad_propia_whatsapp: Mapped[int] = mapped_column(Integer, nullable=False)
    cantidad_total_planeada: Mapped[int] = mapped_column(Integer, nullable=False)


class PlanProduccionColeccionSnapshot(Base):
    """Versión inmutable del plan y snapshot de la demanda HU-016."""

    __tablename__ = "planes_produccion_coleccion_snapshot"
    __table_args__ = (
        UniqueConstraint(
            "coleccion_id",
            "numero_version",
            name="uq_plan_snapshot_coleccion_version",
        ),
        UniqueConstraint(
            "clave_idempotencia",
            name="uq_plan_snapshot_idempotencia",
        ),
        CheckConstraint(
            "estado IN ('VIGENTE', 'CONGELADO')",
            name="ck_plan_snapshot_estado",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    coleccion_id: Mapped[int] = mapped_column(
        ForeignKey("colecciones.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    numero_version: Mapped[int] = mapped_column(Integer, nullable=False)
    version_anterior_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "planes_produccion_coleccion_snapshot.id",
            ondelete="RESTRICT",
        ),
        nullable=True,
    )
    consolidado_mayorista_hash: Mapped[str] = mapped_column(
        String(64), nullable=False
    )
    consolidado_mayorista_snapshot: Mapped[dict] = mapped_column(
        JSON, nullable=False
    )
    detalle: Mapped[list] = mapped_column(JSON, nullable=False)
    hash_proyecciones: Mapped[str] = mapped_column(String(64), nullable=False)
    estado: Mapped[str] = mapped_column(
        String(20), default="VIGENTE", nullable=False
    )
    total_mayorista: Mapped[int] = mapped_column(Integer, nullable=False)
    total_propio_web: Mapped[int] = mapped_column(Integer, nullable=False)
    total_propio_whatsapp: Mapped[int] = mapped_column(Integer, nullable=False)
    total_planeado: Mapped[int] = mapped_column(Integer, nullable=False)
    motivo: Mapped[str] = mapped_column(String(300), nullable=False)
    clave_idempotencia: Mapped[str] = mapped_column(String(100), nullable=False)
    hash_solicitud: Mapped[str] = mapped_column(String(64), nullable=False)
    generado_por: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id"), nullable=False
    )
    generado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, nullable=False
    )
