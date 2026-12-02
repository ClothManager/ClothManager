import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.core.permisos import validar_permiso
from app.domain.fusionado import HistorialFusionado, LoteFusionado, RegistroFusionado
from app.repositories.fusionado_repository import FusionadoRepository


TALLAS = ("S", "M", "L", "XL", "XXL")


class FusionadoService:
    MODULO = "MOD-03"
    RECURSO = "ORDENES_TRAZO"

    def __init__(self, repo: FusionadoRepository):
        self.repo = repo

    @staticmethod
    def _error(codigo: str, mensaje: str, status_code: int):
        return HTTPException(
            status_code=status_code,
            detail={"codigo": codigo, "message": mensaje, "detalle": []},
        )

    def _autorizar(self, usuario_id: int, accion: str):
        if self.repo.es_administrador(usuario_id):
            return
        validar_permiso(self.repo.db, usuario_id, self.MODULO, self.RECURSO, accion)
        usuario = self.repo.obtener_usuario(usuario_id)
        if usuario is None or usuario.area != "PRODUCCION":
            raise self._error(
                "FORBIDDEN", "La acción requiere un usuario autorizado de Producción.", 403
            )

    @staticmethod
    def _normalizar(cantidades: dict, permitir_cero_total: bool = True) -> dict[str, int]:
        if not isinstance(cantidades, dict):
            raise FusionadoService._error(
                "INVALID_QUANTITY", "Las cantidades por talla deben ser un objeto.", 422
            )
        resultado = {talla: 0 for talla in TALLAS}
        vistas = set()
        for talla, cantidad in cantidades.items():
            codigo = talla.strip().upper() if isinstance(talla, str) else ""
            if codigo not in TALLAS or codigo in vistas:
                raise FusionadoService._error(
                    "INVALID_SIZE", "Solo se permiten tallas S, M, L, XL y XXL.", 422
                )
            if isinstance(cantidad, bool) or not isinstance(cantidad, int) or cantidad < 0:
                raise FusionadoService._error(
                    "INVALID_QUANTITY", "Las cantidades deben ser enteros no negativos.", 422
                )
            resultado[codigo] = cantidad
            vistas.add(codigo)
        if not permitir_cero_total and not any(resultado.values()):
            raise FusionadoService._error(
                "INVALID_QUANTITY", "La sesión debe reportar unidades procesadas u observadas.", 422
            )
        return resultado

    @staticmethod
    def _sumar(destino: dict[str, int], aporte: dict | None):
        for talla in TALLAS:
            destino[talla] += int((aporte or {}).get(talla, 0))

    @staticmethod
    def _hash(datos: dict) -> str:
        serializado = json.dumps(datos, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(serializado.encode("utf-8")).hexdigest()

    def _iniciar_lote(self, orden_id: int, usuario_id: int):
        orden = self.repo.obtener_orden(orden_id)
        if orden is None:
            raise self._error("TRACE_ORDER_NOT_FOUND", "La orden de trazo no existe.", 404)
        if orden.estado not in {
            "CORTE_COMPLETADO",
            "CORTE_COMPLETO",
            "CORTE_PARCIAL",
            "CORTE_CERRADO_DIFERENCIA",
        }:
            raise self._error(
                "INVALID_FUSION_STATE",
                "La orden debe tener el corte cerrado y estar habilitada para fusionado.",
                409,
            )
        existente = self.repo.lote_por_orden(orden_id)
        if existente:
            return existente
        cierre = self.repo.cierre_corte(orden_id)
        if cierre is None:
            raise self._error(
                "CUT_NOT_CLOSED", "La orden debe tener un cierre de corte antes de iniciar fusionado.", 409
            )
        if cierre.estado not in {"COMPLETO", "PARCIAL", "CERRADO_CON_DIFERENCIA"}:
            raise self._error("INVALID_CUT_STATE", "El cierre de corte no permite iniciar fusionado.", 409)
        recibido = {talla: 0 for talla in TALLAS}
        reportes = self.repo.reportes_corte(orden_id)
        for reporte in reportes:
            self._sumar(recibido, reporte.cantidades_cortadas_por_talla)
        if not any(recibido.values()):
            raise self._error(
                "CUT_QUANTITY_UNAVAILABLE", "La orden no tiene unidades cortadas disponibles para fusionar.", 409
            )
        lote = LoteFusionado(
            orden_trazo_id=orden.id,
            cierre_corte_id=cierre.id,
            registros_corte_ids=[reporte.id for reporte in reportes],
            codigo_orden_snapshot=orden.codigo,
            coleccion_snapshot=orden.coleccion_snapshot,
            referencia_snapshot=orden.referencia_snapshot,
            color_snapshot=orden.color_snapshot,
            recibido_por_talla=recibido,
            estado="EN_PROCESO",
            iniciado_por=usuario_id,
        )
        self.repo.guardar_lote(lote)
        self.repo.guardar_historial(
            HistorialFusionado(
                lote_id=lote.id,
                accion="LOTE_INICIADO",
                estado_anterior=None,
                estado_nuevo=lote.estado,
                cantidades_snapshot={"recibidoPorTalla": recibido},
                actor_id=usuario_id,
            )
        )
        return lote

    def _avance(self, lote: LoteFusionado, excluir_sesion_id: int | None = None):
        procesado = {talla: 0 for talla in TALLAS}
        observado = {talla: 0 for talla in TALLAS}
        for sesion in self.repo.sesiones_lote(lote.id, vigentes=True):
            if sesion.id == excluir_sesion_id:
                continue
            self._sumar(procesado, sesion.cantidades_procesadas_por_talla)
            self._sumar(observado, sesion.cantidades_observadas_por_talla)
        pendiente = {
            talla: max(int(lote.recibido_por_talla.get(talla, 0)) - procesado[talla] - observado[talla], 0)
            for talla in TALLAS
        }
        return procesado, observado, pendiente

    def _serializar(self, lote: LoteFusionado):
        procesado, observado, pendiente = self._avance(lote)
        historial_lote = self.repo.historial_lote(lote.id)
        cierre = next(
            (evento for evento in reversed(historial_lote) if evento.accion == "LOTE_CERRADO"),
            None,
        )
        cantidades_cierre = cierre.cantidades_snapshot if cierre else {}
        return {
            "loteId": lote.id,
            "ordenTrazoId": lote.codigo_orden_snapshot,
            "ordenTrazoDbId": lote.orden_trazo_id,
            "loteCorteId": lote.cierre_corte_id,
            "registrosCorteOrigen": lote.registros_corte_ids,
            "coleccion": lote.coleccion_snapshot,
            "referencia": lote.referencia_snapshot,
            "color": lote.color_snapshot,
            "estado": lote.estado,
            "recibidoPorTalla": lote.recibido_por_talla,
            "procesadoPorTalla": procesado,
            "observadoPorTalla": observado,
            "pendientePorTalla": pendiente,
            "pendienteJustificadoPorTalla": cantidades_cierre.get(
                "pendienteJustificadaPorTalla", {talla: 0 for talla in TALLAS}
            ),
            "totalRecibido": sum(lote.recibido_por_talla.values()),
            "totalProcesado": sum(procesado.values()),
            "totalObservado": sum(observado.values()),
            "totalPendiente": sum(pendiente.values()),
            "estadoCierre": lote.estado_cierre,
            "motivoCierre": lote.motivo_cierre,
            "iniciadoPor": lote.iniciado_por,
            "iniciadoEn": lote.iniciado_en.isoformat() if lote.iniciado_en else None,
            "cerradoPor": lote.cerrado_por,
            "cerradoEn": lote.cerrado_en.isoformat() if lote.cerrado_en else None,
            "sesiones": [
                {
                    "sesionId": s.id,
                    "cantidadesProcesadasPorTalla": s.cantidades_procesadas_por_talla,
                    "cantidadesObservadasPorTalla": s.cantidades_observadas_por_talla,
                    "motivoObservacion": s.motivo_observacion,
                    "claveIdempotencia": s.clave_idempotencia,
                    "registradoPor": s.registrado_por,
                    "registradoEn": s.registrado_en.isoformat() if s.registrado_en else None,
                    "vigente": s.vigente,
                    "corregidoDeId": s.corregido_de_id,
                    "motivoCorreccion": s.motivo_correccion,
                }
                for s in self.repo.sesiones_lote(lote.id)
            ],
            "historial": [
                {
                    "accion": h.accion,
                    "registroId": h.registro_id,
                    "estadoAnterior": h.estado_anterior,
                    "estadoNuevo": h.estado_nuevo,
                    "cantidades": h.cantidades_snapshot,
                    "actorId": h.actor_id,
                    "fechaHora": h.fecha_hora.isoformat() if h.fecha_hora else None,
                    "motivo": h.motivo,
                }
                for h in historial_lote
            ],
        }

    @staticmethod
    def _respuesta(mensaje: str, data: dict):
        return {"success": True, "message": mensaje, "data": data, "trace_id": str(uuid4())}

    def consultar(self, orden_id: int, usuario_id: int):
        self._autorizar(usuario_id, "CONSULTAR_FUSIONADO")
        try:
            lote = self._iniciar_lote(orden_id, usuario_id)
            self.repo.confirmar()
            return self._respuesta("Avance de fusionado consultado correctamente.", self._serializar(lote))
        except HTTPException:
            self.repo.deshacer()
            raise
        except Exception:
            self.repo.deshacer()
            raise

    def registrar(self, orden_id: int, datos: dict, usuario_id: int):
        self._autorizar(usuario_id, "REGISTRAR_FUSIONADO")
        procesadas = self._normalizar(datos["cantidades_procesadas_por_talla"])
        observadas = self._normalizar(datos["cantidades_observadas_por_talla"])
        if not any(procesadas.values()) and not any(observadas.values()):
            raise self._error("INVALID_QUANTITY", "La sesión debe registrar unidades procesadas u observadas.", 422)
        motivo_obs = (datos.get("motivo_observacion") or "").strip() or None
        if any(observadas.values()) and not motivo_obs:
            raise self._error("OBSERVATION_REASON_REQUIRED", "Las unidades observadas requieren un motivo.", 422)
        clave = datos["clave_idempotencia"].strip()
        solicitud = {
            "ordenId": orden_id,
            "procesadas": procesadas,
            "observadas": observadas,
            "motivoObservacion": motivo_obs,
        }
        hash_solicitud = self._hash(solicitud)
        existente = self.repo.sesion_por_clave(clave)
        if existente:
            if existente.hash_solicitud != hash_solicitud:
                raise self._error("IDEMPOTENCY_KEY_REUSED", "La clave de idempotencia ya fue usada con otros datos.", 409)
            lote = self.repo.obtener_lote(existente.lote_id)
            return self._respuesta(
                "La sesión de fusionado ya había sido registrada.",
                existente.resultado_snapshot or self._serializar(lote),
            )
        try:
            lote = self._iniciar_lote(orden_id, usuario_id)
            referencia_en_body = (datos.get("orden_trazo_id") or "").strip()
            if referencia_en_body and referencia_en_body not in {
                lote.codigo_orden_snapshot,
                str(lote.orden_trazo_id),
            }:
                raise self._error(
                    "TRACE_ORDER_MISMATCH",
                    "La ordenTrazoId del cuerpo no coincide con la orden de la ruta.",
                    422,
                )
            if lote.estado in {"CERRADO", "PARCIAL"}:
                raise self._error("FUSION_CLOSED", "El lote de fusionado ya está cerrado.", 409)
            acumulado_proc, acumulado_obs, pendiente = self._avance(lote)
            for talla in TALLAS:
                if procesadas[talla] + observadas[talla] > pendiente[talla]:
                    raise self._error(
                        "FUSION_QUANTITY_EXCEEDED",
                        f"La cantidad reportada para talla {talla} supera las unidades recibidas pendientes.",
                        422,
                    )
            total_proc, total_obs = sum(procesadas.values()), sum(observadas.values())
            sesion = RegistroFusionado(
                lote_id=lote.id,
                cantidades_procesadas_por_talla=procesadas,
                cantidades_observadas_por_talla=observadas,
                total_procesado=total_proc,
                total_observado=total_obs,
                motivo_observacion=motivo_obs,
                clave_idempotencia=clave,
                hash_solicitud=hash_solicitud,
                registrado_por=usuario_id,
                resultado_snapshot={"cantidadesProcesadasPorTalla": procesadas, "cantidadesObservadasPorTalla": observadas},
            )
            self.repo.guardar_sesion(sesion)
            estado_anterior = lote.estado
            lote.estado = "EN_PROCESO"
            self.repo.guardar_historial(
                HistorialFusionado(
                    lote_id=lote.id,
                    registro_id=sesion.id,
                    accion="SESION_REGISTRADA",
                    estado_anterior=estado_anterior,
                    estado_nuevo=lote.estado,
                    cantidades_snapshot=sesion.resultado_snapshot,
                    actor_id=usuario_id,
                    motivo=motivo_obs,
                )
            )
            sesion.resultado_snapshot = self._serializar(lote)
            self.repo.confirmar()
            return self._respuesta("Sesión de fusionado registrada correctamente.", self._serializar(lote))
        except HTTPException:
            self.repo.deshacer()
            raise
        except IntegrityError as exc:
            self.repo.deshacer()
            raise self._error("DUPLICATE_FUSION_SESSION", "La sesión ya existe o fue enviada simultáneamente.", 409) from exc
        except Exception:
            self.repo.deshacer()
            raise

    def corregir(self, sesion_id: int, datos: dict, usuario_id: int):
        self._autorizar(usuario_id, "CORREGIR_FUSIONADO")
        original = self.repo.obtener_sesion(sesion_id)
        if original is None:
            raise self._error("FUSION_SESSION_NOT_FOUND", "La sesión de fusionado no existe.", 404)
        lote = self.repo.obtener_lote(original.lote_id)
        referencia_en_body = (datos.get("orden_trazo_id") or "").strip()
        if referencia_en_body and referencia_en_body not in {
            lote.codigo_orden_snapshot,
            str(lote.orden_trazo_id),
        }:
            raise self._error(
                "TRACE_ORDER_MISMATCH",
                "La ordenTrazoId no corresponde a la sesión que se está corrigiendo.",
                422,
            )
        if not original.vigente:
            raise self._error("SESSION_ALREADY_CORRECTED", "La sesión ya fue corregida.", 409)
        motivo = datos["motivo"].strip()
        procesadas = self._normalizar(datos["cantidades_procesadas_por_talla"])
        observadas = self._normalizar(datos["cantidades_observadas_por_talla"])
        if not any(procesadas.values()) and not any(observadas.values()):
            raise self._error("INVALID_QUANTITY", "La corrección debe contener cantidades procesadas u observadas.", 422)
        motivo_obs = (datos.get("motivo_observacion") or "").strip() or None
        if any(observadas.values()) and not motivo_obs:
            raise self._error("OBSERVATION_REASON_REQUIRED", "Las unidades observadas requieren un motivo.", 422)
        clave = datos["clave_idempotencia"].strip()
        solicitud = {"sesionId": sesion_id, "procesadas": procesadas, "observadas": observadas, "motivo": motivo, "motivoObservacion": motivo_obs}
        hash_solicitud = self._hash(solicitud)
        existente = self.repo.sesion_por_clave(clave)
        if existente:
            if existente.hash_solicitud != hash_solicitud:
                raise self._error("IDEMPOTENCY_KEY_REUSED", "La clave ya fue usada con otros datos.", 409)
            return self._respuesta(
                "La corrección ya había sido registrada.",
                existente.resultado_snapshot or self._serializar(lote),
            )
        try:
            lote_reabierto = lote.estado in {"CERRADO", "PARCIAL"}
            _, _, pendiente = self._avance(lote, excluir_sesion_id=original.id)
            for talla in TALLAS:
                if procesadas[talla] + observadas[talla] > pendiente[talla]:
                    raise self._error("FUSION_QUANTITY_EXCEEDED", f"La corrección supera las unidades recibidas pendientes de talla {talla}.", 422)
            anterior = original.resultado_snapshot
            if lote.estado in {"CERRADO", "PARCIAL"}:
                estado_cierre_anterior = lote.estado_cierre
                motivo_cierre_anterior = lote.motivo_cierre
                cierre_previo = next(
                    (
                        evento
                        for evento in reversed(self.repo.historial_lote(lote.id))
                        if evento.accion == "LOTE_CERRADO"
                    ),
                    None,
                )
                lote.estado = "EN_PROCESO"
                lote.estado_cierre = None
                lote.motivo_cierre = None
                lote.cerrado_por = None
                lote.cerrado_en = None
                self.repo.guardar_historial(
                    HistorialFusionado(
                        lote_id=lote.id,
                        accion="LOTE_REABIERTO_POR_CORRECCION",
                        estado_anterior="CERRADO" if estado_cierre_anterior == "COMPLETO" else "PARCIAL",
                        estado_nuevo="EN_PROCESO",
                        cantidades_snapshot=(
                            cierre_previo.cantidades_snapshot
                            if cierre_previo is not None
                            else {"estadoCierreAnterior": estado_cierre_anterior}
                        ),
                        actor_id=usuario_id,
                        motivo=motivo_cierre_anterior,
                    )
                )
            original.vigente = False
            sustituta = RegistroFusionado(
                lote_id=lote.id,
                cantidades_procesadas_por_talla=procesadas,
                cantidades_observadas_por_talla=observadas,
                total_procesado=sum(procesadas.values()),
                total_observado=sum(observadas.values()),
                motivo_observacion=motivo_obs,
                clave_idempotencia=clave,
                hash_solicitud=hash_solicitud,
                registrado_por=usuario_id,
                corregido_de_id=original.id,
                motivo_correccion=motivo,
                resultado_snapshot={"cantidadesProcesadasPorTalla": procesadas, "cantidadesObservadasPorTalla": observadas},
            )
            self.repo.guardar_sesion(sustituta)
            self.repo.guardar_historial(
                HistorialFusionado(
                    lote_id=lote.id,
                    registro_id=sustituta.id,
                    accion="SESION_CORREGIDA",
                    estado_anterior=lote.estado,
                    estado_nuevo=lote.estado,
                    cantidades_snapshot={"anterior": anterior, "corregida": sustituta.resultado_snapshot},
                    actor_id=usuario_id,
                    motivo=motivo,
                )
            )
            sustituta.resultado_snapshot = self._serializar(lote)
            self.repo.confirmar()
            mensaje = (
                "Sesión corregida y lote reabierto; conserva el cierre anterior en el historial y vuelve a cerrar la etapa."
                if lote_reabierto
                else "Sesión de fusionado corregida; el registro previo se conservó en el historial."
            )
            return self._respuesta(mensaje, self._serializar(lote))
        except HTTPException:
            self.repo.deshacer()
            raise
        except IntegrityError as exc:
            self.repo.deshacer()
            raise self._error("DUPLICATE_FUSION_SESSION", "La clave de idempotencia ya está registrada.", 409) from exc
        except Exception:
            self.repo.deshacer()
            raise

    def cerrar(self, orden_id: int, datos: dict, usuario_id: int):
        self._autorizar(usuario_id, "CERRAR_FUSIONADO")
        lote = self.repo.lote_por_orden(orden_id)
        if lote is None:
            raise self._error("FUSION_LOT_NOT_FOUND", "La orden todavía no tiene un lote de fusionado.", 404)
        if lote.estado in {"CERRADO", "PARCIAL"}:
            raise self._error("FUSION_CLOSED", "El lote de fusionado ya está cerrado.", 409)
        estado = datos["estado"]
        motivo = (datos.get("motivo_pendiente") or "").strip() or None
        _, _, pendiente = self._avance(lote)
        hay_pendiente = any(pendiente.values())
        justificadas = self._normalizar(
            datos.get("cantidades_pendientes_justificadas_por_talla") or {}
        )
        if estado == "COMPLETO":
            diferencias = {
                talla: {
                    "pendiente": pendiente[talla],
                    "justificada": justificadas[talla],
                }
                for talla in TALLAS
                if pendiente[talla] != justificadas[talla]
            }
            if diferencias:
                raise self._error(
                    "INVALID_FUSION_BALANCE",
                    "Para cerrar completo, cada unidad pendiente debe justificarse por talla; las cantidades deben coincidir exactamente.",
                    422,
                )
            if hay_pendiente and (not motivo or len(motivo) < 10):
                raise self._error(
                    "PENDING_REASON_REQUIRED",
                    "La justificación de unidades pendientes debe explicar el motivo y tener al menos diez caracteres.",
                    422,
                )
            if not hay_pendiente and motivo:
                raise self._error(
                    "INVALID_FUSION_BALANCE",
                    "No registres una justificación de pendientes cuando no hay unidades pendientes.",
                    422,
                )
        elif any(justificadas.values()):
            raise self._error(
                "INVALID_FUSION_BALANCE",
                "En un cierre parcial, las unidades pendientes permanecen abiertas y no se justifican como cierre completo.",
                422,
            )
        if estado == "PARCIAL" and not hay_pendiente:
            raise self._error("NO_PENDING_UNITS", "No hay unidades pendientes para un cierre parcial.", 409)
        try:
            anterior = lote.estado
            lote.estado = "CERRADO" if estado == "COMPLETO" else "PARCIAL"
            lote.estado_cierre = estado
            lote.motivo_cierre = motivo
            lote.cerrado_por = usuario_id
            lote.cerrado_en = datetime.now(timezone.utc)
            self.repo.guardar_historial(
                HistorialFusionado(
                    lote_id=lote.id,
                    accion="LOTE_CERRADO",
                    estado_anterior=anterior,
                    estado_nuevo=lote.estado,
                    cantidades_snapshot={
                        "pendientePorTalla": pendiente,
                        "pendienteJustificadaPorTalla": justificadas,
                        "pendienteSinJustificarPorTalla": {
                            talla: pendiente[talla] - justificadas[talla]
                            for talla in TALLAS
                        },
                        "estadoCierre": estado,
                    },
                    actor_id=usuario_id,
                    motivo=motivo,
                )
            )
            self.repo.confirmar()
            return self._respuesta("Etapa de fusionado cerrada correctamente.", self._serializar(lote))
        except Exception:
            self.repo.deshacer()
            raise
