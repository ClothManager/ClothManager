import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.core.permisos import validar_permiso
from app.domain.modificacion_preventa import (
    CancelacionExcepcionalPedidoMayorista,
    DetalleSolicitudModificacionPreventa,
    SolicitudModificacionPreventa,
    VersionDemandaPreventa,
)
from app.repositories.modificacion_preventa_repository import ModificacionPreventaRepository


TALLAS = ("S", "M", "L", "XL", "XXL")
ZONA_COLOMBIA = timezone(timedelta(hours=-5))


class ModificacionPreventaService:
    MODULO = "MOD-06"
    RECURSO = "MODIFICACIONES_PREVENTA"

    def __init__(self, repo: ModificacionPreventaRepository):
        self.repo = repo

    @staticmethod
    def _error(codigo: str, mensaje: str, http: int):
        return HTTPException(status_code=http, detail={"codigo": codigo, "message": mensaje, "detalle": []})

    def _permiso(self, usuario_id: int, accion: str):
        if not self.repo.es_administrador(usuario_id):
            validar_permiso(self.repo.db, usuario_id, self.MODULO, self.RECURSO, accion)

    @staticmethod
    def _total(cantidades: dict) -> int:
        return sum(int(cantidades.get(talla, 0)) for talla in TALLAS)

    @staticmethod
    def _huella(pedido) -> str:
        datos = {
            "id": pedido.id,
            "estado": pedido.estado,
            "cliente": pedido.cliente_id,
            "moneda": pedido.moneda,
            "lineas": [
                {"id": l.id, "ref": l.referencia_id, "color": l.color_id,
                 "coleccion": l.coleccion_id, "modalidad": l.modalidad,
                 "tallas": l.cantidades_por_talla, "cantidad": l.cantidad_total,
                 "precio": str(l.precio_unitario), "descuento": str(l.descuento),
                 "total": str(l.total_linea), "moneda": l.moneda}
                for l in sorted(pedido.lineas, key=lambda x: x.id)
            ],
        }
        canonico = json.dumps(datos, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonico.encode("utf-8")).hexdigest()

    @staticmethod
    def _hash_solicitud(pedido_id: int, coleccion_id: int, datos: dict) -> str:
        canonico = json.dumps({"pedido": pedido_id, "coleccion": coleccion_id, **datos}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonico.encode("utf-8")).hexdigest()

    @staticmethod
    def _version_pedido(pedido_id: int, solicitudes: list) -> int:
        return 1 + sum(1 for s in solicitudes if s.pedido_id == pedido_id and s.estado == "APLICADA")

    @staticmethod
    def _esta_cerrada(coleccion) -> bool:
        hoy = datetime.now(ZONA_COLOMBIA).date()
        return coleccion.estado == "COMPLETADA" or hoy > coleccion.fecha_cierre_preventa

    def _validar_pedido_y_coleccion(self, pedido, coleccion_id: int):
        if pedido is None:
            raise self._error("ORDER_NOT_FOUND", "El pedido mayorista no existe.", 404)
        if pedido.estado != "CONFIRMADO":
            raise self._error("INVALID_ORDER_STATE", "Solo se permiten cambios excepcionales en pedidos confirmados.", 409)
        coleccion = self.repo.coleccion(coleccion_id)
        if coleccion is None:
            raise self._error("COLLECTION_NOT_FOUND", "La colección indicada no existe.", 404)
        if not self._esta_cerrada(coleccion):
            raise self._error("PREORDER_STILL_OPEN", "La preventa de la colección todavía está abierta.", 409)
        return coleccion

    @staticmethod
    def _cantidades_actuales(pedido):
        return {
            str(l.id): {t: int(l.cantidades_por_talla.get(t, 0)) for t in TALLAS}
            for l in pedido.lineas if l.modalidad == "PREVENTA"
        }

    def solicitar(self, pedido_ref: str, datos: dict, usuario_id: int):
        self._permiso(usuario_id, "SOLICITAR")
        pedido = self.repo.obtener_pedido(pedido_ref)
        if pedido is None:
            raise self._error("ORDER_NOT_FOUND", "El pedido mayorista no existe.", 404)
        coleccion = self.repo.coleccion(datos["coleccion_id"])
        if coleccion is None:
            raise self._error("COLLECTION_NOT_FOUND", "La colección indicada no existe.", 404)
        cuerpo_hash = self._hash_solicitud(pedido.id, coleccion.id, datos)
        existente = self.repo.por_clave_solicitud(datos["clave_idempotencia"])
        if existente:
            if existente.hash_solicitud != cuerpo_hash:
                raise self._error("IDEMPOTENCY_CONFLICT", "La clave ya se utilizó con datos diferentes.", 409)
            return self._respuesta_solicitud(existente, "La solicitud ya había sido registrada.", duplicada=True)

        coleccion = self._validar_pedido_y_coleccion(pedido, coleccion.id)
        if self.repo.pedido_cancelado(pedido.id):
            raise self._error("ORDER_CANCELLED", "El pedido ya fue cancelado mediante una solicitud excepcional.", 409)

        lineas_pedido = {linea.id: linea for linea in pedido.lineas}
        cambios = datos.get("cambios", [])
        cancelar_pedido = bool(datos.get("cancelar_pedido", False))
        if cancelar_pedido and cambios:
            raise self._error("INVALID_CANCELLATION", "La cancelación completa no admite cambios por línea.", 422)
        if not cancelar_pedido and not cambios:
            raise self._error("EMPTY_MODIFICATION", "Incluye cambios por línea o marca cancelarPedido.", 422)
        if cancelar_pedido and any(
            linea.modalidad != "PREVENTA" or linea.coleccion_id != coleccion.id
            for linea in pedido.lineas
        ):
            raise self._error("INVALID_CANCELLATION", "La cancelación total exige que todas las líneas sean PREVENTA de la colección indicada.", 422)
        ids = [cambio["linea_pedido_id"] for cambio in cambios]
        if len(ids) != len(set(ids)):
            raise self._error("DUPLICATE_ORDER_LINE", "La solicitud repite una línea del pedido.", 422)
        detalles_preparados = []
        for cambio in cambios:
            linea = lineas_pedido.get(cambio["linea_pedido_id"])
            if linea is None:
                raise self._error("ORDER_LINE_NOT_FOUND", "Una de las líneas no pertenece al pedido indicado.", 404)
            if linea.modalidad != "PREVENTA" or linea.coleccion_id != coleccion.id:
                raise self._error("INVALID_PREORDER_LINE", "La línea debe ser de preventa y pertenecer a la colección indicada.", 422)
            if cambio["retirar"] and self._total(cambio["cantidades_solicitadas"]) != 0:
                raise self._error("INVALID_WITHDRAWAL", "Una línea retirada debe solicitar cero unidades en todas las tallas.", 422)
            detalles_preparados.append((linea, cambio))

        solicitudes = self.repo.solicitudes_pedido(pedido.id)
        version = self._version_pedido(pedido.id, solicitudes)
        try:
            solicitud = self.repo.agregar(SolicitudModificacionPreventa(
                codigo=f"TMP-{uuid4().hex[:24]}", pedido_id=pedido.id, coleccion_id=coleccion.id,
                solicitada_por=usuario_id, motivo=datos["motivo"],
                evidencia_cliente=datos["evidencia_cliente"], estado="SOLICITADA",
                version_pedido=version, huella_pedido=self._huella(pedido),
                clave_idempotencia=datos["clave_idempotencia"], hash_solicitud=cuerpo_hash,
                cancelar_pedido=cancelar_pedido,
            ))
            solicitud.codigo = f"MOD-{solicitud.id:06d}"
            for linea, cambio in detalles_preparados:
                antes = {t: int(linea.cantidades_por_talla.get(t, 0)) for t in TALLAS}
                despues = {t: int(cambio["cantidades_solicitadas"].get(t, 0)) for t in TALLAS}
                self.repo.agregar(DetalleSolicitudModificacionPreventa(
                    solicitud_id=solicitud.id, linea_pedido_id=linea.id,
                    referencia_id=linea.referencia_id, color_id=linea.color_id,
                    cantidades_antes=antes, cantidades_solicitadas=despues,
                    total_antes=self._total(antes), total_solicitado=self._total(despues),
                    retirar=cambio["retirar"],
                ))
            self.repo.registrar_historial(solicitud.id, "SOLICITADA", usuario_id,
                nuevo="SOLICITADA", motivo=datos["motivo"],
                datos={"versionPedido": version, "evidenciaCliente": datos["evidencia_cliente"], "cancelarPedido": cancelar_pedido})
            self.repo.guardar()
        except IntegrityError as exc:
            self.repo.deshacer()
            raise self._error("IDEMPOTENCY_CONFLICT", "La clave idempotente ya fue utilizada.", 409) from exc
        return self._respuesta_solicitud(solicitud, "Solicitud de modificación registrada correctamente.")

    def _demanda_actual(self, coleccion_id: int) -> tuple[dict, int]:
        agregada = {}
        total = 0
        for linea in self.repo.lineas_demanda(coleccion_id):
            llave = f"{linea.referencia_id}:{linea.color_id}"
            fila = agregada.setdefault(llave, {
                "referenciaId": linea.referencia_id,
                "colorId": linea.color_id,
                "referencia": linea.referencia_snapshot,
                "color": linea.color_snapshot,
                "cantidadesPorTalla": {t: 0 for t in TALLAS},
            })
            for talla in TALLAS:
                fila["cantidadesPorTalla"][talla] += int(linea.cantidades_por_talla.get(talla, 0))
                total += int(linea.cantidades_por_talla.get(talla, 0))
        return agregada, total

    def aprobar(self, solicitud_ref: str, datos: dict, aprobador_id: int):
        self._permiso(aprobador_id, "APROBAR")
        solicitud = self.repo.obtener_solicitud(solicitud_ref)
        if solicitud is None:
            raise self._error("MODIFICATION_NOT_FOUND", "La solicitud indicada no existe.", 404)
        if solicitud.estado == "APLICADA":
            if solicitud.clave_aprobacion != datos["clave_idempotencia"]:
                raise self._error("ALREADY_APPLIED", "La solicitud ya fue aplicada; no puede ejecutarse de nuevo con otra clave.", 409)
            return {"success": True, "message": "La aprobación ya había sido aplicada.", "data": solicitud.resultado, "trace_id": str(uuid4())}
        if solicitud.estado not in ("SOLICITADA", "PENDIENTE_APLICACION"):
            raise self._error("INVALID_MODIFICATION_STATE", "Solo se pueden aprobar solicitudes pendientes de decisión o aplicación.", 409)
        if (
            solicitud.solicitada_por == aprobador_id
            and not self.repo.es_administrador(aprobador_id)
        ):
            raise self._error("MAKER_CHECKER_VIOLATION", "El solicitante no puede aprobar su propia solicitud.", 403)
        if datos["version_pedido_consultada"] != solicitud.version_pedido:
            raise self._error("STALE_REQUEST_VERSION", "La versión indicada no coincide con la versión consultada al solicitar el cambio.", 409)

        resolucion = (datos.get("resolucion_impacto_produccion") or "").strip()
        if not resolucion:
            if solicitud.estado == "SOLICITADA":
                pedido = self.repo.obtener_pedido(str(solicitud.pedido_id))
                anterior = solicitud.estado
                solicitud.estado = "PENDIENTE_APLICACION"
                solicitud.decidida_por = aprobador_id
                solicitud.decidida_en = datetime.now(timezone.utc)
                solicitud.motivo_decision = datos["motivo_decision"]
                solicitud.resultado = {
                    "solicitudId": solicitud.codigo,
                    "estado": "PENDIENTE_APLICACION",
                    "pedidoId": pedido.codigo if pedido else None,
                    "versionPedidoAnterior": solicitud.version_pedido,
                    "versionPedidoActual": solicitud.version_pedido,
                    "pasoPendiente": "Verificar y documentar la revisión del impacto de producción.",
                    "pedidoModificado": False,
                    "demandaAplicada": False,
                }
                self.repo.registrar_historial(
                    solicitud.id, "PENDIENTE_APLICACION", aprobador_id,
                    anterior=anterior, nuevo="PENDIENTE_APLICACION",
                    motivo=datos["motivo_decision"],
                )
                self.repo.guardar()
            return {
                "success": True,
                "message": "La solicitud queda pendiente; el pedido y la demanda no fueron modificados.",
                "data": solicitud.resultado,
                "trace_id": str(uuid4()),
            }

        clave_usada = self.repo.por_clave_aprobacion(datos["clave_idempotencia"])
        if clave_usada and clave_usada.id != solicitud.id:
            raise self._error("IDEMPOTENCY_CONFLICT", "La clave de aprobación ya fue usada por otra solicitud.", 409)
        pedido = self.repo.obtener_pedido(str(solicitud.pedido_id))
        coleccion = self._validar_pedido_y_coleccion(pedido, solicitud.coleccion_id)
        solicitudes = self.repo.solicitudes_pedido(pedido.id)
        if self._version_pedido(pedido.id, solicitudes) != solicitud.version_pedido or self._huella(pedido) != solicitud.huella_pedido:
            raise self._error("ORDER_CHANGED_SINCE_REQUEST", "El pedido cambió desde que se creó la solicitud. Debe generarse una solicitud nueva.", 409)

        detalles = self.repo.detalles(solicitud.id)
        if solicitud.cancelar_pedido and self.repo.pedido_cancelado(pedido.id):
            raise self._error("ORDER_CANCELLED", "El pedido ya fue cancelado.", 409)
        lineas = {linea.id: linea for linea in pedido.lineas}
        for detalle in detalles:
            linea = lineas.get(detalle.linea_pedido_id)
            if linea is None or linea.referencia_id != detalle.referencia_id or linea.color_id != detalle.color_id:
                raise self._error("ORDER_LINE_CHANGED", "Una línea ya no coincide con la solicitud original.", 409)
            cantidades_actuales = {t: int(linea.cantidades_por_talla.get(t, 0)) for t in TALLAS}
            if cantidades_actuales != detalle.cantidades_antes:
                raise self._error("ORDER_LINE_CHANGED", "Las cantidades actuales ya no coinciden con la solicitud.", 409)

        demanda_antes, total_antes = self._demanda_actual(coleccion.id)
        version_previa = self.repo.version_demanda_actual(coleccion.id)
        lineas_retiradas = set()
        try:
            if version_previa is None:
                version_previa = self.repo.agregar(VersionDemandaPreventa(
                    coleccion_id=coleccion.id,
                    numero_version=1,
                    version_anterior_id=None,
                    solicitud_id=None,
                    cantidades_por_variante=demanda_antes,
                    total_unidades=total_antes,
                    creada_por=aprobador_id,
                ))
            if solicitud.cancelar_pedido:
                self.repo.agregar(CancelacionExcepcionalPedidoMayorista(
                    pedido_id=pedido.id,
                    solicitud_id=solicitud.id,
                    cancelada_por=aprobador_id,
                    motivo=datos["motivo_decision"],
                ))
            for detalle in detalles:
                linea = lineas[detalle.linea_pedido_id]
                if detalle.retirar:
                    lineas_retiradas.add(linea.id)
                    self.repo.db.delete(linea)
                    continue
                nuevas = {t: int(detalle.cantidades_solicitadas.get(t, 0)) for t in TALLAS}
                cantidad = self._total(nuevas)
                if cantidad <= 0:
                    raise self._error("INVALID_QUANTITY", "Una línea no puede quedar en cero; solicita su retiro.", 422)
                bruto = (Decimal(linea.precio_unitario) * cantidad).quantize(Decimal("0.01"))
                if bruto < Decimal(linea.descuento):
                    raise self._error("DISCOUNT_EXCEEDS_LINE", "El descuento histórico supera el valor de la línea modificada.", 409)
                linea.cantidades_por_talla = nuevas
                linea.cantidad_total = cantidad
                linea.total_linea = bruto - Decimal(linea.descuento)

            self.repo.db.flush()
            lineas_restantes = [linea for linea in pedido.lineas if linea.id not in lineas_retiradas]
            if not lineas_restantes and not solicitud.cancelar_pedido:
                raise self._error("EMPTY_ORDER", "No se puede dejar el pedido sin líneas; tramita la cancelación por el flujo habilitado.", 422)
            if not solicitud.cancelar_pedido:
                pedido.subtotal = sum(
                    (Decimal(linea.precio_unitario) * linea.cantidad_total for linea in lineas_restantes),
                    Decimal("0"),
                ).quantize(Decimal("0.01"))
                pedido.descuento_total = sum(
                    (Decimal(linea.descuento) for linea in lineas_restantes), Decimal("0")
                ).quantize(Decimal("0.01"))
                pedido.total = pedido.subtotal - pedido.descuento_total + Decimal(pedido.impuesto_total) + Decimal(pedido.flete)
            pedido.actualizado_en = datetime.now(timezone.utc)

            demanda_despues, total_despues = self._demanda_actual(coleccion.id)
            nueva_version = self.repo.agregar(VersionDemandaPreventa(
                coleccion_id=coleccion.id,
                numero_version=version_previa.numero_version + 1,
                version_anterior_id=version_previa.id,
                solicitud_id=solicitud.id,
                cantidades_por_variante=demanda_despues,
                total_unidades=total_despues,
                creada_por=aprobador_id,
            ))
            estado_anterior = solicitud.estado
            solicitud.estado = "APLICADA"
            solicitud.decidida_por = aprobador_id
            solicitud.decidida_en = datetime.now(timezone.utc)
            solicitud.motivo_decision = datos["motivo_decision"]
            solicitud.clave_aprobacion = datos["clave_idempotencia"]
            solicitud.resolucion_impacto_produccion = resolucion
            cambios = [
                {
                    "lineaPedidoId": detalle.linea_pedido_id,
                    "cantidadesAntes": detalle.cantidades_antes,
                    "cantidadesSolicitadas": detalle.cantidades_solicitadas,
                    "retirada": detalle.retirar,
                    "totalAntes": detalle.total_antes,
                    "totalSolicitado": detalle.total_solicitado,
                }
                for detalle in detalles
            ]
            solicitud.resultado = {
                "solicitudId": solicitud.codigo,
                "estado": "APLICADA",
                "pedidoId": pedido.codigo,
                "versionPedidoAnterior": solicitud.version_pedido,
                "versionPedidoActual": solicitud.version_pedido + 1,
                "versionDemandaAnterior": version_previa.numero_version,
                "versionDemandaActual": nueva_version.numero_version,
                "cantidadesPorTalla": cambios,
                "totalUnidades": total_despues,
                "totalDemandaAntes": total_antes,
                "resolucionImpactoProduccion": resolucion,
                "totalPedido": float(pedido.total),
                "pedidoCancelado": solicitud.cancelar_pedido,
            }
            self.repo.registrar_historial(
                solicitud.id, "APLICADA", aprobador_id,
                anterior=estado_anterior, nuevo="APLICADA",
                motivo=datos["motivo_decision"],
                datos={
                    "versionDemandaAnterior": version_previa.numero_version,
                    "versionDemandaActual": nueva_version.numero_version,
                    "resolucionImpactoProduccion": resolucion,
                },
            )
            self.repo.guardar()
        except HTTPException:
            self.repo.deshacer()
            raise
        except IntegrityError as exc:
            self.repo.deshacer()
            raise self._error("IDEMPOTENCY_CONFLICT", "La clave de aprobación ya fue utilizada.", 409) from exc
        except Exception:
            self.repo.deshacer()
            raise
        return {
            "success": True,
            "message": "Modificación excepcional aprobada y aplicada correctamente.",
            "data": solicitud.resultado,
            "trace_id": str(uuid4()),
        }

    def rechazar(self, solicitud_ref: str, motivo: str, responsable_id: int):
        self._permiso(responsable_id, "RECHAZAR")
        solicitud = self.repo.obtener_solicitud(solicitud_ref)
        if solicitud is None:
            raise self._error("MODIFICATION_NOT_FOUND", "La solicitud indicada no existe.", 404)
        if solicitud.estado == "RECHAZADA":
            return self._respuesta_solicitud(solicitud, "La solicitud ya había sido rechazada.", duplicada=True)
        if solicitud.estado not in ("SOLICITADA", "PENDIENTE_APLICACION"):
            raise self._error("INVALID_MODIFICATION_STATE", "Solo se pueden rechazar solicitudes pendientes de decisión o aplicación.", 409)
        if (
            solicitud.solicitada_por == responsable_id
            and not self.repo.es_administrador(responsable_id)
        ):
            raise self._error("MAKER_CHECKER_VIOLATION", "El solicitante no puede decidir su propia solicitud.", 403)
        anterior = solicitud.estado
        solicitud.estado = "RECHAZADA"
        solicitud.decidida_por = responsable_id
        solicitud.decidida_en = datetime.now(timezone.utc)
        solicitud.motivo_decision = motivo
        self.repo.registrar_historial(solicitud.id, "RECHAZADA", responsable_id,
            anterior=anterior, nuevo="RECHAZADA", motivo=motivo)
        self.repo.guardar()
        return self._respuesta_solicitud(solicitud, "Solicitud de modificación rechazada correctamente.")

    def listar(self, pedido_ref: str, usuario_id: int):
        self._permiso(usuario_id, "CONSULTAR")
        pedido = self.repo.obtener_pedido(pedido_ref)
        if pedido is None:
            raise self._error("ORDER_NOT_FOUND", "El pedido mayorista no existe.", 404)
        return {"success": True, "message": "Solicitudes de modificación consultadas correctamente.",
                "data": [self._representar(s, incluir_eventos=False) for s in self.repo.solicitudes_pedido(pedido.id)],
                "trace_id": str(uuid4())}

    def consultar(self, solicitud_ref: str, usuario_id: int):
        self._permiso(usuario_id, "CONSULTAR")
        solicitud = self.repo.obtener_solicitud(solicitud_ref)
        if solicitud is None:
            raise self._error("MODIFICATION_NOT_FOUND", "La solicitud indicada no existe.", 404)
        return self._respuesta_solicitud(solicitud, "Solicitud consultada correctamente.")

    def historial(self, solicitud_ref: str, usuario_id: int):
        self._permiso(usuario_id, "CONSULTAR")
        solicitud = self.repo.obtener_solicitud(solicitud_ref)
        if solicitud is None:
            raise self._error("MODIFICATION_NOT_FOUND", "La solicitud indicada no existe.", 404)
        eventos = []
        for e in self.repo.historial(solicitud.id):
            actor = self.repo.usuario(e.actor_id)
            eventos.append({"accion": e.accion, "estadoAnterior": e.estado_anterior,
                "estadoNuevo": e.estado_nuevo, "actorId": e.actor_id,
                "actor": actor.nombre_usuario if actor else "Sistema",
                "fechaHora": e.fecha_hora.isoformat(), "motivo": e.motivo,
                "datosCambio": e.datos_cambio})
        return {"success": True, "message": "Historial de modificación consultado correctamente.",
                "data": {"solicitudId": solicitud.codigo, "eventos": eventos}, "trace_id": str(uuid4())}

    def versiones_demanda(self, coleccion_id: int, usuario_id: int):
        self._permiso(usuario_id, "CONSULTAR")
        if self.repo.coleccion(coleccion_id) is None:
            raise self._error("COLLECTION_NOT_FOUND", "La colección indicada no existe.", 404)
        versiones = self.repo.versiones_demanda(coleccion_id)
        return {"success": True, "message": "Versiones de demanda consultadas correctamente.",
                "data": [{"id": v.id, "coleccionId": v.coleccion_id,
                    "numeroVersion": v.numero_version, "versionAnteriorId": v.version_anterior_id,
                    "solicitudId": v.solicitud_id, "cantidadesPorVariante": v.cantidades_por_variante,
                    "totalUnidades": v.total_unidades, "creadaPor": v.creada_por,
                    "creadaEn": v.creada_en.isoformat()} for v in versiones],
                "trace_id": str(uuid4())}

    def _representar(self, solicitud: SolicitudModificacionPreventa, incluir_eventos=True):
        pedido = self.repo.obtener_pedido(str(solicitud.pedido_id))
        coleccion = self.repo.coleccion(solicitud.coleccion_id)
        solicitante = self.repo.usuario(solicitud.solicitada_por)
        decisor = self.repo.usuario(solicitud.decidida_por) if solicitud.decidida_por else None
        data = {"solicitudId": solicitud.codigo, "pedidoId": pedido.codigo if pedido else None,
            "coleccionId": solicitud.coleccion_id, "coleccion": coleccion.nombre if coleccion else None,
            "estado": solicitud.estado, "versionPedido": solicitud.version_pedido,
            "motivo": solicitud.motivo, "evidenciaCliente": solicitud.evidencia_cliente,
            "solicitadaPor": solicitud.solicitada_por,
            "solicitante": solicitante.nombre_usuario if solicitante else None,
            "solicitadaEn": solicitud.solicitada_en.isoformat(),
            "decididaPor": solicitud.decidida_por,
            "decisor": decisor.nombre_usuario if decisor else None,
            "decididaEn": solicitud.decidida_en.isoformat() if solicitud.decidida_en else None,
            "motivoDecision": solicitud.motivo_decision,
            "resolucionImpactoProduccion": solicitud.resolucion_impacto_produccion,
            "cancelarPedido": solicitud.cancelar_pedido,
            "resultado": solicitud.resultado,
            "cambios": [{"lineaPedidoId": d.linea_pedido_id, "referenciaId": d.referencia_id,
                "colorId": d.color_id, "cantidadesAntes": d.cantidades_antes,
                "cantidadesSolicitadas": d.cantidades_solicitadas,
                "totalAntes": d.total_antes, "totalSolicitado": d.total_solicitado,
                "retirar": d.retirar} for d in self.repo.detalles(solicitud.id)]}
        if incluir_eventos:
            eventos = []
            for evento in self.repo.historial(solicitud.id):
                actor = self.repo.usuario(evento.actor_id)
                eventos.append({
                    "accion": evento.accion,
                    "estadoAnterior": evento.estado_anterior,
                    "estadoNuevo": evento.estado_nuevo,
                    "actorId": evento.actor_id,
                    "actor": actor.nombre_usuario if actor else "Sistema",
                    "fechaHora": evento.fecha_hora.isoformat(),
                    "motivo": evento.motivo,
                    "datosCambio": evento.datos_cambio,
                })
            data["historial"] = eventos
        return data

    def _respuesta_solicitud(self, solicitud, mensaje, duplicada=False):
        return {"success": True, "message": mensaje,
                "data": {**self._representar(solicitud), "duplicada": duplicada},
                "trace_id": str(uuid4())}
