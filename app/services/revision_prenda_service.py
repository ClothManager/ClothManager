import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.core.permisos import validar_permiso
from app.domain.revision_prenda import (
    CasoRevisionDetalleTalla,
    CasoRevisionPrenda,
    EventoRevisionPrenda,
)
from app.repositories.revision_prenda_repository import RevisionPrendaRepository


TALLAS = ("S", "M", "L", "XL", "XXL")
ESTADOS_CANTIDAD = (
    "EN_REVISION",
    "EN_ARREGLO",
    "PENDIENTE_VERIFICACION",
    "REPARADA_LIBERADA",
    "DANADA",
)
ATRIBUTO_ESTADO = {
    "EN_REVISION": "cantidad_en_revision",
    "EN_ARREGLO": "cantidad_en_arreglo",
    "PENDIENTE_VERIFICACION": "cantidad_pendiente_verificacion",
    "REPARADA_LIBERADA": "cantidad_reparada_liberada",
    "DANADA": "cantidad_danada",
}


class RevisionPrendaService:
    MODULO = "MOD-03"
    RECURSO = "REVISION_PRENDAS"

    def __init__(self, repo: RevisionPrendaRepository):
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
        if usuario.area != "PRODUCCION" and not self.repo.tiene_rol_calidad(usuario_id):
            raise self._error(
                "FORBIDDEN",
                "La acción requiere permiso de Producción o del rol de Calidad.",
                403,
            )

    @classmethod
    def _cantidades(cls, valores: dict, permitir_cero: bool = False) -> dict[str, int]:
        if not isinstance(valores, dict):
            raise cls._error("INVALID_QUANTITY", "Las cantidades deben enviarse por talla.", 422)
        resultado = {talla: 0 for talla in TALLAS}
        usadas: set[str] = set()
        for talla, cantidad in valores.items():
            codigo = talla.strip().upper() if isinstance(talla, str) else ""
            if codigo not in TALLAS or codigo in usadas:
                raise cls._error("INVALID_SIZE", "Solo se permiten tallas S, M, L, XL y XXL.", 422)
            if isinstance(cantidad, bool) or not isinstance(cantidad, int) or cantidad < 0:
                raise cls._error("INVALID_QUANTITY", "Las cantidades deben ser enteros no negativos.", 422)
            resultado[codigo] = cantidad
            usadas.add(codigo)
        if not permitir_cero and not any(resultado.values()):
            raise cls._error("INVALID_QUANTITY", "Debe reportarse al menos una unidad.", 422)
        return resultado

    @staticmethod
    def _total(cantidades: dict[str, int]) -> int:
        return sum(cantidades.values())

    @staticmethod
    def _hash(datos: dict) -> str:
        texto = json.dumps(datos, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(texto.encode("utf-8")).hexdigest()

    @staticmethod
    def _fecha(fecha: datetime | None):
        if fecha is None:
            return None
        if fecha.tzinfo is None:
            fecha = fecha.replace(tzinfo=timezone.utc)
        return fecha.isoformat()

    @staticmethod
    def _respuesta(mensaje: str, data):
        return {"success": True, "message": mensaje, "data": data, "trace_id": str(uuid4())}

    @staticmethod
    def _cantidades_vacias():
        return {talla: 0 for talla in TALLAS}

    @classmethod
    def _sumar(cls, destino: dict[str, int], origen: dict | None):
        for talla in TALLAS:
            destino[talla] += int((origen or {}).get(talla, 0))

    @classmethod
    def _detalle_por_talla(cls, detalle: list[CasoRevisionDetalleTalla]):
        salida = {}
        for fila in detalle:
            salida[fila.talla] = {
                "enRevision": fila.cantidad_en_revision,
                "enArreglo": fila.cantidad_en_arreglo,
                "pendienteVerificacion": fila.cantidad_pendiente_verificacion,
                "reparadaLiberada": fila.cantidad_reparada_liberada,
                "danada": fila.cantidad_danada,
            }
        for talla in TALLAS:
            salida.setdefault(
                talla,
                {
                    "enRevision": 0,
                    "enArreglo": 0,
                    "pendienteVerificacion": 0,
                    "reparadaLiberada": 0,
                    "danada": 0,
                },
            )
        return salida

    @staticmethod
    def _estado_caso(filas: list[CasoRevisionDetalleTalla]) -> str:
        en_proceso = sum(
            fila.cantidad_en_revision
            + fila.cantidad_en_arreglo
            + fila.cantidad_pendiente_verificacion
            for fila in filas
        )
        reparadas = sum(fila.cantidad_reparada_liberada for fila in filas)
        danadas = sum(fila.cantidad_danada for fila in filas)
        if en_proceso:
            return "EN_REVISION" if not reparadas and not danadas else "EN_PROCESO"
        if danadas and reparadas:
            return "RESUELTO_PARCIAL"
        if danadas:
            return "RESUELTO_CON_DANO"
        return "RESUELTO"

    def _evento_dict(self, evento: EventoRevisionPrenda):
        return {
            "eventoId": evento.id,
            "accion": evento.accion,
            "estadoOrigen": evento.estado_origen,
            "estadoDestino": evento.estado_destino,
            "cantidadesPorTalla": evento.cantidades_por_talla,
            "cantidadTotal": evento.cantidad_total,
            "resultado": evento.resultado,
            "motivo": evento.motivo,
            "evidencia": evento.evidencia,
            "actorId": evento.actor_id,
            "responsableId": evento.responsable_id,
            "fechaHora": self._fecha(evento.fecha_hora),
            "claveIdempotencia": evento.clave_idempotencia,
            "correccionDeId": evento.correccion_de_id,
        }

    def _caso_dict(self, caso: CasoRevisionPrenda):
        filas = self.repo.detalles(caso.id)
        totales = {estado: self._cantidades_vacias() for estado in ESTADOS_CANTIDAD}
        for fila in filas:
            for estado, atributo in ATRIBUTO_ESTADO.items():
                totales[estado][fila.talla] = getattr(fila, atributo)
        return {
            "id": caso.id,
            "casoRevisionId": caso.codigo,
            "ordenId": caso.orden_codigo_snapshot,
            "tipoOrigen": caso.tipo_origen,
            "loteOrigenId": caso.lote_origen_id,
            "asignacionTallerId": caso.asignacion_taller_id,
            "loteFusionadoId": caso.lote_fusionado_id,
            "recepcionOrigenId": caso.recepcion_origen_id,
            "etapaOrigen": caso.etapa_origen,
            "referenciaId": caso.referencia_id,
            "referencia": caso.referencia_snapshot,
            "colorId": caso.color_id,
            "color": caso.color_snapshot,
            "estado": self._estado_caso(filas),
            "motivoCodigo": caso.motivo_codigo,
            "descripcion": caso.descripcion,
            "evidencia": caso.evidencia,
            "reportadoPor": caso.reportado_por,
            "reportadoEn": self._fecha(caso.reportado_en),
            "cantidadesPorTalla": self._detalle_por_talla(filas),
            "totalesPorEstado": totales,
            "totalEnRevision": self._total(totales["EN_REVISION"]),
            "totalEnArreglo": self._total(totales["EN_ARREGLO"]),
            "totalPendienteVerificacion": self._total(totales["PENDIENTE_VERIFICACION"]),
            "totalReparadaLiberada": self._total(totales["REPARADA_LIBERADA"]),
            "totalDanada": self._total(totales["DANADA"]),
            "historial": [self._evento_dict(evento) for evento in self.repo.eventos(caso.id)],
        }

    def _orden(self, orden_id: str):
        orden = self.repo.orden(orden_id)
        if orden is None:
            raise self._error("ORDER_NOT_FOUND", "La orden de producción no existe.", 404)
        return orden

    def consultar(self, orden_id: str, usuario_id: int):
        self._autorizar(usuario_id, "CONSULTAR_REVISION_PRENDA")
        orden = self._orden(orden_id)
        casos = self.repo.casos_orden(orden.id)
        resumen = {estado: self._cantidades_vacias() for estado in ESTADOS_CANTIDAD}
        for caso in casos:
            for fila in self.repo.detalles(caso.id):
                for estado, atributo in ATRIBUTO_ESTADO.items():
                    resumen[estado][fila.talla] += getattr(fila, atributo)
        return self._respuesta(
            "Revisiones de prendas consultadas correctamente.",
            {
                "ordenId": orden.codigo,
                "casos": [self._caso_dict(caso) for caso in casos],
                "resumenPorTalla": {
                    talla: {
                        "enRevision": resumen["EN_REVISION"][talla],
                        "enArreglo": resumen["EN_ARREGLO"][talla],
                        "pendienteVerificacion": resumen["PENDIENTE_VERIFICACION"][talla],
                        "reparadaLiberada": resumen["REPARADA_LIBERADA"][talla],
                        "danada": resumen["DANADA"][talla],
                    }
                    for talla in TALLAS
                },
                "totalCasos": len(casos),
                "totalEnRevision": self._total(resumen["EN_REVISION"]),
                "totalEnArreglo": self._total(resumen["EN_ARREGLO"]),
                "totalPendienteVerificacion": self._total(resumen["PENDIENTE_VERIFICACION"]),
                "totalReparadaLiberada": self._total(resumen["REPARADA_LIBERADA"]),
                "totalDanada": self._total(resumen["DANADA"]),
            },
        )

    def _origen(self, orden, datos: dict):
        tipo = datos["tipo_origen"]
        lote_id = datos["lote_origen_id"].strip()
        recepcion_id = datos.get("recepcion_origen_id")
        if tipo == "TALLER":
            try:
                asignacion_id = int(lote_id)
            except ValueError as exc:
                raise self._error(
                    "ORIGIN_NOT_FOUND",
                    "Para origen TALLER, loteOrigenId debe ser el id numérico de la asignación de taller.",
                    404,
                ) from exc
            asignacion = self.repo.asignacion(asignacion_id)
            if asignacion is None or asignacion.orden_trazo_id != orden.id:
                raise self._error("ORIGIN_NOT_FOUND", "La asignación de taller no pertenece a esta orden.", 404)
            if asignacion.estado not in {"RECIBIDA", "RECIBIDA_PARCIAL", "DIFERENCIA"}:
                raise self._error("ORIGIN_NOT_RECEIVED", "La asignación aún no tiene prendas recibidas.", 409)
            recepciones = self.repo.recepciones(asignacion.id, recepcion_id)
            if recepcion_id is not None and not recepciones:
                raise self._error("ORIGIN_NOT_FOUND", "La recepción no existe o no pertenece a la asignación.", 404)
            elegible = self._cantidades_vacias()
            for recepcion in recepciones:
                self._sumar(elegible, recepcion.cantidades_recibidas_por_talla)
            casos = self.repo.casos_origen_taller(asignacion.id, recepcion_id)
            for caso in casos:
                for fila in self.repo.detalles(caso.id):
                    cantidad_caso = sum(getattr(fila, atributo) for atributo in ATRIBUTO_ESTADO.values())
                    elegible[fila.talla] -= cantidad_caso
            origen = {
                "tipo_origen": tipo,
                "asignacion_taller_id": asignacion.id,
                "lote_fusionado_id": None,
                "recepcion_origen_id": recepcion_id,
                "lote_origen_id": lote_id,
                "etapa_origen": asignacion.etapa,
            }
        else:
            try:
                lote_fusionado_id = int(lote_id)
            except ValueError as exc:
                raise self._error(
                    "ORIGIN_NOT_FOUND", "Para origen PRODUCCION, loteOrigenId debe ser el id numérico del lote fusionado.", 404
                ) from exc
            lote = self.repo.lote_fusionado(lote_fusionado_id)
            if lote is None or lote.orden_trazo_id != orden.id:
                raise self._error("ORIGIN_NOT_FOUND", "El lote de producción no pertenece a esta orden.", 404)
            if lote.estado != "CERRADO":
                raise self._error("ORIGIN_NOT_RECEIVED", "El lote de producción debe estar cerrado.", 409)
            elegible = self._cantidades_vacias()
            for sesion in self.repo.sesiones_fusionado(lote.id):
                self._sumar(elegible, sesion.cantidades_procesadas_por_talla)
                self._sumar(elegible, sesion.cantidades_observadas_por_talla)
            for caso in self.repo.casos_lote_fusionado(lote.id):
                for fila in self.repo.detalles(caso.id):
                    elegible[fila.talla] -= sum(getattr(fila, atributo) for atributo in ATRIBUTO_ESTADO.values())
            origen = {
                "tipo_origen": tipo,
                "asignacion_taller_id": None,
                "lote_fusionado_id": lote.id,
                "recepcion_origen_id": None,
                "lote_origen_id": lote_id,
                "etapa_origen": "FUSIONADO",
            }
        if any(cantidad < 0 for cantidad in elegible.values()):
            raise self._error("ELIGIBLE_QUANTITY_EXCEEDED", "El saldo elegible del origen es inconsistente.", 409)
        return origen, elegible

    def enviar_revision(self, orden_id: str, datos: dict, usuario_id: int):
        self._autorizar(usuario_id, "ENVIAR_REVISION_PRENDA")
        orden = self._orden(orden_id)
        cantidades = self._cantidades(datos["cantidades_por_talla"])
        clave = datos["clave_idempotencia"].strip()
        motivo = datos["descripcion"].strip()
        solicitud = {
            "ordenId": orden.codigo,
            "tipoOrigen": datos["tipo_origen"],
            "loteOrigenId": datos["lote_origen_id"].strip(),
            "recepcionOrigenId": datos.get("recepcion_origen_id"),
            "motivoCodigo": datos["motivo_codigo"].strip().upper(),
            "descripcion": motivo,
            "cantidadesPorTalla": cantidades,
            "evidencia": datos.get("evidencia"),
        }
        hash_solicitud = self._hash(solicitud)
        existente = self.repo.evento_por_clave(clave)
        if existente:
            if existente.solicitud_hash != hash_solicitud:
                raise self._error("DUPLICATE_REVIEW_EVENT", "La clave ya se usó con otros datos.", 409)
            caso_existente = self.repo.caso(existente.caso_revision_id)
            return self._respuesta(
                "La solicitud de revisión ya había sido registrada.",
                {**self._caso_dict(caso_existente), "duplicado": True},
            )
        referencia = self.repo.referencia(orden.referencia_id)
        color = self.repo.color(orden.color_id)
        if referencia is None or color is None:
            raise self._error("ORIGIN_NOT_FOUND", "La referencia o color de la orden no existe.", 404)
        origen, elegible = self._origen(orden, datos)
        if any(cantidades[talla] > elegible[talla] for talla in TALLAS):
            raise self._error(
                "ELIGIBLE_QUANTITY_EXCEEDED",
                "La cantidad supera las unidades recibidas y aún elegibles en una o más tallas.",
                409,
            )
        try:
            caso = self.repo.guardar(
                CasoRevisionPrenda(
                    codigo=f"REV-{uuid4().hex[:10].upper()}",
                    orden_trazo_id=orden.id,
                    orden_codigo_snapshot=orden.codigo,
                    asignacion_taller_id=origen["asignacion_taller_id"],
                    lote_fusionado_id=origen["lote_fusionado_id"],
                    recepcion_origen_id=origen["recepcion_origen_id"],
                    tipo_origen=origen["tipo_origen"],
                    lote_origen_id=origen["lote_origen_id"],
                    etapa_origen=origen["etapa_origen"],
                    referencia_id=referencia.id,
                    referencia_snapshot={
                        "id": referencia.id,
                        "codigo": referencia.codigo,
                        "nombre": referencia.nombre_referencia,
                    },
                    color_id=color.id,
                    color_snapshot={
                        "id": color.id,
                        "codigo": color.codigo,
                        "nombre": color.nombre,
                    },
                    motivo_codigo=solicitud["motivoCodigo"],
                    descripcion=motivo,
                    evidencia=datos.get("evidencia"),
                    estado="EN_REVISION",
                    reportado_por=usuario_id,
                )
            )
            for talla in TALLAS:
                self.repo.guardar(
                    CasoRevisionDetalleTalla(
                        caso_revision_id=caso.id,
                        talla=talla,
                        cantidad_en_revision=cantidades[talla],
                    )
                )
            evento = self.repo.guardar(
                EventoRevisionPrenda(
                    caso_revision_id=caso.id,
                    accion="ENVIAR_REVISION",
                    estado_origen=None,
                    estado_destino="EN_REVISION",
                    cantidades_por_talla=cantidades,
                    cantidad_total=self._total(cantidades),
                    resultado="EN_REVISION",
                    motivo=motivo,
                    evidencia=datos.get("evidencia"),
                    actor_id=usuario_id,
                    responsable_id=usuario_id,
                    clave_idempotencia=clave,
                    solicitud_hash=hash_solicitud,
                )
            )
            self.repo.confirmar()
            return self._respuesta(
                "Prendas enviadas a revisión correctamente.",
                {**self._caso_dict(caso), "eventoId": evento.id, "duplicado": False},
            )
        except IntegrityError as exc:
            self.repo.deshacer()
            repetido = self.repo.evento_por_clave(clave)
            if repetido and repetido.solicitud_hash == hash_solicitud:
                caso_repetido = self.repo.caso(repetido.caso_revision_id)
                return self._respuesta(
                    "La solicitud de revisión ya había sido registrada.",
                    {**self._caso_dict(caso_repetido), "duplicado": True},
                )
            raise self._error("ELIGIBLE_QUANTITY_EXCEEDED", "El saldo cambió durante la operación; consulta de nuevo e intenta otra vez.", 409) from exc
        except Exception:
            self.repo.deshacer()
            raise

    def registrar_accion(self, caso_id: int, datos: dict, usuario_id: int):
        accion = datos["accion"]
        permisos = {
            "ASIGNAR_ARREGLO": "ASIGNAR_ARREGLO_PRENDA",
            "REGISTRAR_ARREGLO": "REGISTRAR_ARREGLO_PRENDA",
            "VERIFICAR_ARREGLO": "VERIFICAR_ARREGLO_PRENDA",
            "DECLARAR_DANADAS": "DECLARAR_PRENDAS_DANADAS",
        }
        if accion not in permisos:
            raise self._error("INVALID_REVIEW_TRANSITION", "La acción de revisión no está permitida.", 422)
        self._autorizar(usuario_id, permisos[accion])
        caso = self.repo.caso(caso_id, con_bloqueo=True)
        if caso is None:
            raise self._error("REVIEW_CASE_NOT_FOUND", "El caso de revisión no existe.", 404)
        cantidades = self._cantidades(datos["cantidades_por_talla"])
        clave = datos["clave_idempotencia"].strip()
        motivo = datos["motivo"].strip()
        resultado = datos.get("resultado")
        estado_origen = datos.get("estado_origen")
        if accion == "ASIGNAR_ARREGLO":
            origen, destino = "EN_REVISION", "EN_ARREGLO"
        elif accion == "REGISTRAR_ARREGLO":
            origen, destino = "EN_ARREGLO", "PENDIENTE_VERIFICACION"
        elif accion == "VERIFICAR_ARREGLO":
            origen = "PENDIENTE_VERIFICACION"
            if resultado == "REPARADA_LIBERADA":
                self._autorizar(usuario_id, "LIBERAR_PRENDAS_REPARADAS")
                destino = "REPARADA_LIBERADA"
            elif resultado == "CONTINUA_EN_REVISION":
                destino = "EN_REVISION"
            else:
                raise self._error("VERIFICATION_REQUIRED", "La verificación debe indicar REPARADA_LIBERADA o CONTINUA_EN_REVISION.", 422)
        else:
            if estado_origen not in {"EN_REVISION", "EN_ARREGLO", "PENDIENTE_VERIFICACION"}:
                raise self._error("INVALID_REVIEW_TRANSITION", "Indica el estado actual de las unidades que serán declaradas dañadas.", 422)
            origen, destino = estado_origen, "DANADA"
        if accion == "DECLARAR_DANADAS" and len(motivo) < 5:
            raise self._error("REASON_REQUIRED", "Declarar unidades dañadas requiere indicar la causa.", 422)
        responsable_id = datos.get("responsable_id")
        if accion in {"ASIGNAR_ARREGLO", "REGISTRAR_ARREGLO"} and responsable_id is None:
            raise self._error("RESPONSIBLE_REQUIRED", "Esta acción requiere indicar al responsable.", 422)
        if responsable_id is not None:
            responsable = self.repo.usuario(responsable_id)
            if responsable is None or responsable.estado != "ACTIVO":
                raise self._error("RESPONSIBLE_NOT_FOUND", "El responsable no existe o está inactivo.", 404)
        solicitud = {
            "casoRevisionId": caso_id,
            "accion": accion,
            "estadoOrigen": origen,
            "estadoDestino": destino,
            "cantidadesPorTalla": cantidades,
            "resultado": resultado,
            "motivo": motivo,
            "responsableId": responsable_id,
            "evidencia": datos.get("evidencia"),
        }
        hash_solicitud = self._hash(solicitud)
        previo_idempotencia = self.repo.evento_por_clave(clave)
        if previo_idempotencia:
            if previo_idempotencia.solicitud_hash != hash_solicitud:
                raise self._error("DUPLICATE_REVIEW_EVENT", "La clave ya se usó con otros datos.", 409)
            return self._respuesta(
                "La acción ya había sido registrada.",
                {**self._caso_dict(caso), "eventoId": previo_idempotencia.id, "duplicado": True},
            )
        filas = {fila.talla: fila for fila in self.repo.detalles(caso_id)}
        atributo_origen = ATRIBUTO_ESTADO[origen]
        atributo_destino = ATRIBUTO_ESTADO[destino]
        for talla, cantidad in cantidades.items():
            if cantidad > getattr(filas[talla], atributo_origen):
                codigo = "VERIFICATION_REQUIRED" if accion == "VERIFICAR_ARREGLO" else "INVALID_REVIEW_TRANSITION"
                raise self._error(codigo, f"No hay suficientes unidades {talla} en estado {origen}.", 409)
        try:
            for talla, cantidad in cantidades.items():
                setattr(filas[talla], atributo_origen, getattr(filas[talla], atributo_origen) - cantidad)
                setattr(filas[talla], atributo_destino, getattr(filas[talla], atributo_destino) + cantidad)
            caso.estado = self._estado_caso(list(filas.values()))
            evento = self.repo.guardar(
                EventoRevisionPrenda(
                    caso_revision_id=caso_id,
                    accion=accion,
                    estado_origen=origen,
                    estado_destino=destino,
                    cantidades_por_talla=cantidades,
                    cantidad_total=self._total(cantidades),
                    resultado=resultado,
                    motivo=motivo,
                    evidencia=datos.get("evidencia"),
                    actor_id=usuario_id,
                    responsable_id=responsable_id,
                    clave_idempotencia=clave,
                    solicitud_hash=hash_solicitud,
                )
            )
            self.repo.confirmar()
            return self._respuesta(
                "Acción de revisión registrada correctamente.",
                {**self._caso_dict(caso), "eventoId": evento.id, "duplicado": False},
            )
        except IntegrityError as exc:
            self.repo.deshacer()
            repetido = self.repo.evento_por_clave(clave)
            if repetido and repetido.solicitud_hash == hash_solicitud:
                return self._respuesta("La acción ya había sido registrada.", {**self._caso_dict(caso), "duplicado": True})
            raise self._error("INVALID_REVIEW_TRANSITION", "El estado o saldo cambió durante la operación; consulta el caso de nuevo.", 409) from exc
        except Exception:
            self.repo.deshacer()
            raise

    def corregir(self, caso_id: int, datos: dict, usuario_id: int):
        self._autorizar(usuario_id, "CORREGIR_DECISION_REVISION")
        caso = self.repo.caso(caso_id, con_bloqueo=True)
        if caso is None:
            raise self._error("REVIEW_CASE_NOT_FOUND", "El caso de revisión no existe.", 404)
        original = self.repo.evento(datos["evento_id"])
        if original is None or original.caso_revision_id != caso_id:
            raise self._error("REVIEW_EVENT_NOT_FOUND", "El evento no pertenece al caso de revisión.", 404)
        if original.estado_origen is None or original.estado_destino is None:
            raise self._error("INVALID_REVIEW_TRANSITION", "El evento inicial no se puede compensar; conserva el caso y registra una decisión de disposición.", 409)
        clave = datos["clave_idempotencia"].strip()
        motivo = datos["motivo"].strip()
        solicitud = {"casoRevisionId": caso_id, "eventoId": original.id, "motivo": motivo}
        hash_solicitud = self._hash(solicitud)
        existente = self.repo.evento_por_clave(clave)
        if existente:
            if existente.solicitud_hash != hash_solicitud:
                raise self._error("DUPLICATE_REVIEW_EVENT", "La clave ya se usó con otros datos.", 409)
            return self._respuesta("La corrección ya había sido registrada.", {**self._caso_dict(caso), "eventoId": existente.id, "duplicado": True})
        if self.repo.correccion_existente(original.id):
            raise self._error("DUPLICATE_REVIEW_EVENT", "La decisión ya tiene una corrección compensatoria.", 409)
        filas = {fila.talla: fila for fila in self.repo.detalles(caso_id)}
        estado_actual, estado_restaurado = original.estado_destino, original.estado_origen
        cantidades = original.cantidades_por_talla
        attr_actual, attr_restaurado = ATRIBUTO_ESTADO[estado_actual], ATRIBUTO_ESTADO[estado_restaurado]
        normalizadas = self._cantidades(cantidades)
        for talla, cantidad in normalizadas.items():
            if cantidad > getattr(filas[talla], attr_actual):
                raise self._error("INVALID_REVIEW_TRANSITION", "No se puede compensar el evento porque unidades posteriores ya avanzaron de estado.", 409)
        try:
            for talla, cantidad in normalizadas.items():
                setattr(filas[talla], attr_actual, getattr(filas[talla], attr_actual) - cantidad)
                setattr(filas[talla], attr_restaurado, getattr(filas[talla], attr_restaurado) + cantidad)
            caso.estado = self._estado_caso(list(filas.values()))
            compensacion = self.repo.guardar(
                EventoRevisionPrenda(
                    caso_revision_id=caso_id,
                    accion="CORRECCION_COMPENSATORIA",
                    estado_origen=estado_actual,
                    estado_destino=estado_restaurado,
                    cantidades_por_talla=normalizadas,
                    cantidad_total=self._total(normalizadas),
                    resultado="CORREGIDO",
                    motivo=motivo,
                    actor_id=usuario_id,
                    responsable_id=usuario_id,
                    clave_idempotencia=clave,
                    solicitud_hash=hash_solicitud,
                    correccion_de_id=original.id,
                )
            )
            self.repo.confirmar()
            return self._respuesta("Decisión corregida mediante evento compensatorio.", {**self._caso_dict(caso), "eventoId": compensacion.id, "duplicado": False})
        except IntegrityError as exc:
            self.repo.deshacer()
            raise self._error("DUPLICATE_REVIEW_EVENT", "No se pudo guardar la corrección compensatoria.", 409) from exc
        except Exception:
            self.repo.deshacer()
            raise
