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


class SolicitudModificacionPreventa(Base):
    __tablename__ = "solicitudes_modificacion_preventa"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('SOLICITADA', 'APROBADA', 'RECHAZADA', 'PENDIENTE_APLICACION', 'APLICADA')",
            name="ck_solicitud_modificacion_preventa_estado",
        ),
        UniqueConstraint("clave_idempotencia", name="uq_solicitud_preventa_idempotencia"),
        UniqueConstraint("clave_aprobacion", name="uq_aprobacion_preventa_idempotencia"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    codigo: Mapped[str] = mapped_column(String(30), unique=True, index=True, nullable=False)
    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos_mayoristas.id", ondelete="RESTRICT"), nullable=False, index=True)
    coleccion_id: Mapped[int] = mapped_column(ForeignKey("colecciones.id", ondelete="RESTRICT"), nullable=False, index=True)
    solicitada_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    solicitada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)
    motivo: Mapped[str] = mapped_column(String(500), nullable=False)
    evidencia_cliente: Mapped[str] = mapped_column(String(300), nullable=False)
    estado: Mapped[str] = mapped_column(String(25), default="SOLICITADA", nullable=False, index=True)
    version_pedido: Mapped[int] = mapped_column(Integer, nullable=False)
    huella_pedido: Mapped[str] = mapped_column(String(64), nullable=False)
    clave_idempotencia: Mapped[str] = mapped_column(String(100), nullable=False)
    hash_solicitud: Mapped[str] = mapped_column(String(64), nullable=False)
    decidida_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), nullable=True)
    decidida_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    motivo_decision: Mapped[str | None] = mapped_column(String(500), nullable=True)
    clave_aprobacion: Mapped[str | None] = mapped_column(String(100), nullable=True)
    resolucion_impacto_produccion: Mapped[str | None] = mapped_column(String(500), nullable=True)
    resultado: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    cancelar_pedido: Mapped[bool] = mapped_column(default=False, nullable=False)


class DetalleSolicitudModificacionPreventa(Base):
    __tablename__ = "detalles_solicitud_modificacion_preventa"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    solicitud_id: Mapped[int] = mapped_column(ForeignKey("solicitudes_modificacion_preventa.id", ondelete="CASCADE"), nullable=False, index=True)
    linea_pedido_id: Mapped[int] = mapped_column(Integer, nullable=False)
    referencia_id: Mapped[int] = mapped_column(ForeignKey("referencias.id", ondelete="RESTRICT"), nullable=False)
    color_id: Mapped[int] = mapped_column(ForeignKey("colores.id", ondelete="RESTRICT"), nullable=False)
    cantidades_antes: Mapped[dict] = mapped_column(JSON, nullable=False)
    cantidades_solicitadas: Mapped[dict] = mapped_column(JSON, nullable=False)
    total_antes: Mapped[int] = mapped_column(Integer, nullable=False)
    total_solicitado: Mapped[int] = mapped_column(Integer, nullable=False)
    retirar: Mapped[bool] = mapped_column(default=False, nullable=False)


class VersionDemandaPreventa(Base):
    __tablename__ = "versiones_demanda_preventa"
    __table_args__ = (
        UniqueConstraint("coleccion_id", "numero_version", name="uq_version_demanda_coleccion_numero"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    coleccion_id: Mapped[int] = mapped_column(ForeignKey("colecciones.id", ondelete="RESTRICT"), nullable=False, index=True)
    numero_version: Mapped[int] = mapped_column(Integer, nullable=False)
    version_anterior_id: Mapped[int | None] = mapped_column(ForeignKey("versiones_demanda_preventa.id", ondelete="RESTRICT"), nullable=True)
    solicitud_id: Mapped[int | None] = mapped_column(ForeignKey("solicitudes_modificacion_preventa.id", ondelete="RESTRICT"), nullable=True, unique=True)
    cantidades_por_variante: Mapped[dict] = mapped_column(JSON, nullable=False)
    total_unidades: Mapped[int] = mapped_column(Integer, nullable=False)
    creada_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    creada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)


class HistorialModificacionPreventa(Base):
    __tablename__ = "historial_modificaciones_preventa"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    solicitud_id: Mapped[int] = mapped_column(ForeignKey("solicitudes_modificacion_preventa.id", ondelete="CASCADE"), nullable=False, index=True)
    accion: Mapped[str] = mapped_column(String(30), nullable=False)
    estado_anterior: Mapped[str | None] = mapped_column(String(25), nullable=True)
    estado_nuevo: Mapped[str | None] = mapped_column(String(25), nullable=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    fecha_hora: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)
    motivo: Mapped[str | None] = mapped_column(Text, nullable=True)
    datos_cambio: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class CancelacionExcepcionalPedidoMayorista(Base):
    __tablename__ = "cancelaciones_excepcionales_pedidos_mayoristas"
    __table_args__ = (
        UniqueConstraint("pedido_id", name="uq_cancelacion_excepcional_pedido"),
        UniqueConstraint("solicitud_id", name="uq_cancelacion_excepcional_solicitud"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos_mayoristas.id", ondelete="RESTRICT"), nullable=False, index=True)
    solicitud_id: Mapped[int] = mapped_column(ForeignKey("solicitudes_modificacion_preventa.id", ondelete="RESTRICT"), nullable=False)
    cancelada_por: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    cancelada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora_utc, nullable=False)
    motivo: Mapped[str] = mapped_column(String(500), nullable=False)
