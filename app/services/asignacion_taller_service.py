import hashlib
import json
from datetime import date, datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.core.permisos import validar_permiso
from app.domain.asignacion_taller import AsignacionTaller, HistorialAsignacionTaller
from app.repositories.asignacion_taller_repository import AsignacionTallerRepository


TALLAS = ("S", "M", "L", "XL", "XXL")
ESTADOS_ORDEN_ASIGNABLES = {
    "CORTE_COMPLETADO",
    "CORTE_COMPLETO",
    "CORTE_PARCIAL",
    "CORTE_CERRADO_DIFERENCIA",
}
ETAPAS_CON_FUENTE_DISPONIBLE = {"ENSAMBLE"}


class AsignacionTallerService:
    MODULO = "MOD-03"
    RECURSO = "ORDENES_TRAZO"

    def __init__(self, repo: AsignacionTallerRepository):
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

    @classmethod
    def _cantidades(cls, valores: dict) -> dict[str, int]:
        if not isinstance(valores, dict):
            raise cls._error("INVALID_QUANTITY", "Las cantidades deben ser un objeto por talla.", 422)
        resultado = {talla: 0 for talla in TALLAS}
        vistas: set[str] = set()
        for talla, cantidad in valores.items():
            codigo = talla.strip().upper() if isinstance(talla, str) else ""
            if codigo not in TALLAS or codigo in vistas:
                raise cls._error("INVALID_SIZE", "Solo se permiten tallas S, M, L, XL y XXL.", 422)
            if isinstance(cantidad, bool) or not isinstance(cantidad, int) or cantidad < 0:
                raise cls._error("INVALID_QUANTITY", "Las cantidades deben ser enteros no negativos.", 422)
            resultado[codigo] = cantidad
            vistas.add(codigo)
        if not any(resultado.values()):
            raise cls._error("INVALID_QUANTITY", "La asignación debe incluir al menos una unidad.", 422)
        return resultado

    @staticmethod
    def _sumar(destino: dict[str, int], origen: dict | None):
        for talla in TALLAS:
            destino[talla] += int((origen or {}).get(talla, 0))

    @staticmethod
    def _hash(datos: dict) -> str:
        contenido = json.dumps(datos, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(contenido.encode("utf-8")).hexdigest()

    def _obtener_disponible(
        self,
        orden_id: int,
        excluir_asignacion_id: int | None = None,
        exigir_fuente_etapa: bool = True,
    ):
        orden = self.repo.obtener_orden(orden_id)
        if orden is None:
            raise self._error("ORDER_NOT_FOUND", "La orden de producción no existe.", 404)
        if orden.estado == "CANCELADA" or orden.estado not in ESTADOS_ORDEN_ASIGNABLES:
            raise self._error(
                "ORDER_NOT_ASSIGNABLE", "La orden está cerrada o no permite asignar trabajo externo.", 409
            )
        lote = self.repo.lote_fusionado_orden(orden_id)
        if lote is None or lote.estado_cierre not in {"COMPLETO", "PARCIAL"}:
            if not exigir_fuente_etapa:
                procesado = {talla: 0 for talla in TALLAS}
                reservado = {talla: 0 for talla in TALLAS}
                for asignacion in self.repo.asignaciones_orden(orden_id):
                    if asignacion.id == excluir_asignacion_id:
                        continue
                    if asignacion.estado in self.repo.ESTADOS_RESERVAN_CANTIDAD:
                        self._sumar(reservado, asignacion.cantidades_por_talla)
                return orden, procesado, reservado, {talla: 0 for talla in TALLAS}
            raise self._error(
                "STAGE_INPUT_UNAVAILABLE", "La orden no tiene unidades de fusionado cerradas disponibles para asignar.", 409
            )
        procesado = {talla: 0 for talla in TALLAS}
        for sesion in self.repo.sesiones_fusionado(lote.id):
            self._sumar(procesado, sesion.cantidades_procesadas_por_talla)

        reservado = {talla: 0 for talla in TALLAS}
        for asignacion in self.repo.asignaciones_orden(orden_id):
            if asignacion.id == excluir_asignacion_id:
                continue
            if asignacion.estado in self.repo.ESTADOS_RESERVAN_CANTIDAD:
                self._sumar(reservado, asignacion.cantidades_por_talla)
        disponible = {
            talla: max(procesado[talla] - reservado[talla], 0)
            for talla in TALLAS
        }
        return orden, procesado, reservado, disponible

    @staticmethod
    def _snapshot(asignacion: AsignacionTaller) -> dict:
        return {
            "asignacionTallerId": asignacion.id,
            "ordenId": asignacion.orden_codigo_snapshot,
            "ordenDbId": asignacion.orden_trazo_id,
            "etapa": asignacion.etapa,
            "taller": {
                "id": asignacion.taller_id,
                "codigo": asignacion.taller_codigo_snapshot,
                "nombre": asignacion.taller_nombre_snapshot,
            },
            "cantidadesPorTalla": asignacion.cantidades_por_talla,
            "totalUnidades": asignacion.total_unidades,
            "fechaEntregaPlaneada": asignacion.fecha_entrega_planeada.isoformat(),
            "fechaRetornoComprometida": asignacion.fecha_retorno_comprometida.isoformat(),
            "estado": asignacion.estado,
            "version": asignacion.version,
            "observacion": asignacion.observacion,
            "claveIdempotencia": asignacion.clave_idempotencia,
            "asignadoPor": asignacion.asignado_por,
            "asignadoEn": asignacion.asignado_en.isoformat() if asignacion.asignado_en else None,
        }

    def _serializar(self, asignacion: AsignacionTaller) -> dict:
        return {
            **self._snapshot(asignacion),
            "historial": [
                {
                    "accion": evento.accion,
                    "valoresAnteriores": evento.valores_anteriores,
                    "valoresNuevos": evento.valores_nuevos,
                    "actorId": evento.actor_id,
                    "fechaHora": evento.fecha_hora.isoformat() if evento.fecha_hora else None,
                    "motivo": evento.motivo,
                }
                for evento in self.repo.historial_asignacion(asignacion.id)
            ],
        }

    @staticmethod
    def _respuesta(mensaje: str, datos: dict, **extra):
        return {
            "success": True,
            "message": mensaje,
            "data": datos,
            "trace_id": str(uuid4()),
            **extra,
        }

    def consultar(self, orden_id: int, usuario_id: int):
        self._autorizar(usuario_id, "CONSULTAR_ASIGNACIONES_TALLER")
        orden, procesado, reservado, disponible_etapa = self._obtener_disponible(
            orden_id, exigir_fuente_etapa=False
        )
        objetivo_orden = {talla: 0 for talla in TALLAS}
        for fila in orden.tallas:
            if fila.talla in objetivo_orden:
                objetivo_orden[fila.talla] += int(fila.cantidad_objetivo)
        pendiente_orden = {
            talla: max(objetivo_orden[talla] - reservado[talla], 0)
            for talla in TALLAS
        }
        filas = self.repo.asignaciones_orden(orden_id)
        return self._respuesta(
            "Asignaciones de taller consultadas correctamente.",
            {
                "ordenId": orden.codigo,
                "ordenDbId": orden.id,
                "unidadesFusionadasDisponiblesPorTalla": procesado,
                "reservadoPorTalla": reservado,
                "pendienteDisponiblePorTalla": pendiente_orden,
                "disponibleParaEtapaPorTalla": disponible_etapa,
                "totalPendienteDisponible": sum(pendiente_orden.values()),
                "asignaciones": [self._serializar(fila) for fila in filas],
            },
        )

    def crear(self, orden_id: int, datos: dict, usuario_id: int):
        self._autorizar(usuario_id, "ASIGNAR_TALLER")
        cantidades = self._cantidades(datos["cantidades_por_talla"])
        etapa = datos["etapa"].strip().upper()
        proveedor_id = datos["taller_id"]
        entrega = datos["fecha_entrega_planeada"]
        retorno = datos["fecha_retorno_comprometida"]
        observacion = (datos.get("observacion") or "").strip() or None
        clave = datos["clave_idempotencia"].strip()
        if entrega is None or retorno is None or retorno < entrega:
            raise self._error(
                "INVALID_DATE_RANGE", "La fecha de retorno debe ser igual o posterior a la entrega planeada.", 422
            )
        solicitud = {
            "ordenId": orden_id,
            "etapa": etapa,
            "tallerId": proveedor_id,
            "cantidadesPorTalla": cantidades,
            "fechaEntregaPlaneada": entrega.isoformat(),
            "fechaRetornoComprometida": retorno.isoformat(),
            "observacion": observacion,
        }
        hash_solicitud = self._hash(solicitud)
        existente = self.repo.asignacion_por_clave(clave)
        if existente:
            if existente.hash_solicitud != hash_solicitud:
                raise self._error(
                    "DUPLICATE_ASSIGNMENT", "La clave idempotente ya se usó con otros datos.", 409
                )
            return self._respuesta(
                "La asignación ya había sido registrada.",
                {
                    **(existente.resultado_snapshot or self._serializar(existente)),
                    "duplicado": True,
                },
            )

        proveedor = self.repo.proveedor(proveedor_id)
        if proveedor is None:
            raise self._error("WORKSHOP_NOT_FOUND", "El taller indicado no existe.", 404)
        if not proveedor.activo:
            raise self._error("WORKSHOP_INACTIVE", "El taller está inactivo y no admite nuevas asignaciones.", 422)
        valor_etapa = self.repo.etapa_activa(etapa)
        if valor_etapa is None:
            raise self._error("INVALID_STAGE", "La etapa no existe o está inactiva en el catálogo de producción.", 422)
        if etapa not in ETAPAS_CON_FUENTE_DISPONIBLE:
            raise self._error(
                "STAGE_INPUT_UNAVAILABLE",
                "Solo se puede asignar ENSAMBLE porque es la única etapa con unidades disponibles verificables en este flujo.",
                409,
            )

        orden, _, _, disponible = self._obtener_disponible(
            orden_id, exigir_fuente_etapa=True
        )
        referencia_en_body = datos.get("orden_id")
        if referencia_en_body and str(referencia_en_body).strip() not in {str(orden.id), orden.codigo}:
            raise self._error("ORDER_MISMATCH", "La ordenId del cuerpo no coincide con la orden de la ruta.", 422)
        excedidas = {
            talla: {"solicitada": cantidades[talla], "disponible": disponible[talla]}
            for talla in TALLAS
            if cantidades[talla] > disponible[talla]
        }
        if excedidas:
            raise HTTPException(
                status_code=409,
                detail={
                    "codigo": "QUANTITY_EXCEEDED",
                    "message": "La asignación supera el pendiente disponible por talla.",
                    "detalle": [
                        {"talla": talla, **valores, "pendienteDisponiblePorTalla": disponible}
                        for talla, valores in excedidas.items()
                    ],
                },
            )
        try:
            asignacion = AsignacionTaller(
                orden_trazo_id=orden.id,
                orden_codigo_snapshot=orden.codigo,
                etapa=etapa,
                taller_id=proveedor.id,
                taller_codigo_snapshot=proveedor.identificacion,
                taller_nombre_snapshot=proveedor.nombre_razon_social,
                cantidades_por_talla=cantidades,
                total_unidades=sum(cantidades.values()),
                fecha_entrega_planeada=entrega,
                fecha_retorno_comprometida=retorno,
                estado="PROGRAMADA",
                version=1,
                observacion=observacion,
                clave_idempotencia=clave,
                hash_solicitud=hash_solicitud,
                asignado_por=usuario_id,
            )
            self.repo.guardar_asignacion(asignacion)
            self.repo.guardar_historial(
                HistorialAsignacionTaller(
                    asignacion_id=asignacion.id,
                    accion="ASIGNADA",
                    valores_anteriores=None,
                    valores_nuevos=self._snapshot(asignacion),
                    actor_id=usuario_id,
                    motivo=observacion,
                )
            )
            asignacion.resultado_snapshot = self._serializar(asignacion)
            self.repo.confirmar()
            return self._respuesta(
                "Taller asignado y fechas programadas correctamente.",
                {**self._serializar(asignacion), "duplicado": False},
            )
        except HTTPException:
            self.repo.deshacer()
            raise
        except IntegrityError as exc:
            self.repo.deshacer()
            retry = self.repo.asignacion_por_clave(clave)
            if retry and retry.hash_solicitud == hash_solicitud:
                return self._respuesta(
                    "La asignación ya había sido registrada.",
                    {
                        **(retry.resultado_snapshot or self._serializar(retry)),
                        "duplicado": True,
                    },
                )
            raise self._error("DUPLICATE_ASSIGNMENT", "La asignación ya fue registrada.", 409) from exc
        except Exception:
            self.repo.deshacer()
            raise

    def reprogramar(self, asignacion_id: int, datos: dict, usuario_id: int):
        self._autorizar(usuario_id, "REPROGRAMAR_TALLER")
        asignacion = self.repo.asignacion(asignacion_id)
        if asignacion is None:
            raise self._error("ASSIGNMENT_NOT_FOUND", "La asignación de taller no existe.", 404)
        if asignacion.estado != "PROGRAMADA":
            raise self._error(
                "CUSTODY_NOT_RESOLVED",
                "Solo se puede reprogramar una asignación programada; resuelve primero cualquier entrega o retorno físico.",
                409,
            )
        previo = self._snapshot(asignacion)
        etapa = (datos.get("etapa") or asignacion.etapa).strip().upper()
        taller_id = datos.get("taller_id") or asignacion.taller_id
        cantidades = (
            self._cantidades(datos["cantidades_por_talla"])
            if datos.get("cantidades_por_talla") is not None
            else asignacion.cantidades_por_talla
        )
        entrega = datos.get("fecha_entrega_planeada") or asignacion.fecha_entrega_planeada
        retorno = datos.get("fecha_retorno_comprometida") or asignacion.fecha_retorno_comprometida
        observacion = (
            (datos["observacion"].strip() or None)
            if datos.get("observacion") is not None
            else asignacion.observacion
        )
        motivo = datos["motivo"].strip()
        if retorno < entrega:
            raise self._error("INVALID_DATE_RANGE", "La fecha de retorno debe ser igual o posterior a la entrega planeada.", 422)
        proveedor = self.repo.proveedor(taller_id)
        if proveedor is None:
            raise self._error("WORKSHOP_NOT_FOUND", "El taller indicado no existe.", 404)
        if not proveedor.activo:
            raise self._error("WORKSHOP_INACTIVE", "El taller está inactivo y no admite nuevas asignaciones.", 422)
        if self.repo.etapa_activa(etapa) is None:
            raise self._error("INVALID_STAGE", "La etapa no existe o está inactiva en el catálogo de producción.", 422)
        if etapa not in ETAPAS_CON_FUENTE_DISPONIBLE:
            raise self._error(
                "STAGE_INPUT_UNAVAILABLE",
                "Solo se puede asignar ENSAMBLE porque es la única etapa con unidades disponibles verificables en este flujo.",
                409,
            )
        _, _, _, disponible = self._obtener_disponible(
            asignacion.orden_trazo_id, excluir_asignacion_id=asignacion.id
        )
        excedidas = {
            talla: {"solicitada": cantidades[talla], "disponible": disponible[talla]}
            for talla in TALLAS
            if cantidades[talla] > disponible[talla]
        }
        if excedidas:
            raise self._error("QUANTITY_EXCEEDED", "La reprogramación supera el pendiente disponible por talla.", 409)
        try:
            asignacion.etapa = etapa
            asignacion.taller_id = proveedor.id
            asignacion.taller_codigo_snapshot = proveedor.identificacion
            asignacion.taller_nombre_snapshot = proveedor.nombre_razon_social
            asignacion.cantidades_por_talla = cantidades
            asignacion.total_unidades = sum(cantidades.values())
            asignacion.fecha_entrega_planeada = entrega
            asignacion.fecha_retorno_comprometida = retorno
            asignacion.observacion = observacion
            asignacion.version += 1
            nuevo = self._snapshot(asignacion)
            self.repo.guardar_historial(
                HistorialAsignacionTaller(
                    asignacion_id=asignacion.id,
                    accion="REPROGRAMADA",
                    valores_anteriores=previo,
                    valores_nuevos=nuevo,
                    actor_id=usuario_id,
                    motivo=motivo,
                )
            )
            self.repo.confirmar()
            return self._respuesta("Asignación de taller reprogramada correctamente.", self._serializar(asignacion))
        except Exception:
            self.repo.deshacer()
            raise

    def cancelar(self, asignacion_id: int, motivo: str, usuario_id: int):
        self._autorizar(usuario_id, "CANCELAR_ASIGNACION_TALLER")
        asignacion = self.repo.asignacion(asignacion_id)
        if asignacion is None:
            raise self._error("ASSIGNMENT_NOT_FOUND", "La asignación de taller no existe.", 404)
        if asignacion.estado == "CANCELADA":
            return self._respuesta("La asignación ya estaba cancelada.", self._serializar(asignacion))
        if asignacion.estado != "PROGRAMADA":
            raise self._error(
                "CUSTODY_NOT_RESOLVED",
                "No se puede cancelar: primero debe resolverse la custodia física de las unidades.",
                409,
            )
        try:
            previo = self._snapshot(asignacion)
            asignacion.estado = "CANCELADA"
            asignacion.version += 1
            nuevo = self._snapshot(asignacion)
            self.repo.guardar_historial(
                HistorialAsignacionTaller(
                    asignacion_id=asignacion.id,
                    accion="CANCELADA",
                    valores_anteriores=previo,
                    valores_nuevos=nuevo,
                    actor_id=usuario_id,
                    motivo=motivo.strip(),
                )
            )
            self.repo.confirmar()
            return self._respuesta(
                "Asignación cancelada y cantidades liberadas.", self._serializar(asignacion)
            )
        except Exception:
            self.repo.deshacer()
            raise
