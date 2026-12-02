import hashlib
import json
import logging
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.core.permisos import validar_permiso
from app.domain.ejecucion_corte import (
    AsignacionCortador,
    CierreCorte,
    RegistroCorte,
)
from app.repositories.ejecucion_corte_repository import EjecucionCorteRepository


TALLAS_CORTE = ("S", "M", "L", "XL", "XXL")
ESTADOS_ORDEN_ABIERTA = {"PENDIENTE_TRAZO", "EN_CORTE"}
logger = logging.getLogger(__name__)


class EjecucionCorteService:
    MODULO = "MOD-03"
    RECURSO = "ORDENES_TRAZO"

    def __init__(self, repo: EjecucionCorteRepository):
        self.repo = repo

    @staticmethod
    def _error(codigo: str, mensaje: str, status_code: int):
        return HTTPException(
            status_code=status_code,
            detail={"codigo": codigo, "message": mensaje, "detalle": []},
        )

    def _es_admin(self, usuario_id: int) -> bool:
        return self.repo.es_administrador(usuario_id)

    def _autorizar(self, usuario_id: int, accion: str) -> None:
        if self._es_admin(usuario_id):
            return
        validar_permiso(
            self.repo.db,
            usuario_id,
            self.MODULO,
            self.RECURSO,
            accion,
        )
        usuario = self.repo.obtener_usuario(usuario_id)
        if usuario is None or usuario.area != "PRODUCCION":
            raise self._error(
                "FORBIDDEN",
                "La acción requiere un usuario autorizado del área de Producción.",
                403,
            )

    def _puede_registrar(self, usuario_id: int, asignacion: AsignacionCortador) -> None:
        if self._es_admin(usuario_id):
            return
        usuario = self.repo.obtener_usuario(usuario_id)
        if usuario is None or usuario.estado != "ACTIVO":
            raise self._error(
                "UNAUTHENTICATED", "El usuario no existe o está inactivo.", 401
            )
        if usuario.area != "PRODUCCION":
            raise self._error(
                "FORBIDDEN",
                "El registro de corte requiere un cortador asignado o un usuario de Producción autorizado.",
                403,
            )
        if usuario_id == asignacion.cortador_id:
            return
        self._autorizar(usuario_id, "REGISTRAR_CORTE")

    def _normalizar_cantidades(self, cantidades: dict) -> dict[str, int]:
        resultado = {talla: 0 for talla in TALLAS_CORTE}
        vistas: set[str] = set()
        for talla, cantidad in cantidades.items():
            codigo = talla.strip().upper() if isinstance(talla, str) else ""
            if codigo not in TALLAS_CORTE or codigo in vistas:
                raise self._error(
                    "INVALID_SIZE",
                    "Solo se permiten una vez las tallas S, M, L, XL y XXL.",
                    422,
                )
            if (
                isinstance(cantidad, bool)
                or not isinstance(cantidad, int)
                or cantidad < 0
            ):
                raise self._error(
                    "INVALID_CUT_QUANTITY",
                    "Las cantidades de corte deben ser enteros no negativos.",
                    422,
                )
            vistas.add(codigo)
            resultado[codigo] = cantidad
        if not any(resultado.values()):
            raise self._error(
                "INVALID_CUT_QUANTITY",
                "El reporte debe incluir al menos una cantidad positiva.",
                422,
            )
        return resultado

    def _autorizar_excedente(self, usuario_id: int, motivo: str | None) -> None:
        if not self._es_admin(usuario_id):
            self._autorizar(usuario_id, "AUTORIZAR_EXCEDENTE")
        if not motivo or len(motivo.strip()) < 5:
            raise self._error(
                "VALIDATION_ERROR",
                "El excedente requiere un motivo de al menos cinco caracteres.",
                422,
            )

    @staticmethod
    def _sumar(base: dict[str, int], aporte: dict | None) -> None:
        for talla in TALLAS_CORTE:
            base[talla] += int((aporte or {}).get(talla, 0))

    @staticmethod
    def _cantidades_orden(orden) -> dict[str, int]:
        return {
            talla: sum(
                int(fila.cantidad_objetivo)
                for fila in orden.tallas
                if fila.talla == talla
            )
            for talla in TALLAS_CORTE
        }

    def _datos_avance(self, orden) -> dict:
        objetivo = self._cantidades_orden(orden)
        asignado = {talla: 0 for talla in TALLAS_CORTE}
        cortado = {talla: 0 for talla in TALLAS_CORTE}
        reportes = self.repo.reportes_orden(orden.id)
        asignaciones = self.repo.asignaciones_orden(orden.id)

        for asignacion in asignaciones:
            if asignacion.estado != "CANCELADA":
                self._sumar(asignado, asignacion.cantidades_objetivo_por_talla)
        for reporte in reportes:
            self._sumar(cortado, reporte.cantidades_cortadas_por_talla)

        faltante = {
            talla: max(objetivo[talla] - cortado[talla], 0)
            for talla in TALLAS_CORTE
        }
        sin_asignar = {
            talla: max(objetivo[talla] - asignado[talla], 0)
            for talla in TALLAS_CORTE
        }
        detalle_asignaciones = []
        for asignacion in asignaciones:
            actual = {talla: 0 for talla in TALLAS_CORTE}
            for reporte in reportes:
                if reporte.asignacion_id == asignacion.id:
                    self._sumar(actual, reporte.cantidades_cortadas_por_talla)
            objetivo_asignacion = {
                talla: int(
                    (asignacion.cantidades_objetivo_por_talla or {}).get(talla, 0)
                )
                for talla in TALLAS_CORTE
            }
            pendiente = {
                talla: max(objetivo_asignacion[talla] - actual[talla], 0)
                for talla in TALLAS_CORTE
            }
            detalle_asignaciones.append(
                {
                    "asignacionId": asignacion.id,
                    "cortadorId": asignacion.cortador_id,
                    "cortador": asignacion.cortador_snapshot,
                    "cantidadesObjetivoPorTalla": objetivo_asignacion,
                    "cantidadesCortadasPorTalla": actual,
                    "pendientePorTalla": pendiente,
                    "estado": asignacion.estado,
                    "asignadoPor": asignacion.asignado_por,
                    "asignadoEn": asignacion.asignado_en.isoformat(),
                }
            )

        total = lambda cantidades: sum(cantidades.values())
        return {
            "ordenTrazoId": orden.codigo,
            "ordenId": orden.id,
            "estado": orden.estado,
            "objetivoPorTalla": objetivo,
            "asignadoPorTalla": asignado,
            "sinAsignarPorTalla": sin_asignar,
            "cortadoPorTalla": cortado,
            "faltantePorTalla": faltante,
            "totalObjetivo": total(objetivo),
            "totalAsignado": total(asignado),
            "totalSinAsignar": total(sin_asignar),
            "totalCortado": total(cortado),
            "totalFaltante": total(faltante),
            "asignaciones": detalle_asignaciones,
            "reportes": [
                {
                    "reporteId": reporte.id,
                    "asignacionId": reporte.asignacion_id,
                    "cortadorId": reporte.cortador_id,
                    "cantidadesCortadasPorTalla": reporte.cantidades_cortadas_por_talla,
                    "totalReporte": reporte.total_reporte,
                    "registradoPor": reporte.registrado_por,
                    "registradoEn": reporte.registrado_en.isoformat(),
                    "observacion": reporte.observacion,
                    "motivoExcedente": reporte.motivo_excedente,
                }
                for reporte in reportes
            ],
        }

    def _obtener_orden_abierta(self, orden_id: int):
        orden = self.repo.obtener_orden(orden_id)
        if orden is None:
            raise self._error(
                "TRACE_ORDER_NOT_FOUND", "La orden de trazo no existe.", 404
            )
        if orden.estado not in ESTADOS_ORDEN_ABIERTA:
            raise self._error(
                "INVALID_ORDER_STATE",
                "La orden no permite iniciar o continuar el corte.",
                422,
            )
        if self.repo.cierre_orden(orden_id) is not None:
            raise self._error(
                "INVALID_ORDER_STATE", "El corte de la orden ya fue cerrado.", 422
            )
        return orden

    def asignar(
        self,
        orden_id: int,
        datos: dict,
        responsable_id: int,
    ) -> dict:
        self._autorizar(responsable_id, "ASIGNAR_CORTADOR")
        orden = self._obtener_orden_abierta(orden_id)
        objetivos = self._cantidades_orden(orden)
        existentes = self.repo.asignaciones_orden(orden_id)
        asignado = {talla: 0 for talla in TALLAS_CORTE}
        for asignacion in existentes:
            if asignacion.estado != "CANCELADA":
                self._sumar(asignado, asignacion.cantidades_objetivo_por_talla)

        filas_nuevas = []
        for entrada in datos["asignaciones"]:
            cortador_id = entrada["cortador_id"]
            cortador = self.repo.obtener_usuario(cortador_id)
            if (
                cortador is None
                or cortador.estado != "ACTIVO"
                or cortador.area != "PRODUCCION"
            ):
                raise self._error(
                    "CUTTER_NOT_FOUND",
                    "El cortador no existe, no está activo o no pertenece a Producción.",
                    404,
                )
            if self.repo.asignacion_cortador(orden_id, cortador_id):
                raise self._error(
                    "CUTTER_ALREADY_ASSIGNED",
                    "El cortador ya tiene una asignación para esta orden.",
                    409,
                )

            cantidades = self._normalizar_cantidades(
                entrada["cantidades_objetivo_por_talla"]
            )
            filas_nuevas.append((cortador, cantidades))

        for _, cantidades in filas_nuevas:
            for talla in TALLAS_CORTE:
                asignado[talla] += cantidades[talla]
        excedidas = [talla for talla in TALLAS_CORTE if asignado[talla] > objetivos[talla]]
        if excedidas:
            raise self._error(
                "CUT_QUANTITY_EXCEEDED",
                "La suma de las asignaciones supera el objetivo de la orden por talla.",
                409,
            )

        nuevas = [
            AsignacionCortador(
                orden_trazo_id=orden_id,
                cortador_id=cortador.id,
                cortador_snapshot={
                    "id": cortador.id,
                    "nombreUsuario": cortador.nombre_usuario,
                    "nombres": cortador.nombres,
                    "apellidos": cortador.apellidos,
                },
                cantidades_objetivo_por_talla=cantidades,
                estado="ACTIVA",
                asignado_por=responsable_id,
            )
            for cortador, cantidades in filas_nuevas
        ]
        try:
            self.repo.guardar_asignaciones(nuevas)
            orden.estado = "EN_CORTE"
            self.repo.confirmar()
        except IntegrityError as exc:
            self.repo.deshacer()
            raise self._error(
                "CUTTER_ALREADY_ASSIGNED",
                "Uno de los cortadores ya tiene una asignación para esta orden.",
                409,
            ) from exc
        except Exception:
            self.repo.deshacer()
            raise

        avance = self._datos_avance(orden)
        return {
            "success": True,
            "message": "Cortadores asignados correctamente.",
            "data": {
                "ordenTrazoId": orden.codigo,
                "asignaciones": [
                    {
                        "asignacionId": asignacion.id,
                        "cortadorId": asignacion.cortador_id,
                        "cortador": asignacion.cortador_snapshot,
                        "cantidadesObjetivoPorTalla": asignacion.cantidades_objetivo_por_talla,
                        "estado": asignacion.estado,
                        "asignadoPor": asignacion.asignado_por,
                        "asignadoEn": asignacion.asignado_en.isoformat(),
                    }
                    for asignacion in nuevas
                ],
                "asignadoPorTalla": avance["asignadoPorTalla"],
                "sinAsignarPorTalla": avance["sinAsignarPorTalla"],
            },
            "trace_id": str(uuid4()),
        }

    def registrar(
        self,
        orden_id: int,
        datos: dict,
        responsable_id: int,
    ) -> dict:
        clave = datos["clave_idempotencia"].strip()
        solicitud_hash = self._hash_solicitud(datos, orden_id, responsable_id)
        existente = self.repo.reporte_por_clave(clave)
        if existente is not None:
            if existente.registrado_por != responsable_id and not self._es_admin(responsable_id):
                self._autorizar(responsable_id, "REGISTRAR_CORTE")
            if existente.hash_solicitud != solicitud_hash:
                raise self._error(
                    "DUPLICATE_CUT_REPORT",
                    "La clave de idempotencia ya fue usada con otros datos.",
                    409,
                )
            return {
                "success": True,
                "message": "El reporte de corte ya había sido registrado.",
                "data": {**existente.resultado_snapshot, "duplicado": True},
                "trace_id": str(uuid4()),
            }

        orden = self._obtener_orden_abierta(orden_id)
        asignacion = self.repo.obtener_asignacion(datos["asignacion_id"])
        if asignacion is None or asignacion.orden_trazo_id != orden_id:
            raise self._error(
                "CUTTER_NOT_ASSIGNED",
                "La asignación no existe para esta orden.",
                409,
            )
        if asignacion.estado != "ACTIVA":
            raise self._error(
                "CUTTER_NOT_ASSIGNED",
                "La asignación del cortador ya no está activa.",
                409,
            )
        self._puede_registrar(responsable_id, asignacion)

        cantidades = self._normalizar_cantidades(
            datos["cantidades_cortadas_por_talla"]
        )

        objetivo_orden = self._cantidades_orden(orden)
        objetivo_asignacion = {
            talla: int(
                (asignacion.cantidades_objetivo_por_talla or {}).get(talla, 0)
            )
            for talla in TALLAS_CORTE
        }
        acumulado_asignacion = {talla: 0 for talla in TALLAS_CORTE}
        acumulado_orden = {talla: 0 for talla in TALLAS_CORTE}
        for reporte in self.repo.reportes_orden(orden_id):
            self._sumar(acumulado_orden, reporte.cantidades_cortadas_por_talla)
            if reporte.asignacion_id == asignacion.id:
                self._sumar(
                    acumulado_asignacion,
                    reporte.cantidades_cortadas_por_talla,
                )

        sobre_asignacion = any(
            acumulado_asignacion[talla] + cantidades[talla]
            > objetivo_asignacion[talla]
            for talla in TALLAS_CORTE
        )
        sobre_orden = any(
            acumulado_orden[talla] + cantidades[talla] > objetivo_orden[talla]
            for talla in TALLAS_CORTE
        )
        motivo_excedente = datos.get("motivo_excedente")
        if sobre_asignacion or sobre_orden:
            if not datos.get("autorizar_excedente"):
                raise self._error(
                    "CUT_QUANTITY_EXCEEDED",
                    "El corte acumulado supera la asignación o el objetivo de la orden.",
                    409,
                )
            self._autorizar_excedente(responsable_id, motivo_excedente)
        elif datos.get("autorizar_excedente") or motivo_excedente:
            raise self._error(
                "VALIDATION_ERROR",
                "La autorización y el motivo solo se admiten cuando el reporte excede el objetivo.",
                422,
            )

        nuevo_acumulado = {
            talla: acumulado_orden[talla] + cantidades[talla]
            for talla in TALLAS_CORTE
        }
        faltante = {
            talla: max(objetivo_orden[talla] - nuevo_acumulado[talla], 0)
            for talla in TALLAS_CORTE
        }
        resultado = {
            "ordenTrazoId": orden.codigo,
            "asignacionId": asignacion.id,
            "cortadorId": asignacion.cortador_id,
            "cantidadesCortadasPorTalla": cantidades,
            "totalReporte": sum(cantidades.values()),
            "cortadoAcumuladoPorTalla": nuevo_acumulado,
            "totalAcumuladoOrden": sum(nuevo_acumulado.values()),
            "faltantePorTalla": faltante,
            "finalizarAsignacion": bool(datos.get("finalizar_asignacion")),
            "duplicado": False,
        }
        reporte = RegistroCorte(
            orden_trazo_id=orden_id,
            asignacion_id=asignacion.id,
            cortador_id=asignacion.cortador_id,
            cantidades_cortadas_por_talla=cantidades,
            total_reporte=sum(cantidades.values()),
            registrado_por=responsable_id,
            clave_idempotencia=clave,
            hash_solicitud=solicitud_hash,
            observacion=datos.get("observacion"),
            motivo_excedente=motivo_excedente,
            resultado_snapshot=resultado,
        )
        try:
            self.repo.guardar_reporte(reporte)
            if datos.get("finalizar_asignacion"):
                asignacion.estado = "COMPLETADA"
            self.repo.confirmar()
        except IntegrityError as exc:
            self.repo.deshacer()
            raise self._error(
                "DUPLICATE_CUT_REPORT",
                "El reporte ya fue registrado o su clave está duplicada.",
                409,
            ) from exc
        except Exception:
            self.repo.deshacer()
            raise

        return {
            "success": True,
            "message": "Cantidades reales de corte registradas correctamente.",
            "data": resultado,
            "trace_id": str(uuid4()),
        }

    def consultar(self, orden_id: int, usuario_id: int) -> dict:
        self._autorizar(usuario_id, "CONSULTAR_CORTE")
        orden = self.repo.obtener_orden(orden_id)
        if orden is None:
            raise self._error(
                "TRACE_ORDER_NOT_FOUND", "La orden de trazo no existe.", 404
            )
        return {
            "success": True,
            "message": "Corte consultado correctamente.",
            "data": self._datos_avance(orden),
            "trace_id": str(uuid4()),
        }

    def cerrar(self, orden_id: int, datos: dict, responsable_id: int) -> dict:
        self._autorizar(responsable_id, "CERRAR_CORTE")
        orden = self._obtener_orden_abierta(orden_id)
        avance = self._datos_avance(orden)
        estado_cierre = datos["estado"]
        pendientes = [
            item
            for item in avance["asignaciones"]
            if item["estado"] == "ACTIVA"
        ]
        excedentes = any(
            avance["cortadoPorTalla"][talla]
            > avance["objetivoPorTalla"][talla]
            for talla in TALLAS_CORTE
        )

        if estado_cierre == "COMPLETO":
            if (
                any(avance["faltantePorTalla"].values())
                or any(avance["sinAsignarPorTalla"].values())
                or pendientes
                or excedentes
            ):
                raise self._error(
                    "INVALID_ORDER_STATE",
                    "No se puede cerrar como completo: faltan unidades o hay asignaciones pendientes.",
                    409,
                )
            nuevo_estado_orden = "CORTE_COMPLETADO"
        elif estado_cierre == "PARCIAL":
            if any(avance["sinAsignarPorTalla"].values()) or pendientes or excedentes:
                raise self._error(
                    "INVALID_ORDER_STATE",
                    "Para cerrar como parcial, asigna todo el objetivo y finaliza las asignaciones.",
                    409,
                )
            nuevo_estado_orden = "CORTE_PARCIAL"
        else:
            self._autorizar(responsable_id, "AUTORIZAR_DIFERENCIA")
            motivo = datos.get("motivo_diferencia")
            if not motivo or len(motivo.strip()) < 5:
                raise self._error(
                    "VALIDATION_ERROR",
                    "El cierre con diferencia requiere un motivo.",
                    422,
                )
            nuevo_estado_orden = "CORTE_CERRADO_DIFERENCIA"

        faltante = avance["faltantePorTalla"]
        cierre = CierreCorte(
            orden_trazo_id=orden_id,
            estado=estado_cierre,
            objetivo_por_talla=avance["objetivoPorTalla"],
            asignado_por_talla=avance["asignadoPorTalla"],
            cortado_por_talla=avance["cortadoPorTalla"],
            faltante_por_talla=faltante,
            cerrado_por=responsable_id,
            motivo_diferencia=datos.get("motivo_diferencia"),
        )
        try:
            self.repo.guardar_cierre(cierre)
            orden.estado = nuevo_estado_orden
            self.repo.confirmar()
        except IntegrityError as exc:
            self.repo.deshacer()
            if self.repo.cierre_orden(orden_id) is not None:
                raise self._error(
                    "INVALID_ORDER_STATE",
                    "El corte de esta orden ya fue cerrado.",
                    409,
                ) from exc
            logger.exception(
                "Error de integridad al guardar el cierre del corte de la orden %s",
                orden_id,
            )
            raise self._error(
                "INTERNAL_ERROR",
                "No fue posible guardar el cierre del corte.",
                500,
            ) from exc
        except Exception:
            self.repo.deshacer()
            raise

        avance["estado"] = nuevo_estado_orden
        return {
            "success": True,
            "message": "Corte cerrado correctamente.",
            "data": {
                **avance,
                "estadoCierre": estado_cierre,
                "cerradoPor": responsable_id,
                "cerradoEn": cierre.cerrado_en.isoformat(),
                "motivoDiferencia": cierre.motivo_diferencia,
            },
            "trace_id": str(uuid4()),
        }

    @staticmethod
    def _hash_solicitud(datos: dict, orden_id: int, responsable_id: int) -> str:
        canonico = json.dumps(
            {
                "ordenId": orden_id,
                "responsableId": responsable_id,
                "datos": datos,
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        return hashlib.sha256(canonico.encode("utf-8")).hexdigest()
