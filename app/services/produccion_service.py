from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4
import json

from fastapi import HTTPException, status

from app.domain.produccion import (
    OrdenProduccion,
    OrdenProduccionLinea,
    OrdenEtapaProgramacion,
    OrdenHistorial,
    EtapaRegistro,
    EtapaConsumoInsumo,
    EtapaHistorial,
)
from app.domain.usuario import Usuario
from app.repositories.produccion_repository import ProduccionRepository


ETAPAS_VALIDAS = {
    "TRAZO", "CORTE", "FUSIONADO", "ENSAMBLE",
    "CALIDAD", "EMPAQUE", "BODEGA",
}
ESTADOS_ORDEN_EJECUTABLES = {"PLANIFICADA", "LISTA", "EN_PROCESO"}
ESTADOS_ETAPA_INICIABLES = {"PENDIENTE", "REABIERTA"}
ESTADOS_ETAPA_TERMINALES = {"CERRADA", "COMPLETADA"}


def _decimal(valor) -> Decimal:
    return Decimal(str(valor if valor is not None else 0))


def _json_seguro(valor):
    """Convierte Decimal/datetime y estructuras anidadas a valores JSON."""
    if isinstance(valor, Decimal):
        return str(valor)
    if isinstance(valor, datetime):
        return valor.isoformat()
    if isinstance(valor, dict):
        return {str(k): _json_seguro(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_json_seguro(v) for v in valor]
    return valor


class ProduccionService:
    def __init__(self, repositorio: ProduccionRepository):
        self.repositorio = repositorio

    # ==========================================
    # UTILIDADES
    # ==========================================

    def _ahora(self) -> datetime:
        return datetime.now(timezone.utc)

    def _error(self, codigo: int, mensaje: str):
        raise HTTPException(status_code=codigo, detail=mensaje)

    def _obtener_usuario_activo(self, usuario_id: int) -> Usuario:
        usuario = self.repositorio.db.get(Usuario, usuario_id)
        if usuario is None or usuario.estado != "ACTIVO":
            self._error(422, "El usuario no existe o está inactivo")
        return usuario

    def _obtener_etapa(self, etapa_programacion_id: int):
        etapa = self.repositorio.obtener_etapa_programada(etapa_programacion_id)
        if etapa is None:
            self._error(404, "La etapa programada no existe")
        return etapa

    def _obtener_linea_y_orden(self, etapa: OrdenEtapaProgramacion):
        linea = self.repositorio.db.get(OrdenProduccionLinea, etapa.linea_id)
        if linea is None:
            self._error(404, "No se encontró la línea de producción de la etapa")

        orden = self.repositorio.obtener_por_id(linea.orden_id)
        if orden is None:
            self._error(404, "No se encontró la orden de producción")
        return linea, orden

    def _registrar_historial_etapa(
        self,
        etapa_id: int,
        actor_id: int,
        accion: str,
        antes: dict | None = None,
        despues: dict | None = None,
        motivo: str | None = None,
        registro_id: int | None = None,
        trace_id: str | None = None,
    ):
        historial = EtapaHistorial(
            etapa_programacion_id=etapa_id,
            registro_id=registro_id,
            accion=accion,
            antes=_json_seguro(antes),
            despues=_json_seguro(despues),
            actor_id=actor_id,
            fecha=self._ahora(),
            motivo=motivo,
            trace_id=trace_id,
        )
        self.repositorio.agregar_historial_etapa(historial)
        return historial

    def _validar_asignacion(
        self,
        etapa: OrdenEtapaProgramacion,
        actor_id: int,
        es_supervisor: bool = False,
    ):
        if es_supervisor:
            return
        if etapa.responsable_id is None or etapa.responsable_id != actor_id:
            self._error(
                403,
                "El usuario no está asignado como responsable de esta etapa",
            )

    def _validar_etapa_previa(self, etapa: OrdenEtapaProgramacion):
        etapas_linea = self.repositorio.listar_etapas_linea(etapa.linea_id)
        anteriores = [
            e for e in etapas_linea
            if (e.secuencia, e.id) < (etapa.secuencia, etapa.id)
        ]
        if not anteriores:
            return

        etapa_previa = max(anteriores, key=lambda e: (e.secuencia, e.id))
        if etapa_previa.estado not in ESTADOS_ETAPA_TERMINALES:
            self._error(
                409,
                "No se puede iniciar esta etapa: la etapa anterior "
                "todavía no está cerrada",
            )

    def _normalizar_datos(self, datos):
        if hasattr(datos, "model_dump"):
            return datos.model_dump()
        return dict(datos)

    # ==========================================
    # CREAR ORDEN DE PRODUCCIÓN - HU-027
    # ==========================================

    def crear_orden(self, datos: dict, responsable_id: int):
        responsable = self._obtener_usuario_activo(responsable_id)

        tipo = datos["tipo"].upper()
        cliente_maquila_id = datos.get("cliente_maquila_id")

        if tipo == "MAQUILA" and cliente_maquila_id is None:
            self._error(422, "El cliente es obligatorio para órdenes de maquila")
        if tipo == "PROPIA" and cliente_maquila_id is not None:
            self._error(422, "Una orden PROPIA no debe tener cliente de maquila")

        lineas = datos.get("lineas", [])
        if not lineas:
            self._error(422, "La orden debe contener al menos una línea")

        cantidad_total = sum(
            (_decimal(linea["cantidad_objetivo"]) for linea in lineas),
            Decimal("0"),
        )
        if cantidad_total <= 0:
            self._error(422, "La cantidad total debe ser mayor que cero")

        codigo = (
            f"OP-{self._ahora():%Y%m%d}-"
            f"{uuid4().hex[:8].upper()}"
        )

        orden = OrdenProduccion(
            codigo=codigo,
            tipo=tipo,
            coleccion_id=datos.get("coleccion_id"),
            cliente_maquila_id=cliente_maquila_id,
            pedido_origen_id=datos.get("pedido_origen_id"),
            prioridad=datos.get("prioridad", "NORMAL"),
            estado="BORRADOR",
            fecha_inicio_programada=datos.get("fecha_inicio_programada"),
            fecha_fin_programada=datos.get("fecha_fin_programada"),
            responsable_id=datos.get("responsable_id") or responsable_id,
            cantidad_planificada=cantidad_total,
            cantidad_producida=Decimal("0"),
            version=1,
            creado_por=responsable.id,
        )

        try:
            self.repositorio.agregar_orden(orden)

            for linea_datos in lineas:
                linea = OrdenProduccionLinea(
                    orden_id=orden.id,
                    producto_id=linea_datos["producto_id"],
                    variante_id=linea_datos["variante_id"],
                    sku_snapshot=linea_datos["sku_snapshot"].strip(),
                    cantidad_objetivo=_decimal(linea_datos["cantidad_objetivo"]),
                    cantidad_buena=Decimal("0"),
                    cantidad_rechazada=Decimal("0"),
                    unidad_id=linea_datos.get("unidad_id"),
                    version=1,
                )
                self.repositorio.agregar_linea(linea)

            self.repositorio.agregar_historial(
                OrdenHistorial(
                    orden_id=orden.id,
                    accion="CREAR_ORDEN",
                    antes=None,
                    despues={
                        "codigo": orden.codigo,
                        "tipo": orden.tipo,
                        "prioridad": orden.prioridad,
                        "estado": orden.estado,
                        "cantidad_planificada": str(cantidad_total),
                        "lineas": len(lineas),
                    },
                    actor_id=responsable_id,
                    motivo="Creación de orden de producción",
                )
            )
            self.repositorio.guardar_cambios()
            return orden
        except Exception:
            self.repositorio.deshacer_cambios()
            raise

    # ==========================================
    # CONSULTAS DE ÓRDENES - HU-027
    # ==========================================

    def obtener_orden(self, orden_id: int):
        orden = self.repositorio.obtener_por_id(orden_id)
        if orden is None:
            self._error(404, "Orden de producción no encontrada")
        return orden

    def listar_ordenes(self):
        return self.repositorio.listar_ordenes()

    # ==========================================
    # CAMBIAR PRIORIDAD - HU-027
    # ==========================================

    def cambiar_prioridad(
        self,
        orden_id: int,
        nueva_prioridad: str,
        responsable_id: int,
        motivo: str,
    ):
        orden = self.obtener_orden(orden_id)
        nueva_prioridad = nueva_prioridad.strip().upper()
        prioridades = {"BAJA", "NORMAL", "ALTA", "URGENTE"}

        if nueva_prioridad not in prioridades:
            self._error(422, "La prioridad indicada no es válida")
        if not motivo or not motivo.strip():
            self._error(422, "Debe indicar el motivo del cambio de prioridad")
        if orden.prioridad == nueva_prioridad:
            self._error(409, "La orden ya tiene esa prioridad")

        try:
            anterior = orden.prioridad
            orden.prioridad = nueva_prioridad
            orden.version += 1
            orden.actualizado_en = self._ahora()
            self.repositorio.agregar_historial(
                OrdenHistorial(
                    orden_id=orden.id,
                    accion="CAMBIAR_PRIORIDAD",
                    antes={"prioridad": anterior},
                    despues={"prioridad": nueva_prioridad},
                    actor_id=responsable_id,
                    motivo=motivo.strip(),
                )
            )
            self.repositorio.guardar_cambios()
            return orden
        except Exception:
            self.repositorio.deshacer_cambios()
            raise

    # ==========================================
    # PROGRAMAR ORDEN - HU-027
    # ==========================================

    def programar_orden(
        self,
        orden_id: int,
        fecha_inicio: datetime,
        fecha_fin: datetime,
        responsable_id: int,
        motivo: str | None = None,
    ):
        orden = self.obtener_orden(orden_id)
        if orden.estado not in {"BORRADOR", "PLANIFICADA"}:
            self._error(
                409,
                "Solo se pueden programar órdenes en BORRADOR o completar "
                "la creación inicial de etapas de una orden PLANIFICADA",
            )
        if fecha_fin <= fecha_inicio:
            self._error(422, "La fecha final debe ser posterior a la inicial")

        # Flujo estándar inicial de producción. Se crea por cada línea.
        # Las fechas de cada etapa heredan la ventana general de la orden;
        # la asignación detallada de talleres/capacidad puede ajustarse después.
        etapas_estandar = (
            "TRAZO",
            "CORTE",
            "FUSIONADO",
            "ENSAMBLE",
            "CALIDAD",
            "EMPAQUE",
            "BODEGA",
        )

        lineas = self.repositorio.obtener_lineas(orden.id)
        if not lineas:
            self._error(409, "No se puede programar una orden sin líneas de producción")

        etapas_existentes = [
            etapa
            for linea in lineas
            for etapa in self.repositorio.listar_etapas_linea(linea.id)
        ]
        es_completar_etapas = orden.estado == "PLANIFICADA"
        if es_completar_etapas and etapas_existentes:
            self._error(
                409,
                "La orden ya tiene etapas programadas; no se crearán duplicados",
            )

        try:
            antes = {
                "estado": orden.estado,
                "fecha_inicio_programada": orden.fecha_inicio_programada,
                "fecha_fin_programada": orden.fecha_fin_programada,
            }

            orden.fecha_inicio_programada = fecha_inicio
            orden.fecha_fin_programada = fecha_fin
            orden.estado = "PLANIFICADA"
            orden.version += 1
            orden.actualizado_en = self._ahora()

            etapas_creadas = 0
            responsable_etapas = orden.responsable_id or responsable_id

            for linea in lineas:
                # Evita duplicar etapas si en el futuro se reutiliza este flujo.
                existentes = self.repositorio.listar_etapas_linea(linea.id)
                if existentes:
                    self._error(
                        409,
                        f"La línea {linea.id} ya tiene etapas programadas; "
                        "revise la programación antes de continuar",
                    )

                for secuencia, nombre_etapa in enumerate(etapas_estandar, start=1):
                    etapa_programada = OrdenEtapaProgramacion(
                        linea_id=linea.id,
                        etapa=nombre_etapa,
                        secuencia=secuencia,
                        responsable_id=responsable_etapas,
                        taller_id=None,
                        fecha_inicio_programada=fecha_inicio,
                        fecha_fin_programada=fecha_fin,
                        capacidad_asignada=None,
                        estado="PENDIENTE",
                        version=1,
                    )
                    self.repositorio.db.add(etapa_programada)
                    etapas_creadas += 1

            self.repositorio.agregar_historial(
                OrdenHistorial(
                    orden_id=orden.id,
                    accion=(
                        "COMPLETAR_ETAPAS_PROGRAMACION"
                        if es_completar_etapas
                        else "PROGRAMAR_ORDEN"
                    ),
                    antes=_json_seguro(antes),
                    despues={
                        "estado": orden.estado,
                        "fecha_inicio_programada": fecha_inicio.isoformat(),
                        "fecha_fin_programada": fecha_fin.isoformat(),
                        "lineas_programadas": len(lineas),
                        "etapas_creadas": etapas_creadas,
                        "flujo_etapas": list(etapas_estandar),
                    },
                    actor_id=responsable_id,
                    motivo=(
                        motivo or (
                            "Creación de etapas para orden previamente planificada"
                            if es_completar_etapas
                            else "Programación inicial"
                        )
                    ),
                )
            )
            self.repositorio.guardar_cambios()
            return orden
        except Exception:
            self.repositorio.deshacer_cambios()
            raise

    # ==========================================
    # CANCELAR ORDEN - HU-027
    # ==========================================

    def cancelar_orden(
        self,
        orden_id: int,
        responsable_id: int,
        motivo: str,
    ):
        orden = self.obtener_orden(orden_id)
        if orden.estado in {"COMPLETADA", "CANCELADA"}:
            self._error(409, "No se puede cancelar una orden completada o cancelada")
        if not motivo or not motivo.strip():
            self._error(422, "Debe indicar el motivo de cancelación")

        try:
            estado_anterior = orden.estado
            cantidad_producida = orden.cantidad_producida
            orden.estado = "CANCELADA"
            orden.motivo_cancelacion = motivo.strip()
            orden.version += 1
            orden.actualizado_en = self._ahora()

            self.repositorio.agregar_historial(
                OrdenHistorial(
                    orden_id=orden.id,
                    accion="CANCELAR_ORDEN",
                    antes={
                        "estado": estado_anterior,
                        "cantidad_producida": str(cantidad_producida),
                    },
                    despues={
                        "estado": "CANCELADA",
                        "cantidad_producida": str(cantidad_producida),
                    },
                    actor_id=responsable_id,
                    motivo=motivo.strip(),
                )
            )
            self.repositorio.guardar_cambios()
            return orden
        except Exception:
            self.repositorio.deshacer_cambios()
            raise

    # ==========================================
    # HU-028 - LISTAR ETAPAS DE UNA ORDEN
    # ==========================================

    def listar_etapas_orden(
        self,
        orden_id: int,
        estado: str | None = None,
        etapa: str | None = None,
    ):
        self.obtener_orden(orden_id)
        if estado:
            estado = estado.strip().upper()
        if etapa:
            etapa = etapa.strip().upper()
            if etapa not in ETAPAS_VALIDAS:
                self._error(422, "La etapa indicada no es válida")
        return self.repositorio.listar_etapas_orden(
            orden_id=orden_id,
            estado=estado,
            etapa=etapa,
        )

    # ==========================================
    # HU-028 - REGISTRAR EJECUCIÓN DE ETAPA
    # ==========================================

    def registrar_ejecucion_etapa(
        self,
        etapa_programacion_id: int,
        datos,
        actor_id: int,
        es_supervisor: bool = False,
        trace_id: str | None = None,
    ):
        etapa = self._obtener_etapa(etapa_programacion_id)
        linea, orden = self._obtener_linea_y_orden(etapa)
        self._obtener_usuario_activo(actor_id)
        self._validar_asignacion(etapa, actor_id, es_supervisor)

        if orden.estado not in ESTADOS_ORDEN_EJECUTABLES:
            self._error(
                409,
                "La orden debe estar programada y habilitada para ejecución",
            )
        if etapa.estado not in ESTADOS_ETAPA_INICIABLES | {"EN_PROCESO"}:
            self._error(409, "La etapa no admite nuevos registros en su estado actual")

        self._validar_etapa_previa(etapa)
        datos = self._normalizar_datos(datos)

        # Idempotencia: el mismo event_id no crea una segunda ejecución.
        existente = self.repositorio.obtener_registro_por_event_id(
            datos["event_id"]
        )
        if existente is not None:
            if existente.etapa_programacion_id == etapa_programacion_id:
                return existente
            self._error(409, "El event_id ya fue utilizado en otra etapa")

        tipo_registro = datos.get("tipo_registro", "NORMAL").upper()
        origen_id = datos.get("registro_origen_id")
        if tipo_registro in {"AJUSTE", "REVERSO"}:
            if origen_id is None:
                self._error(422, "El ajuste o reversión requiere registro de origen")
            origen = self.repositorio.obtener_registro_etapa(origen_id)
            if origen is None or origen.etapa_programacion_id != etapa.id:
                self._error(404, "El registro de origen no existe en esta etapa")
            if not es_supervisor:
                self._error(403, "Solo un supervisor puede registrar ajustes o reversiones")

        operador_id = datos["operador_id"]
        operador = self.repositorio.db.get(Usuario, operador_id)
        if operador is None or operador.estado != "ACTIVO":
            self._error(422, "El operador no existe o está inactivo")
        if not es_supervisor and operador_id != actor_id:
            self._error(403, "Solo puede registrar ejecución a su propio nombre")

        fecha_inicio = datos["fecha_inicio"]
        fecha_fin = datos["fecha_fin"]
        if fecha_fin < fecha_inicio:
            self._error(422, "La fecha final no puede ser anterior a la inicial")

        recibida = _decimal(datos["cantidad_recibida"])
        procesada = _decimal(datos["cantidad_procesada"])
        buena = _decimal(datos["cantidad_buena"])
        rechazada = _decimal(datos["cantidad_rechazada"])
        desperdicio = _decimal(datos.get("desperdicio", 0))

        if min(recibida, procesada, buena, rechazada, desperdicio) < 0:
            self._error(422, "Las cantidades no pueden ser negativas")
        if procesada > recibida:
            self._error(422, "La cantidad procesada no puede superar la recibida")
        if buena + rechazada > procesada:
            self._error(422, "La cantidad buena y rechazada no puede superar la procesada")
        if desperdicio > 0 and not datos.get("motivo_desperdicio"):
            self._error(422, "Debe indicar el motivo del desperdicio")

        # Un evento normal no debe exceder el objetivo de la línea.
        # Los ajustes/reversiones quedan sujetos a revisión de supervisor.
        if tipo_registro == "NORMAL":
            registros_previos = self.repositorio.listar_registros_etapa(etapa.id)
            procesado_acumulado = sum(
                (_decimal(r.cantidad_procesada) for r in registros_previos
                 if r.tipo_registro == "NORMAL"),
                Decimal("0"),
            )
            if procesado_acumulado + procesada > _decimal(linea.cantidad_objetivo):
                self._error(
                    409,
                    "La cantidad procesada acumulada supera el objetivo de la línea",
                )

        registro = EtapaRegistro(
            etapa_programacion_id=etapa.id,
            event_id=datos["event_id"],
            lote_codigo=datos.get("lote_codigo"),
            operador_id=operador_id,
            taller_id=datos.get("taller_id") or etapa.taller_id,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            cantidad_recibida=recibida,
            cantidad_procesada=procesada,
            cantidad_buena=buena,
            cantidad_rechazada=rechazada,
            unidad_id=datos["unidad_id"],
            desperdicio=desperdicio,
            motivo_desperdicio=datos.get("motivo_desperdicio"),
            incidencias=_json_seguro(datos.get("incidencias", [])),
            observacion=datos.get("observacion"),
            tipo_registro=tipo_registro,
            registro_origen_id=origen_id,
            creado_por=actor_id,
            trace_id=trace_id or uuid4().hex,
        )

        try:
            self.repositorio.agregar_registro_etapa(registro)

            consumos = []
            for consumo_datos in datos.get("consumos", []):
                consumo = EtapaConsumoInsumo(
                    registro_id=registro.id,
                    insumo_id=consumo_datos["insumo_id"],
                    lote_insumo=consumo_datos.get("lote_insumo"),
                    cantidad=_decimal(consumo_datos["cantidad"]),
                    unidad_id=consumo_datos["unidad_id"],
                    bodega_id=consumo_datos.get("bodega_id"),
                    costo_unitario_snapshot=(
                        _decimal(consumo_datos["costo_unitario_snapshot"])
                        if consumo_datos.get("costo_unitario_snapshot") is not None
                        else None
                    ),
                    estado_integracion="PENDIENTE",
                )
                consumos.append(consumo)

            self.repositorio.agregar_consumos_etapa(consumos)

            estado_anterior = etapa.estado
            etapa.estado = "EN_PROCESO"
            etapa.version += 1
            self.repositorio.actualizar_etapa(etapa)

            if orden.estado in {"PLANIFICADA", "LISTA"}:
                orden.estado = "EN_PROCESO"
                orden.fecha_inicio_real = fecha_inicio
                orden.version += 1
                orden.actualizado_en = self._ahora()
                self.repositorio.actualizar_orden(orden)

            self._registrar_historial_etapa(
                etapa_id=etapa.id,
                actor_id=actor_id,
                accion="REGISTRAR_EJECUCION",
                antes={"estado_etapa": estado_anterior},
                despues={
                    "estado_etapa": etapa.estado,
                    "registro_id": registro.id,
                    "event_id": registro.event_id,
                    "tipo_registro": registro.tipo_registro,
                    "cantidad_procesada": str(procesada),
                    "consumos_registrados": len(consumos),
                },
                motivo="Registro de ejecución de etapa",
                registro_id=registro.id,
                trace_id=registro.trace_id,
            )

            self.repositorio.guardar_cambios()
            return registro
        except Exception:
            self.repositorio.deshacer_cambios()
            raise

    # ==========================================
    # HU-028 - CONSULTAR REGISTROS DE ETAPA
    # ==========================================

    def listar_registros_etapa(
        self,
        etapa_programacion_id: int,
        actor_id: int,
        es_supervisor: bool = False,
    ):
        etapa = self._obtener_etapa(etapa_programacion_id)
        self._obtener_usuario_activo(actor_id)
        self._validar_asignacion(etapa, actor_id, es_supervisor)
        return self.repositorio.listar_registros_etapa(etapa.id)

    # ==========================================
    # HU-028 - CERRAR ETAPA
    # ==========================================

    def cerrar_etapa(
        self,
        etapa_programacion_id: int,
        actor_id: int,
        motivo: str | None = None,
        es_supervisor: bool = False,
        trace_id: str | None = None,
    ):
        etapa = self._obtener_etapa(etapa_programacion_id)
        _, orden = self._obtener_linea_y_orden(etapa)
        self._obtener_usuario_activo(actor_id)
        self._validar_asignacion(etapa, actor_id, es_supervisor)

        if etapa.estado in ESTADOS_ETAPA_TERMINALES:
            self._error(409, "La etapa ya está cerrada")
        if etapa.estado != "EN_PROCESO":
            self._error(409, "Solo se puede cerrar una etapa en ejecución")

        registros = self.repositorio.listar_registros_etapa(etapa.id)
        if not registros:
            self._error(409, "No se puede cerrar una etapa sin registros")

        recibida = sum((_decimal(r.cantidad_recibida) for r in registros), Decimal("0"))
        procesada = sum((_decimal(r.cantidad_procesada) for r in registros), Decimal("0"))
        buena = sum((_decimal(r.cantidad_buena) for r in registros), Decimal("0"))
        rechazada = sum((_decimal(r.cantidad_rechazada) for r in registros), Decimal("0"))

        if procesada != recibida:
            self._error(
                409,
                "No se puede cerrar: la cantidad recibida y procesada "
                "deben estar balanceadas",
            )
        if buena + rechazada != procesada:
            self._error(
                409,
                "No se puede cerrar: la producción buena y rechazada "
                "debe cuadrar con la cantidad procesada",
            )

        try:
            estado_anterior = etapa.estado
            etapa.estado = "CERRADA"
            etapa.version += 1
            self.repositorio.actualizar_etapa(etapa)

            # Si es la última etapa de la línea, actualiza el total producido
            # una sola vez; etapas intermedias no incrementan el producido.
            linea, _ = self._obtener_linea_y_orden(etapa)
            etapas_linea = self.repositorio.listar_etapas_linea(linea.id)
            ultima = max(etapas_linea, key=lambda e: (e.secuencia, e.id))
            if ultima.id == etapa.id:
                linea.cantidad_buena = buena
                linea.cantidad_rechazada = rechazada
                linea.version += 1
                self.repositorio.db.add(linea)

            # La orden solo se completa cuando todas las etapas programadas
            # de todas sus líneas están cerradas/completadas.
            etapas_orden = self.repositorio.listar_etapas_orden(orden.id)
            todas_cerradas = bool(etapas_orden) and all(
                e.estado in ESTADOS_ETAPA_TERMINALES for e in etapas_orden
            )
            if todas_cerradas:
                lineas = self.repositorio.obtener_lineas(orden.id)
                total_bueno = sum(
                    (_decimal(l.cantidad_buena) for l in lineas),
                    Decimal("0"),
                )
                orden.cantidad_producida = total_bueno
                orden.estado = "COMPLETADA"
                orden.fecha_fin_real = self._ahora()
                orden.version += 1
                orden.actualizado_en = self._ahora()
                self.repositorio.actualizar_orden(orden)

            self._registrar_historial_etapa(
                etapa_id=etapa.id,
                actor_id=actor_id,
                accion="CERRAR_ETAPA",
                antes={"estado": estado_anterior},
                despues={
                    "estado": etapa.estado,
                    "cantidad_recibida": str(recibida),
                    "cantidad_procesada": str(procesada),
                    "cantidad_buena": str(buena),
                    "cantidad_rechazada": str(rechazada),
                    "orden_estado": orden.estado,
                },
                motivo=motivo or "Cierre de etapa",
                trace_id=trace_id or uuid4().hex,
            )
            self.repositorio.guardar_cambios()
            return etapa
        except Exception:
            self.repositorio.deshacer_cambios()
            raise

    # ==========================================
    # HU-028 - REABRIR ETAPA (SUPERVISOR)
    # ==========================================

    def reabrir_etapa(
        self,
        etapa_programacion_id: int,
        actor_id: int,
        motivo: str,
        es_supervisor: bool = False,
        trace_id: str | None = None,
    ):
        if not es_supervisor:
            self._error(403, "Solo un supervisor puede reabrir una etapa")
        if not motivo or len(motivo.strip()) < 3:
            self._error(422, "Debe indicar un motivo para reabrir la etapa")

        etapa = self._obtener_etapa(etapa_programacion_id)
        _, orden = self._obtener_linea_y_orden(etapa)
        self._obtener_usuario_activo(actor_id)

        if etapa.estado not in ESTADOS_ETAPA_TERMINALES:
            self._error(409, "Solo se puede reabrir una etapa cerrada")

        try:
            estado_anterior = etapa.estado
            etapa.estado = "REABIERTA"
            etapa.version += 1
            self.repositorio.actualizar_etapa(etapa)

            if orden.estado == "COMPLETADA":
                orden.estado = "EN_PROCESO"
                orden.fecha_fin_real = None
                orden.version += 1
                orden.actualizado_en = self._ahora()
                self.repositorio.actualizar_orden(orden)

            self._registrar_historial_etapa(
                etapa_id=etapa.id,
                actor_id=actor_id,
                accion="REABRIR_ETAPA",
                antes={"estado": estado_anterior},
                despues={"estado": etapa.estado},
                motivo=motivo.strip(),
                trace_id=trace_id or uuid4().hex,
            )
            self.repositorio.guardar_cambios()
            return etapa
        except Exception:
            self.repositorio.deshacer_cambios()
            raise

    # ==========================================
    # HU-028 - AVANCE POR VARIANTE
    # ==========================================

    def obtener_avance_orden(self, orden_id: int):
        orden = self.obtener_orden(orden_id)
        lineas = self.repositorio.obtener_lineas(orden.id)
        resultado = []

        for linea in lineas:
            etapas = self.repositorio.listar_etapas_linea(linea.id)
            registros_finales = []
            if etapas:
                ultima = max(etapas, key=lambda e: (e.secuencia, e.id))
                registros_finales = self.repositorio.listar_registros_etapa(ultima.id)

            cantidad_recibida = sum(
                (_decimal(r.cantidad_recibida) for r in registros_finales),
                Decimal("0"),
            )
            cantidad_procesada = sum(
                (_decimal(r.cantidad_procesada) for r in registros_finales),
                Decimal("0"),
            )
            cantidad_buena = sum(
                (_decimal(r.cantidad_buena) for r in registros_finales),
                Decimal("0"),
            )
            cantidad_rechazada = sum(
                (_decimal(r.cantidad_rechazada) for r in registros_finales),
                Decimal("0"),
            )
            desperdicio = sum(
                (_decimal(r.desperdicio) for r in registros_finales),
                Decimal("0"),
            )
            planificada = _decimal(linea.cantidad_objetivo)
            pendiente = max(planificada - cantidad_buena, Decimal("0"))
            porcentaje = (
                (cantidad_buena / planificada * Decimal("100"))
                if planificada > 0 else Decimal("0")
            )
            porcentaje = min(porcentaje, Decimal("100"))

            resultado.append({
                "variante_id": linea.variante_id,
                "sku": linea.sku_snapshot,
                "cantidad_planificada": planificada,
                "cantidad_recibida": cantidad_recibida,
                "cantidad_procesada": cantidad_procesada,
                "cantidad_buena": cantidad_buena,
                "cantidad_rechazada": cantidad_rechazada,
                "cantidad_pendiente": pendiente,
                "desperdicio": desperdicio,
                "porcentaje_avance": porcentaje,
            })

        return resultado
