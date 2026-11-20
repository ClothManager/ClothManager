
from sqlalchemy.orm import Session

from app.domain.produccion import (
    OrdenProduccion,
    OrdenProduccionLinea,
    OrdenHistorial,
)


class ProduccionRepository:

    def __init__(self, db: Session):
        self.db = db

    # ==========================================
    # CONSULTAS
    # ==========================================

    def obtener_por_codigo(self, codigo: str) -> OrdenProduccion | None:
        return (
            self.db.query(OrdenProduccion)
            .filter(OrdenProduccion.codigo == codigo)
            .first()
        )

    def obtener_por_id(self, orden_id: int) -> OrdenProduccion | None:
        return self.db.get(OrdenProduccion, orden_id)

    def obtener_lineas(self, orden_id: int) -> list[OrdenProduccionLinea]:
        return (
            self.db.query(OrdenProduccionLinea)
            .filter(OrdenProduccionLinea.orden_id == orden_id)
            .order_by(OrdenProduccionLinea.id.asc())
            .all()
        )

    def listar_ordenes(self) -> list[OrdenProduccion]:
        return (
            self.db.query(OrdenProduccion)
            .order_by(OrdenProduccion.id.desc())
            .all()
        )

    def listar_historial(self, orden_id: int) -> list[OrdenHistorial]:
        return (
            self.db.query(OrdenHistorial)
            .filter(OrdenHistorial.orden_id == orden_id)
            .order_by(OrdenHistorial.fecha.desc())
            .all()
        )

    # ==========================================
    # INSERCIONES
    # ==========================================

    def agregar_orden(self, orden: OrdenProduccion) -> OrdenProduccion:
        self.db.add(orden)
        self.db.flush()
        return orden

    def agregar_linea(
        self,
        linea: OrdenProduccionLinea,
    ) -> OrdenProduccionLinea:
        self.db.add(linea)
        self.db.flush()
        return linea

    def agregar_historial(self, historial: OrdenHistorial) -> OrdenHistorial:
        self.db.add(historial)
        self.db.flush()
        return historial

    # ==========================================
    # TRANSACCIONES
    # ==========================================

    def guardar_cambios(self) -> None:
        self.db.commit()

    def deshacer_cambios(self) -> None:
        self.db.rollback()
