import hashlib
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.core.permisos import validar_permiso
from app.domain.asignacion_taller import AsignacionTaller
from app.domain.recepcion_taller import (
    CierreRecepcionTaller,
    EntregaTaller,
    HistorialRecepcionTaller,
    RecepcionTaller,
)
from app.repositories.recepcion_taller_repository import RecepcionTallerRepository


TALLAS = ("S", "M", "L", "XL", "XXL")
ZONA_LOCAL = timezone(timedelta(hours=-5), name="America/Bogota")
ESTADOS_ABIERTOS = {"PROGRAMADA", "EN_TRANSITO", "RECIBIDA_PARCIAL"}


class RecepcionTallerService:
    MODULO = "MOD-03"
    RECURSO = "ORDENES_TRAZO"

    def __init__(self, repo: RecepcionTallerRepository):
        self.repo = repo

    @staticmethod
    def _error(codigo: str, mensaje: str, status_code: int):
        return HTTPException(
            status_code=status_code,
            detail={"codigo": codigo, "message": mensaje, "detalle": []},
        )

    def _autorizar(self, usuario_id: int, accion: str):
        usuario = self.repo.usuario(usuario_id)
        if usuario is None or usuario.estado != "ACTIVO":
            raise self._error("UNAUTHENTICATED", "El usuario no existe o está inactivo.", 401)
        if self.repo.es_administrador(usuario_id):
            return
        validar_permiso(self.repo.db, usuario_id, self.MODULO, self.RECURSO, accion)
        if usuario.area not in {"PRODUCCION", "BODEGA"}:
            raise self._error(
                "FORBIDDEN", "La acción requiere un usuario autorizado de Producción o Bodega.", 403
            )

    @classmethod
    def _cantidades(cls, valores: dict, permitir_cero_total: bool = False) -> dict[str, int]:
        if not isinstance(valores, dict):
            raise cls._error("INVALID_QUANTITY", "Las cantidades deben enviarse por talla.", 422)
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
        if not permitir_cero_total and not any(resultado.values()):
            raise cls._error("INVALID_QUANTITY", "Debe reportarse al menos una unidad.", 422)
        return resultado

    @classmethod
    def _observaciones_por_talla(cls, valores: dict | None) -> dict[str, str]:
        if valores is None:
            return {}
        if not isinstance(valores, dict):
            raise cls._error("INVALID_OBSERVATION", "Las observaciones deben enviarse por talla.", 422)
        resultado: dict[str, str] = {}
        for talla, observacion in valores.items():
            codigo = talla.strip().upper() if isinstance(talla, str) else ""
            if codigo not in TALLAS:
                raise cls._error("INVALID_SIZE", "La observación usa una talla no permitida.", 422)
            if not isinstance(observacion, str) or len(observacion.strip()) > 500:
                raise cls._error("INVALID_OBSERVATION", "Cada observación debe ser texto de hasta 500 caracteres.", 422)
            if observacion.strip():
                resultado[codigo] = observacion.strip()
        return resultado

    @staticmethod
    def _sumar(destino: dict[str, int], origen: dict | None):
        for talla in TALLAS:
            destino[talla] += int((origen or {}).get(talla, 0))

    @staticmethod
    def _hash(datos: dict) -> str:
        serializado = json.dumps(datos, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(serializado.encode("utf-8")).hexdigest()

    @staticmethod
    def _fecha_local(fecha: datetime) -> datetime:
        if fecha.tzinfo is None:
            return fecha.replace(tzinfo=ZONA_LOCAL)
        return fecha.astimezone(ZONA_LOCAL)

    @staticmethod
    def _fecha_iso(fecha: datetime | None):
        if fecha is None:
            return None
        if fecha.tzinfo is None:
            fecha = fecha.replace(tzinfo=ZONA_LOCAL)
        return fecha.isoformat()

    @staticmethod
    def _respuesta(mensaje: str, datos: dict):
        return {"success": True, "message": mensaje, "data": datos, "trace_id": str(uuid4())}

    def _validar_asignacion_abierta(self, asignacion: AsignacionTaller):
        if asignacion.estado not in ESTADOS_ABIERTOS:
            raise self._error(
                "INVALID_ASSIGNMENT_STATE",
                "La asignación está cancelada, cerrada o no admite movimientos físicos.",
                409,
            )
        if self.repo.cierre(asignacion.id) is not None:
            raise self._error("INVALID_ASSIGNMENT_STATE", "La recepción de esta asignación ya fue cerrada.", 409)

    def _totales(self, asignacion_id: int, excluir_recepcion_id: int | None = None):
        asignacion = self.repo.asignacion(asignacion_id)
        programado = {
            talla: int((asignacion.cantidades_por_talla or {}).get(talla, 0))
            for talla in TALLAS
        }
        entregado = {talla: 0 for talla in TALLAS}
        for entrega in self.repo.entregas(asignacion_id):
            self._sumar(entregado, entrega.cantidades_entregadas_por_talla)
        recibido = {talla: 0 for talla in TALLAS}
        observado = {talla: 0 for talla in TALLAS}
        excedente = {talla: 0 for talla in TALLAS}
        for recepcion in self.repo.recepciones(asignacion_id, solo_vigentes=True):
            if recepcion.id == excluir_recepcion_id:
                continue
            self._sumar(recibido, recepcion.cantidades_recibidas_por_talla)
            self._sumar(observado, recepcion.cantidades_observadas_por_talla)
            self._sumar(excedente, recepcion.cantidades_excedentes_por_talla)
        pendiente_retorno = {
            talla: max(entregado[talla] - recibido[talla], 0) for talla in TALLAS
        }
        pendiente_entrega = {
            talla: max(programado[talla] - entregado[talla], 0) for talla in TALLAS
        }
        return programado, entregado, recibido, observado, excedente, pendiente_entrega, pendiente_retorno

    @staticmethod
    def _snapshot_entrega(entrega: EntregaTaller):
        return {
            "entregaId": entrega.id,
            "cantidadesEntregadasPorTalla": entrega.cantidades_entregadas_por_talla,
            "fechaEntrega": RecepcionTallerService._fecha_iso(entrega.fecha_entrega),
            "observacion": entrega.observacion,
            "claveIdempotencia": entrega.clave_idempotencia,
            "entregadoPor": entrega.entregado_por,
            "registradoEn": RecepcionTallerService._fecha_iso(entrega.registrado_en),
        }

    @staticmethod
    def _snapshot_recepcion(recepcion: RecepcionTaller):
        return {
            "recepcionId": recepcion.id,
            "cantidadesRecibidasPorTalla": recepcion.cantidades_recibidas_por_talla,
            "cantidadesObservadasPorTalla": recepcion.cantidades_observadas_por_talla,
            "cantidadesExcedentesPorTalla": recepcion.cantidades_excedentes_por_talla,
            "observacionesPorTalla": recepcion.observaciones_por_talla,
            "observacion": recepcion.observacion,
            "fechaRecepcion": RecepcionTallerService._fecha_iso(recepcion.fecha_recepcion),
            "claveIdempotencia": recepcion.clave_idempotencia,
            "recibidoPor": recepcion.recibido_por,
            "recibidoEn": RecepcionTallerService._fecha_iso(recepcion.recibido_en),
            "vigente": recepcion.vigente,
            "corregidaDeId": recepcion.corregida_de_id,
            "motivoCorreccion": recepcion.motivo_correccion,
        }

    def _serializar_historial(self, asignacion_id: int):
        return [
            {
                "accion": evento.accion,
                "entregaId": evento.entrega_id,
                "recepcionId": evento.recepcion_id,
                "valoresAnteriores": evento.valores_anteriores,
                "valoresNuevos": evento.valores_nuevos,
                "actorId": evento.actor_id,
                "fechaHora": self._fecha_iso(evento.fecha_hora),
                "motivo": evento.motivo,
            }
            for evento in self.repo.historial(asignacion_id)
        ]

    def registrar_entrega(self, asignacion_id: int, datos: dict, usuario_id: int):
        self._autorizar(usuario_id, "REGISTRAR_ENTREGA_TALLER")
        cantidades = self._cantidades(datos["cantidades_entregadas_por_talla"])
        fecha = self._fecha_local(datos["fecha_entrega"])
        observacion = (datos.get("observacion") or "").strip() or None
        clave = datos["clave_idempotencia"].strip()
        solicitud = {
            "asignacionId": asignacion_id,
            "cantidadesEntregadasPorTalla": cantidades,
            "fechaEntrega": fecha.isoformat(),
            "observacion": observacion,
        }
        hash_solicitud = self._hash(solicitud)
        anterior = self.repo.entrega_por_clave(clave)
        if anterior:
            if anterior.solicitud_hash != hash_solicitud:
                raise self._error("DUPLICATE_DELIVERY", "La clave idempotente ya se usó con otros datos.", 409)
            return self._respuesta(
                "La entrega física ya había sido registrada.",
                {**self._snapshot_entrega(anterior), "duplicado": True},
            )
        asignacion = self.repo.asignacion(asignacion_id)
        if asignacion is None:
            raise self._error("ASSIGNMENT_NOT_FOUND", "La asignación de taller no existe.", 404)
        self._validar_asignacion_abierta(asignacion)
        programado, entregado, recibido, observado, excedente, pendiente_entrega, _ = self._totales(asignacion_id)
        sobreentregas = {
            talla: {"solicitada": cantidades[talla], "pendienteEntrega": pendiente_entrega[talla]}
            for talla in TALLAS
            if cantidades[talla] > pendiente_entrega[talla]
        }
        if sobreentregas:
            raise self._error("DELIVERED_QUANTITY_EXCEEDED", "La entrega física supera lo programado por talla.", 409)
        previo_estado = asignacion.estado
        previo = {"estado": previo_estado, "version": asignacion.version}
        try:
            entrega = self.repo.guardar(
                EntregaTaller(
                    asignacion_id=asignacion.id,
                    cantidades_entregadas_por_talla=cantidades,
                    fecha_entrega=fecha,
                    observacion=observacion,
                    clave_idempotencia=clave,
                    solicitud_hash=hash_solicitud,
                    entregado_por=usuario_id,
                )
            )
            asignacion.estado = "EN_TRANSITO"
            asignacion.version += 1
            valores = self._snapshot_entrega(entrega)
            self.repo.guardar(
                HistorialRecepcionTaller(
                    asignacion_id=asignacion.id,
                    entrega_id=entrega.id,
                    accion="ENTREGA_FISICA_REGISTRADA",
                    valores_anteriores=previo,
                    valores_nuevos={**valores, "estadoAsignacion": asignacion.estado},
                    actor_id=usuario_id,
                    motivo=observacion,
                )
            )
            self.repo.confirmar()
            return self._respuesta(
                "Entrega física al taller registrada correctamente.",
                {**valores, "estadoAsignacion": asignacion.estado, "duplicado": False},
            )
        except IntegrityError as exc:
            self.repo.deshacer()
            repetida = self.repo.entrega_por_clave(clave)
            if repetida and repetida.solicitud_hash == hash_solicitud:
                return self._respuesta(
                    "La entrega física ya había sido registrada.",
                    {**self._snapshot_entrega(repetida), "duplicado": True},
                )
            raise self._error("DUPLICATE_DELIVERY", "La entrega ya fue registrada con otra solicitud.", 409) from exc
        except Exception:
            self.repo.deshacer()
            raise

    def consultar(self, asignacion_id: int, usuario_id: int):
        self._autorizar(usuario_id, "CONSULTAR_RECEPCIONES_TALLER")
        asignacion = self.repo.asignacion(asignacion_id)
        if asignacion is None:
            raise self._error("ASSIGNMENT_NOT_FOUND", "La asignación de taller no existe.", 404)
        programado, entregado, recibido, observado, excedente, pendiente_entrega, pendiente = self._totales(asignacion_id)
        cierre = self.repo.cierre(asignacion_id)
        return self._respuesta(
            "Recepciones del taller consultadas correctamente.",
            {
                "asignacionTallerId": asignacion.id,
                "ordenId": asignacion.orden_codigo_snapshot,
                "ordenDbId": asignacion.orden_trazo_id,
                "etapa": asignacion.etapa,
                "taller": {
                    "id": asignacion.taller_id,
                    "codigo": asignacion.taller_codigo_snapshot,
                    "nombre": asignacion.taller_nombre_snapshot,
                },
                "estado": asignacion.estado,
                "programadoPorTalla": programado,
                "entregadoPorTalla": entregado,
                "pendienteEntregaPorTalla": pendiente_entrega,
                "recibidoAcumuladoPorTalla": recibido,
                "observadoAcumuladoPorTalla": observado,
                "excedentePendienteRevisionPorTalla": excedente,
                "pendientePorTalla": pendiente,
                "totalProgramado": sum(programado.values()),
                "totalEntregado": sum(entregado.values()),
                "totalPendienteEntrega": sum(pendiente_entrega.values()),
                "totalRecibido": sum(recibido.values()),
                "totalObservado": sum(observado.values()),
                "totalExcedentePendienteRevision": sum(excedente.values()),
                "totalPendiente": sum(pendiente.values()),
                "entregas": [self._snapshot_entrega(fila) for fila in self.repo.entregas(asignacion_id)],
                "recepciones": [self._snapshot_recepcion(fila) for fila in self.repo.recepciones(asignacion_id)],
                "cierre": None if cierre is None else {
                    "estado": cierre.estado,
                    "pendientePorTalla": cierre.pendiente_por_talla,
                    "diferenciaPorTalla": cierre.diferencia_por_talla,
                    "motivo": cierre.motivo,
                    "cerradoPor": cierre.cerrado_por,
                    "cerradoEn": self._fecha_iso(cierre.cerrado_en),
                },
                "historial": self._serializar_historial(asignacion_id),
            },
        )

    def _preparar_recepcion(self, asignacion_id: int, datos: dict, usuario_id: int, excluir_id: int | None = None):
        cantidades_reportadas = self._cantidades(datos["cantidades_recibidas_por_talla"])
        observadas = self._cantidades(
            datos.get("cantidades_observadas_por_talla") or {}, permitir_cero_total=True
        )
        observaciones_talla = self._observaciones_por_talla(datos.get("observaciones_por_talla"))
        for talla in TALLAS:
            if observadas[talla] > cantidades_reportadas[talla]:
                raise self._error("INVALID_OBSERVED_QUANTITY", "Las unidades observadas no pueden superar las recibidas por talla.", 422)
            if observadas[talla] and not observaciones_talla.get(talla) and not datos.get("observacion"):
                raise self._error("OBSERVATION_REQUIRED", "Describe el daño o diferencia de las unidades observadas.", 422)
        fecha = self._fecha_local(datos["fecha_recepcion"])
        observacion = (datos.get("observacion") or "").strip() or None
        programado, entregado, recibido, recibido_observado, excedente_actual, pendiente_entrega, pendiente = self._totales(
            asignacion_id, excluir_id
        )
        aceptadas = {talla: 0 for talla in TALLAS}
        excedente = {talla: 0 for talla in TALLAS}
        for talla in TALLAS:
            capacidad = max(entregado[talla] - recibido[talla], 0)
            aceptadas[talla] = min(cantidades_reportadas[talla], capacidad)
            excedente[talla] = max(cantidades_reportadas[talla] - capacidad, 0)
        if any(excedente.values()):
            motivo_excedente = (datos.get("motivo_excedente") or "").strip()
            if not datos.get("autorizar_excedente") or len(motivo_excedente) < 5:
                raise self._error(
                    "RECEIVED_QUANTITY_EXCEEDED",
                    "El excedente requiere revisión, autorización y motivo; no se sumará al recibido válido.",
                    409,
                )
            self._autorizar(usuario_id, "AUTORIZAR_EXCEDENTE_RECEPCION_TALLER")
        for talla in TALLAS:
            if observadas[talla] > aceptadas[talla]:
                raise self._error(
                    "INVALID_OBSERVED_QUANTITY",
                    "Las cantidades observadas deben pertenecer a las unidades recibidas válidas, no al excedente.",
                    422,
                )
        solicitud = {
            "asignacionId": asignacion_id,
            "fechaRecepcion": fecha.isoformat(),
            "cantidadesReportadasPorTalla": cantidades_reportadas,
            "cantidadesAceptadasPorTalla": aceptadas,
            "cantidadesObservadasPorTalla": observadas,
            "cantidadesExcedentesPorTalla": excedente,
            "observacionesPorTalla": observaciones_talla,
            "observacion": observacion,
            "motivoExcedente": datos.get("motivo_excedente"),
        }
        return solicitud, aceptadas, observadas, excedente, fecha, observacion, observaciones_talla

    def registrar_recepcion(self, asignacion_id: int, datos: dict, usuario_id: int):
        self._autorizar(usuario_id, "REGISTRAR_RECEPCION_TALLER")
        clave = datos["clave_idempotencia"].strip()
        fecha = self._fecha_local(datos["fecha_recepcion"])
        solicitud_previa = {
            "asignacionId": asignacion_id,
            "fechaRecepcion": fecha.isoformat(),
            "cantidadesReportadasPorTalla": self._cantidades(datos["cantidades_recibidas_por_talla"]),
            "cantidadesObservadasPorTalla": self._cantidades(datos.get("cantidades_observadas_por_talla") or {}, True),
            "observacionesPorTalla": self._observaciones_por_talla(datos.get("observaciones_por_talla")),
            "observacion": datos.get("observacion"),
            "motivoExcedente": datos.get("motivo_excedente"),
        }
        hash_base = self._hash(solicitud_previa)
        duplicada = self.repo.recepcion_por_clave(clave)
        if duplicada:
            if duplicada.solicitud_hash != hash_base:
                raise self._error("DUPLICATE_RECEIPT", "La clave idempotente ya se usó con otros datos.", 409)
            return self._respuesta(
                "La recepción ya había sido registrada.",
                {**self._snapshot_recepcion(duplicada), "duplicado": True},
            )
        asignacion = self.repo.asignacion(asignacion_id)
        if asignacion is None:
            raise self._error("ASSIGNMENT_NOT_FOUND", "La asignación de taller no existe.", 404)
        self._validar_asignacion_abierta(asignacion)
        if asignacion.estado not in {"EN_TRANSITO", "RECIBIDA_PARCIAL"}:
            raise self._error("NO_PHYSICAL_DELIVERY", "La programación no demuestra una entrega física; registra primero la entrega al taller.", 409)
        if not self.repo.entregas(asignacion_id):
            raise self._error("NO_PHYSICAL_DELIVERY", "No hay entrega física registrada para esta asignación.", 409)
        solicitud, aceptadas, observadas, excedente, fecha, observacion, observaciones_talla = self._preparar_recepcion(
            asignacion_id, datos, usuario_id
        )
        hash_solicitud = self._hash(solicitud_previa)
        previo_estado = asignacion.estado
        try:
            recepcion = self.repo.guardar(
                RecepcionTaller(
                    asignacion_id=asignacion.id,
                    cantidades_recibidas_por_talla=aceptadas,
                    cantidades_observadas_por_talla=observadas,
                    cantidades_excedentes_por_talla=excedente,
                    observaciones_por_talla=observaciones_talla,
                    observacion=observacion,
                    fecha_recepcion=fecha,
                    clave_idempotencia=clave,
                    solicitud_hash=hash_solicitud,
                    recibido_por=usuario_id,
                )
            )
            _, entregado, recibido, _, _, _, _ = self._totales(asignacion_id)
            if all(entregado[talla] == asignacion.cantidades_por_talla.get(talla, 0) for talla in TALLAS) and all(
                recibido[talla] == asignacion.cantidades_por_talla.get(talla, 0) for talla in TALLAS
            ):
                asignacion.estado = "RECIBIDA"
            elif any(recibido.values()):
                asignacion.estado = "RECIBIDA_PARCIAL"
            else:
                asignacion.estado = "EN_TRANSITO"
            asignacion.version += 1
            snapshot = self._snapshot_recepcion(recepcion)
            self.repo.guardar(
                HistorialRecepcionTaller(
                    asignacion_id=asignacion.id,
                    recepcion_id=recepcion.id,
                    accion="RECEPCION_REGISTRADA",
                    valores_anteriores={"estadoAsignacion": previo_estado},
                    valores_nuevos={**snapshot, "estadoAsignacion": asignacion.estado},
                    actor_id=usuario_id,
                    motivo=observacion,
                )
            )
            self.repo.confirmar()
            return self._respuesta(
                "Recepción del taller registrada correctamente.",
                {**snapshot, "estadoAsignacion": asignacion.estado, "duplicado": False},
            )
        except IntegrityError as exc:
            self.repo.deshacer()
            repetida = self.repo.recepcion_por_clave(clave)
            if repetida and repetida.solicitud_hash == hash_solicitud:
                return self._respuesta(
                    "La recepción ya había sido registrada.",
                    {**self._snapshot_recepcion(repetida), "duplicado": True},
                )
            raise self._error("DUPLICATE_RECEIPT", "La recepción ya fue registrada con otra solicitud.", 409) from exc
        except Exception:
            self.repo.deshacer()
            raise

    def corregir_recepcion(self, recepcion_id: int, datos: dict, usuario_id: int):
        self._autorizar(usuario_id, "CORREGIR_RECEPCION_TALLER")
        original = self.repo.recepcion(recepcion_id)
        if original is None:
            raise self._error("RECEIPT_NOT_FOUND", "La recepción indicada no existe.", 404)
        asignacion = self.repo.asignacion(original.asignacion_id)
        if asignacion is None:
            raise self._error("ASSIGNMENT_NOT_FOUND", "La asignación de taller no existe.", 404)
        if asignacion.estado in {"CANCELADA", "DIFERENCIA"} or self.repo.cierre(asignacion.id):
            raise self._error("INVALID_ASSIGNMENT_STATE", "La asignación está cerrada y no admite correcciones.", 409)
        clave = datos["clave_idempotencia"].strip()
        fecha = self._fecha_local(datos["fecha_recepcion"])
        solicitud_previa = {
            "asignacionId": asignacion.id,
            "fechaRecepcion": fecha.isoformat(),
            "cantidadesReportadasPorTalla": self._cantidades(datos["cantidades_recibidas_por_talla"]),
            "cantidadesObservadasPorTalla": self._cantidades(datos.get("cantidades_observadas_por_talla") or {}, True),
            "observacionesPorTalla": self._observaciones_por_talla(datos.get("observaciones_por_talla")),
            "observacion": datos.get("observacion"),
            "motivoExcedente": datos.get("motivo_excedente"),
            "corregidaDeId": original.id,
            "motivoCorreccion": datos["motivo"].strip(),
        }
        hash_solicitud = self._hash(solicitud_previa)
        duplicada = self.repo.recepcion_por_clave(clave)
        if duplicada:
            if duplicada.solicitud_hash != hash_solicitud:
                raise self._error("DUPLICATE_RECEIPT", "La clave idempotente ya se usó con otros datos.", 409)
            return self._respuesta("La corrección ya había sido registrada.", {**self._snapshot_recepcion(duplicada), "duplicado": True})
        if not original.vigente:
            raise self._error("INVALID_RECEIPT_STATE", "La recepción ya fue corregida y no es la vigente.", 409)
        solicitud, aceptadas, observadas, excedente, fecha, observacion, observaciones_talla = self._preparar_recepcion(
            asignacion.id, datos, usuario_id, excluir_id=original.id
        )
        try:
            previo = self._snapshot_recepcion(original)
            original.vigente = False
            reemplazo = self.repo.guardar(
                RecepcionTaller(
                    asignacion_id=asignacion.id,
                    cantidades_recibidas_por_talla=aceptadas,
                    cantidades_observadas_por_talla=observadas,
                    cantidades_excedentes_por_talla=excedente,
                    observaciones_por_talla=observaciones_talla,
                    observacion=observacion,
                    fecha_recepcion=fecha,
                    clave_idempotencia=clave,
                    solicitud_hash=hash_solicitud,
                    recibido_por=usuario_id,
                    corregida_de_id=original.id,
                    motivo_correccion=datos["motivo"].strip(),
                )
            )
            _, entregado, recibido, _, _, _, _ = self._totales(asignacion.id)
            completo = all(
                entregado[talla] == asignacion.cantidades_por_talla.get(talla, 0)
                and recibido[talla] == asignacion.cantidades_por_talla.get(talla, 0)
                for talla in TALLAS
            )
            asignacion.estado = "RECIBIDA" if completo else ("RECIBIDA_PARCIAL" if any(recibido.values()) else "EN_TRANSITO")
            asignacion.version += 1
            snapshot = self._snapshot_recepcion(reemplazo)
            self.repo.guardar(
                HistorialRecepcionTaller(
                    asignacion_id=asignacion.id,
                    recepcion_id=reemplazo.id,
                    accion="RECEPCION_CORREGIDA",
                    valores_anteriores=previo,
                    valores_nuevos={**snapshot, "estadoAsignacion": asignacion.estado},
                    actor_id=usuario_id,
                    motivo=datos["motivo"].strip(),
                )
            )
            self.repo.confirmar()
            return self._respuesta("Recepción corregida mediante registro auditado.", {**snapshot, "estadoAsignacion": asignacion.estado, "duplicado": False})
        except Exception:
            self.repo.deshacer()
            raise

    def cerrar(self, asignacion_id: int, datos: dict, usuario_id: int):
        self._autorizar(usuario_id, "CERRAR_RECEPCION_TALLER")
        asignacion = self.repo.asignacion(asignacion_id)
        if asignacion is None:
            raise self._error("ASSIGNMENT_NOT_FOUND", "La asignación de taller no existe.", 404)
        existente = self.repo.cierre(asignacion_id)
        if existente is not None:
            return self._respuesta("La recepción de la asignación ya estaba cerrada.", self._serializar_cierre(existente, asignacion, duplicado=True))
        if asignacion.estado == "CANCELADA":
            raise self._error("INVALID_ASSIGNMENT_STATE", "No se puede cerrar una asignación cancelada.", 409)
        programado, entregado, recibido, observado, excedente, pendiente_entrega, pendiente = self._totales(asignacion_id)
        if not any(entregado.values()):
            raise self._error("NO_PHYSICAL_DELIVERY", "No se puede cerrar el retorno sin una entrega física registrada.", 409)
        tipo = datos["estado_cierre"]
        motivo = (datos.get("motivo") or "").strip() or None
        completo = all(
            entregado[talla] == programado[talla] and recibido[talla] == programado[talla]
            for talla in TALLAS
        )
        if tipo == "COMPLETA" and not completo:
            raise self._error("RECEIPT_PENDING", "No se puede cerrar como completo; aún hay unidades sin entregar o recibir por talla.", 409)
        if tipo == "CON_DIFERENCIA":
            if completo:
                raise self._error("NO_RECEIPT_DIFFERENCE", "No hay faltantes para cerrar con diferencia.", 409)
            if not motivo:
                raise self._error("REASON_REQUIRED", "El cierre con diferencia requiere un motivo.", 422)
            self._autorizar(usuario_id, "CERRAR_RECEPCION_CON_DIFERENCIA")
        cierre = CierreRecepcionTaller(
            asignacion_id=asignacion_id,
            estado=tipo,
            pendiente_por_talla=pendiente,
            diferencia_por_talla=(
                {talla: max(programado[talla] - recibido[talla], 0) for talla in TALLAS}
                if tipo == "CON_DIFERENCIA"
                else {talla: 0 for talla in TALLAS}
            ),
            motivo=motivo,
            cerrado_por=usuario_id,
        )
        previo_estado = asignacion.estado
        try:
            cierre = self.repo.guardar(cierre)
            asignacion.estado = "RECIBIDA" if tipo == "COMPLETA" else "DIFERENCIA"
            asignacion.version += 1
            snapshot = self._serializar_cierre(cierre, asignacion)
            self.repo.guardar(
                HistorialRecepcionTaller(
                    asignacion_id=asignacion.id,
                    accion="RECEPCION_CERRADA",
                    valores_anteriores={"estadoAsignacion": previo_estado},
                    valores_nuevos=snapshot,
                    actor_id=usuario_id,
                    motivo=motivo,
                )
            )
            self.repo.confirmar()
            return self._respuesta("Recepción de taller cerrada correctamente.", {**snapshot, "duplicado": False})
        except IntegrityError as exc:
            self.repo.deshacer()
            repetido = self.repo.cierre(asignacion_id)
            if repetido:
                return self._respuesta("La recepción de la asignación ya estaba cerrada.", self._serializar_cierre(repetido, asignacion, duplicado=True))
            raise self._error("INVALID_ASSIGNMENT_STATE", "No se pudo cerrar la recepción.", 409) from exc
        except Exception:
            self.repo.deshacer()
            raise

    def _serializar_cierre(self, cierre: CierreRecepcionTaller, asignacion: AsignacionTaller, duplicado=False):
        return {
            "asignacionTallerId": asignacion.id,
            "ordenId": asignacion.orden_codigo_snapshot,
            "estado": asignacion.estado,
            "estadoCierre": cierre.estado,
            "pendientePorTalla": cierre.pendiente_por_talla,
            "diferenciaPorTalla": cierre.diferencia_por_talla,
            "motivo": cierre.motivo,
            "cerradoPor": cierre.cerrado_por,
            "cerradoEn": self._fecha_iso(cierre.cerrado_en),
            "duplicado": duplicado,
        }
