from sqlalchemy.orm import Session

from app.domain.produccion import (
    OrdenProduccion,
    OrdenProduccionLinea,
    OrdenEtapaProgramacion,
    OrdenHistorial,
    EtapaRegistro,
    EtapaConsumoInsumo,
    EtapaHistorial,
)


class ProduccionRepository:
    """
    Acceso a datos del módulo de producción.

    Conserva las operaciones existentes de HU-027 y agrega consultas e
    inserciones para la ejecución y trazabilidad de etapas de HU-028.

    Las reglas de negocio (permisos, secuencia, cierre, reapertura,
    idempotencia y balances) deben validarse en ProduccionService.
    """

    def __init__(self, db: Session):
        self.db = db

    # ==========================================
    # CONSULTAS DE ÓRDENES - HU-027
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
    # CONSULTAS DE PROGRAMACIÓN DE ETAPAS - HU-027
    # ==========================================

    def obtener_etapa_programada(
        self,
        etapa_programacion_id: int,
    ) -> OrdenEtapaProgramacion | None:
        return self.db.get(OrdenEtapaProgramacion, etapa_programacion_id)

    def listar_etapas_orden(
        self,
        orden_id: int,
        estado: str | None = None,
        etapa: str | None = None,
    ) -> list[OrdenEtapaProgramacion]:
        consulta = (
            self.db.query(OrdenEtapaProgramacion)
            .join(
                OrdenProduccionLinea,
                OrdenProduccionLinea.id == OrdenEtapaProgramacion.linea_id,
            )
            .filter(OrdenProduccionLinea.orden_id == orden_id)
        )

        if estado:
            consulta = consulta.filter(
                OrdenEtapaProgramacion.estado == estado.strip().upper()
            )

        if etapa:
            consulta = consulta.filter(
                OrdenEtapaProgramacion.etapa == etapa.strip().upper()
            )

        return consulta.order_by(
            OrdenProduccionLinea.id.asc(),
            OrdenEtapaProgramacion.secuencia.asc(),
            OrdenEtapaProgramacion.id.asc(),
        ).all()

    def listar_etapas_linea(
        self,
        linea_id: int,
    ) -> list[OrdenEtapaProgramacion]:
        return (
            self.db.query(OrdenEtapaProgramacion)
            .filter(OrdenEtapaProgramacion.linea_id == linea_id)
            .order_by(
                OrdenEtapaProgramacion.secuencia.asc(),
                OrdenEtapaProgramacion.id.asc(),
            )
            .all()
        )

    # ==========================================
    # CONSULTAS DE EJECUCIÓN - HU-028
    # ==========================================

    def obtener_registro_etapa(
        self,
        registro_id: int,
    ) -> EtapaRegistro | None:
        return self.db.get(EtapaRegistro, registro_id)

    def obtener_registro_por_event_id(
        self,
        event_id: str,
    ) -> EtapaRegistro | None:
        return (
            self.db.query(EtapaRegistro)
            .filter(EtapaRegistro.event_id == event_id)
            .first()
        )

    def listar_registros_etapa(
        self,
        etapa_programacion_id: int,
    ) -> list[EtapaRegistro]:
        return (
            self.db.query(EtapaRegistro)
            .filter(
                EtapaRegistro.etapa_programacion_id
                == etapa_programacion_id
            )
            .order_by(
                EtapaRegistro.fecha_inicio.asc(),
                EtapaRegistro.id.asc(),
            )
            .all()
        )

    def listar_registros_orden(
        self,
        orden_id: int,
    ) -> list[EtapaRegistro]:
        return (
            self.db.query(EtapaRegistro)
            .join(
                OrdenEtapaProgramacion,
                OrdenEtapaProgramacion.id
                == EtapaRegistro.etapa_programacion_id,
            )
            .join(
                OrdenProduccionLinea,
                OrdenProduccionLinea.id == OrdenEtapaProgramacion.linea_id,
            )
            .filter(OrdenProduccionLinea.orden_id == orden_id)
            .order_by(
                OrdenProduccionLinea.id.asc(),
                OrdenEtapaProgramacion.secuencia.asc(),
                EtapaRegistro.fecha_inicio.asc(),
                EtapaRegistro.id.asc(),
            )
            .all()
        )

    # ==========================================
    # CONSULTAS DE CONSUMOS - HU-028
    # ==========================================

    def listar_consumos_registro(
        self,
        registro_id: int,
    ) -> list[EtapaConsumoInsumo]:
        return (
            self.db.query(EtapaConsumoInsumo)
            .filter(EtapaConsumoInsumo.registro_id == registro_id)
            .order_by(EtapaConsumoInsumo.id.asc())
            .all()
        )

    # ==========================================
    # CONSULTAS DE HISTORIAL DE ETAPAS - HU-028
    # ==========================================

    def listar_historial_etapa(
        self,
        etapa_programacion_id: int,
    ) -> list[EtapaHistorial]:
        return (
            self.db.query(EtapaHistorial)
            .filter(
                EtapaHistorial.etapa_programacion_id
                == etapa_programacion_id
            )
            .order_by(
                EtapaHistorial.fecha.desc(),
                EtapaHistorial.id.desc(),
            )
            .all()
        )

    # ==========================================
    # INSERCIONES - HU-027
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
    # INSERCIONES - HU-028
    # ==========================================

    def agregar_registro_etapa(
        self,
        registro: EtapaRegistro,
    ) -> EtapaRegistro:
        self.db.add(registro)
        self.db.flush()
        return registro

    def agregar_consumo_etapa(
        self,
        consumo: EtapaConsumoInsumo,
    ) -> EtapaConsumoInsumo:
        self.db.add(consumo)
        self.db.flush()
        return consumo

    def agregar_historial_etapa(
        self,
        historial: EtapaHistorial,
    ) -> EtapaHistorial:
        self.db.add(historial)
        self.db.flush()
        return historial

    def agregar_consumos_etapa(
        self,
        consumos: list[EtapaConsumoInsumo],
    ) -> list[EtapaConsumoInsumo]:
        if not consumos:
            return []

        self.db.add_all(consumos)
        self.db.flush()
        return consumos

    # ==========================================
    # ACTUALIZACIONES
    # ==========================================

    def actualizar_orden(self, orden: OrdenProduccion) -> OrdenProduccion:
        self.db.add(orden)
        self.db.flush()
        return orden

    def actualizar_etapa(
        self,
        etapa: OrdenEtapaProgramacion,
    ) -> OrdenEtapaProgramacion:
        self.db.add(etapa)
        self.db.flush()
        return etapa

    # ==========================================
    # TRANSACCIONES
    # ==========================================

    def guardar_cambios(self) -> None:
        self.db.commit()

    def deshacer_cambios(self) -> None:
        self.db.rollback()
