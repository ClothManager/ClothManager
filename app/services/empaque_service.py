import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.core.permisos import validar_permiso
from app.domain.empaque import HistorialEmpaque, LoteEmpaque, PaqueteProduccion, SesionEmpaque
from app.domain.orden_trazo import OrdenTrazo
from app.repositories.empaque_repository import EmpaqueRepository


TALLAS = ("S", "M", "L", "XL", "XXL")
class EmpaqueService:
    MODULO = "MOD-03"
    RECURSO = "EMPAQUE"

    def __init__(self, repo: EmpaqueRepository):
        self.repo = repo

    @staticmethod
    def _error(codigo: str, mensaje: str, status: int):
        return HTTPException(status_code=status, detail={"codigo": codigo, "message": mensaje, "detalle": []})

    def _autorizar(self, usuario_id: int, accion: str):
        usuario = self.repo.usuario(usuario_id)
        if usuario is None or usuario.estado != "ACTIVO":
            raise self._error("UNAUTHENTICATED", "El usuario no existe o está inactivo.", 401)
        if self.repo.es_administrador(usuario_id):
            return
        validar_permiso(self.repo.db, usuario_id, self.MODULO, self.RECURSO, accion)

    @staticmethod
    def _vacias():
        return {t: 0 for t in TALLAS}

    @classmethod
    def _cantidades(cls, datos: dict, permitir_cero: bool = True):
        if not isinstance(datos, dict):
            raise cls._error("INVALID_QUANTITY", "Las cantidades deben indicarse por talla.", 422)
        salida = cls._vacias()
        for talla, cantidad in datos.items():
            t = talla.strip().upper() if isinstance(talla, str) else ""
            if t not in TALLAS:
                raise cls._error("INVALID_SIZE", "Solo se permiten tallas S, M, L, XL y XXL.", 422)
            if isinstance(cantidad, bool) or not isinstance(cantidad, int) or cantidad < 0:
                raise cls._error("INVALID_QUANTITY", "Las cantidades deben ser enteros no negativos.", 422)
            salida[t] = cantidad
        if not permitir_cero and not any(salida.values()):
            raise cls._error("INVALID_QUANTITY", "La sesión debe empacar al menos una unidad.", 422)
        return salida

    @staticmethod
    def _sumar(destino: dict, origen: dict | None):
        for talla in TALLAS:
            destino[talla] += int((origen or {}).get(talla, 0))

    @staticmethod
    def _total(cantidades):
        return sum(cantidades.values())

    @staticmethod
    def _fecha(fecha):
        if fecha is None:
            return None
        if fecha.tzinfo is None:
            fecha = fecha.replace(tzinfo=timezone.utc)
        return fecha.isoformat()

    @staticmethod
    def _hash(datos):
        serializado = json.dumps(datos, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(serializado.encode("utf-8")).hexdigest()

    @staticmethod
    def _respuesta(mensaje, data):
        return {"success": True, "message": mensaje, "data": data, "trace_id": str(uuid4())}

    def _orden(self, orden_id):
        orden = self.repo.orden(orden_id)
        if orden is None:
            raise self._error("ORDER_NOT_FOUND", "La orden de producción no existe.", 404)
        if orden.estado == "CANCELADA":
            raise self._error("INVALID_ORDER_STATE", "La orden está cancelada y no admite empaque.", 409)
        return orden

    def _fuentes_aprobadas(self, orden):
        fuentes = {}
        aprobado = self._vacias()
        for caso in self.repo.casos_orden(orden.id):
            liberadas = self._vacias()
            for fila in self.repo.detalles_caso(caso.id):
                liberadas[fila.talla] += fila.cantidad_reparada_liberada
            if any(liberadas.values()):
                # Solo la liberación explícita de Calidad de HU-024 habilita prendas;
                # una recepción física o una cantidad planeada no bastan.
                clave = f"REVISION:{caso.id}"
                fuente = {
                    "origenTipo": "REVISION_LIBERADA",
                    "loteOrigenId": caso.codigo,
                    "casoRevisionId": caso.id,
                    "tipoOrigenCalidad": caso.tipo_origen,
                    "asignacionTallerId": caso.asignacion_taller_id,
                    "recepcionId": caso.recepcion_origen_id,
                    "loteFusionadoId": caso.lote_fusionado_id,
                    "etapa": caso.etapa_origen,
                    "aprobadoPorTalla": liberadas,
                }
                fuentes[clave] = fuente
                self._sumar(aprobado, liberadas)
        return fuentes, aprobado

    def _lote(self, orden, usuario_id, crear=False, con_bloqueo=False):
        lote = self.repo.lote(orden.id, con_bloqueo)
        if lote is None and crear:
            _, aprobado = self._fuentes_aprobadas(orden)
            lote = self.repo.crear_lote(LoteEmpaque(orden_trazo_id=orden.id, estado="ABIERTO", aprobado_por_talla=aprobado, iniciado_por=usuario_id))
            self.repo.guardar(HistorialEmpaque(lote_empaque_id=lote.id, accion="LOTE_INICIADO", valores_nuevos={"ordenId": orden.codigo, "aprobadoPorTalla": aprobado}, actor_id=usuario_id))
        if lote is not None:
            _, aprobado = self._fuentes_aprobadas(orden)
            lote.aprobado_por_talla = aprobado
        return lote

    def _empaque_dict(self, orden, lote):
        fuentes, aprobado = self._fuentes_aprobadas(orden)
        empacado = self._vacias()
        sesiones = self.repo.sesiones(lote.id) if lote else []
        for sesion in sesiones:
            if sesion.vigente:
                self._sumar(empacado, sesion.cantidades_por_talla)
        pendiente = {t: max(0, aprobado[t] - empacado[t]) for t in TALLAS}
        sesiones_salida = []
        for sesion in sesiones:
            sesiones_salida.append({
                "sesionId": sesion.id,
                "origenTipo": sesion.origen_tipo,
                "origenId": sesion.origen_id,
                "cantidadesEmpacadasPorTalla": sesion.cantidades_por_talla,
                "total": self._total(sesion.cantidades_por_talla),
                "paquetes": [{"paqueteId": p.id, "codigo": p.codigo, "tipoEmpaque": p.tipo_empaque, "cantidadesPorTalla": p.cantidades_por_talla, "etiqueta": p.etiqueta} for p in self.repo.paquetes_sesion(sesion.id)],
                "observacion": sesion.observacion,
                "accion": sesion.accion,
                "vigente": sesion.vigente,
                "corregidaDeId": sesion.corregida_de_id,
                "motivoCorreccion": sesion.motivo_correccion,
                "claveIdempotencia": sesion.clave_idempotencia,
                "registradoPor": sesion.registrado_por,
                "registradoEn": self._fecha(sesion.registrado_en),
            })
        hist = self.repo.historial(lote.id) if lote else []
        return {
            "loteId": lote.id if lote else None,
            "ordenId": orden.codigo,
            "estado": lote.estado if lote else "ABIERTO",
            "referenciaId": orden.referencia_id,
            "referencia": orden.referencia_snapshot,
            "colorId": orden.color_id,
            "color": orden.color_snapshot,
            "aprobadoPorTalla": aprobado,
            "empacadoPorTalla": empacado,
            "pendientePorTalla": pendiente,
            "totalAprobado": self._total(aprobado),
            "totalEmpacado": self._total(empacado),
            "totalPendiente": self._total(pendiente),
            "fuentesAprobadas": list(fuentes.values()),
            "sesiones": sesiones_salida,
            "iniciadoPor": lote.iniciado_por if lote else None,
            "iniciadoEn": self._fecha(lote.iniciado_en) if lote else None,
            "estadoCierre": lote.estado_cierre if lote else None,
            "motivoCierre": lote.motivo_cierre if lote else None,
            "cerradoPor": lote.cerrado_por if lote else None,
            "cerradoEn": self._fecha(lote.cerrado_en) if lote else None,
            "historial": [{"eventoId": h.id, "sesionId": h.sesion_empaque_id, "accion": h.accion, "valoresAnteriores": h.valores_anteriores, "valoresNuevos": h.valores_nuevos, "actorId": h.actor_id, "fechaHora": self._fecha(h.fecha_hora), "motivo": h.motivo} for h in hist],
            "inventarioActualizado": False,
        }

    def consultar(self, orden_id: str, usuario_id: int):
        self._autorizar(usuario_id, "CONSULTAR_EMPAQUE")
        orden = self._orden(orden_id)
        _, aprobado = self._fuentes_aprobadas(orden)
        if not any(aprobado.values()):
            raise self._error("NO_APPROVED_QUANTITY", "La orden aún no tiene unidades liberadas para empaque.", 409)
        return self._respuesta("Avance de empaque consultado correctamente.", self._empaque_dict(orden, self.repo.lote(orden.id)))

    def _paquetes(self, paquetes, cantidades):
        if not paquetes:
            return []
        acumulado = self._vacias()
        salida = []
        codigos = set()
        for p in paquetes:
            codigo = p["codigo"].strip()
            if not codigo or codigo in codigos:
                raise self._error("INVALID_PACKAGE", "Cada paquete debe tener un código único en la sesión.", 422)
            codigos.add(codigo)
            detalle = self._cantidades(p["cantidades_por_talla"], permitir_cero=False)
            self._sumar(acumulado, detalle)
            salida.append({"codigo": codigo, "tipoEmpaque": p.get("tipo_empaque"), "cantidadesPorTalla": detalle, "etiqueta": p.get("etiqueta")})
        if acumulado != cantidades:
            raise self._error("PACKAGE_BALANCE_MISMATCH", "La suma de cantidades de los paquetes debe coincidir por talla con la sesión.", 422)
        return salida

    def _suma_origen(self, sesiones, origen_key, omitir_id=None):
        suma = self._vacias()
        for s in sesiones:
            if s.vigente and s.id != omitir_id and f"{s.origen_tipo}:{s.origen_id}" == origen_key:
                self._sumar(suma, s.cantidades_por_talla)
        return suma

    def registrar_sesion(self, orden_id: str, datos: dict, usuario_id: int):
        self._autorizar(usuario_id, "REGISTRAR_EMPAQUE")
        orden = self._orden(orden_id)
        cantidades = self._cantidades(datos["cantidades_empacadas_por_talla"], permitir_cero=False)
        paquetes = self._paquetes(datos.get("paquetes") or [], cantidades)
        caso_id = datos["caso_revision_id"]
        caso = self.repo.caso(caso_id)
        if caso is None or caso.orden_trazo_id != orden.id:
            raise self._error("ORIGIN_NOT_FOUND", "El caso de Calidad no pertenece a la orden indicada.", 404)
        origen_tipo, origen_id = "REVISION", str(caso.id)
        clave = datos["clave_idempotencia"].strip()
        solicitud = {"ordenId": orden.codigo, "origenTipo": origen_tipo, "origenId": origen_id, "cantidades": cantidades, "paquetes": paquetes, "observacion": datos.get("observacion")}
        hash_solicitud = self._hash(solicitud)
        existente = self.repo.sesion_por_clave(clave)
        if existente:
            if existente.solicitud_hash != hash_solicitud:
                raise self._error("DUPLICATE_PACKING_SESSION", "La clave idempotente ya se utilizó con otros datos.", 409)
            lote = self.repo.lote(orden.id)
            return self._respuesta("La sesión de empaque ya había sido registrada.", {**self._empaque_dict(orden, lote), "duplicado": True})
        fuentes, _ = self._fuentes_aprobadas(orden)
        clave_origen = f"{origen_tipo}:{origen_id}"
        fuente = fuentes.get(clave_origen)
        if fuente is None:
            raise self._error("NO_APPROVED_QUANTITY", "El caso no contiene prendas liberadas para empaque.", 409)
        lote = self.repo.lote(orden.id, con_bloqueo=True)
        sesiones = self.repo.sesiones(lote.id) if lote else []
        ya_empacado = self._suma_origen(sesiones, clave_origen)
        if any(cantidades[t] > fuente["aprobadoPorTalla"][t] - ya_empacado[t] for t in TALLAS):
            raise self._error("PACKING_QUANTITY_EXCEEDED", "El empaque supera la cantidad aprobada disponible por talla en este origen.", 409)
        empacado = self._vacias()
        for s in sesiones:
            if s.vigente:
                self._sumar(empacado, s.cantidades_por_talla)
        _, aprobadas_orden = self._fuentes_aprobadas(orden)
        if any(cantidades[t] + empacado[t] > aprobadas_orden[t] for t in TALLAS):
            raise self._error("PACKING_QUANTITY_EXCEEDED", "El acumulado de empaque supera las unidades aprobadas para la orden.", 409)
        if lote is not None and lote.estado == "COMPLETO":
            raise self._error("INVALID_PACKING_STATE", "El empaque está cerrado como completo.", 409)
        try:
            lote = lote or self._lote(orden, usuario_id, crear=True)
            sesion = self.repo.guardar(SesionEmpaque(lote_empaque_id=lote.id, origen_tipo=origen_tipo, origen_id=origen_id, cantidades_por_talla=cantidades, paquetes_snapshot=paquetes, observacion=datos.get("observacion"), accion="REGISTRAR", vigente=True, clave_idempotencia=clave, solicitud_hash=hash_solicitud, registrado_por=usuario_id))
            for paquete in paquetes:
                self.repo.guardar(PaqueteProduccion(lote_empaque_id=lote.id, sesion_empaque_id=sesion.id, codigo=paquete["codigo"], tipo_empaque=paquete["tipoEmpaque"], cantidades_por_talla=paquete["cantidadesPorTalla"], etiqueta=paquete["etiqueta"], creado_por=usuario_id))
            self.repo.guardar(HistorialEmpaque(lote_empaque_id=lote.id, sesion_empaque_id=sesion.id, accion="SESION_REGISTRADA", valores_nuevos={**solicitud, "sesionId": sesion.id}, actor_id=usuario_id))
            lote.estado = "PARCIAL"
            lote.estado_cierre = None
            lote.cerrado_por = None
            lote.cerrado_en = None
            self.repo.confirmar()
        except IntegrityError:
            self.repo.deshacer()
            raise self._error("DUPLICATE_PACKING_SESSION", "La sesión o código de paquete ya existe.", 409)
        return self._respuesta("Sesión de empaque registrada correctamente.", {**self._empaque_dict(orden, lote), "sesionRegistradaId": sesion.id, "duplicado": False})

    def corregir_sesion(self, sesion_id: int, datos: dict, usuario_id: int):
        self._autorizar(usuario_id, "CORREGIR_EMPAQUE")
        original = self.repo.sesion(sesion_id, con_bloqueo=True)
        if original is None:
            raise self._error("PACKING_SESSION_NOT_FOUND", "La sesión de empaque no existe.", 404)
        lote = self.repo.lote_por_id(original.lote_empaque_id, con_bloqueo=True)
        orden = self.repo.db.get(OrdenTrazo, lote.orden_trazo_id)
        motivo = datos["motivo"].strip()
        clave = datos["clave_idempotencia"].strip()
        anular = datos["anular"]
        cantidades = self._vacias() if anular else self._cantidades(datos["cantidades_empacadas_por_talla"], permitir_cero=False)
        paquetes = [] if anular else self._paquetes(datos.get("paquetes") or [], cantidades)
        solicitud = {"sesionOriginalId": original.id, "anular": anular, "cantidades": cantidades, "paquetes": paquetes, "motivo": motivo}
        hash_solicitud = self._hash(solicitud)
        existente = self.repo.sesion_por_clave(clave)
        if existente:
            if existente.solicitud_hash != hash_solicitud:
                raise self._error("DUPLICATE_PACKING_SESSION", "La clave idempotente ya se utilizó con otros datos.", 409)
            return self._respuesta("La corrección ya había sido registrada.", {**self._empaque_dict(orden, lote), "duplicado": True})
        if not original.vigente:
            raise self._error("INVALID_PACKING_STATE", "La sesión ya fue corregida o anulada.", 409)
        fuentes, aprobadas = self._fuentes_aprobadas(orden)
        clave_origen = f"{original.origen_tipo}:{original.origen_id}"
        fuente = fuentes.get(clave_origen)
        sesiones = self.repo.sesiones(lote.id)
        origen_empacado = self._suma_origen(sesiones, clave_origen, omitir_id=original.id)
        if not anular and (fuente is None or any(cantidades[t] + origen_empacado[t] > fuente["aprobadoPorTalla"][t] for t in TALLAS)):
            raise self._error("PACKING_QUANTITY_EXCEEDED", "La corrección supera las unidades aprobadas del origen.", 409)
        empacado = self._vacias()
        for s in sesiones:
            if s.vigente and s.id != original.id:
                self._sumar(empacado, s.cantidades_por_talla)
        if any(empacado[t] + cantidades[t] > aprobadas[t] for t in TALLAS):
            raise self._error("PACKING_QUANTITY_EXCEEDED", "La corrección supera las unidades aprobadas de la orden.", 409)
        anterior = {"sesionId": original.id, "cantidadesEmpacadasPorTalla": original.cantidades_por_talla, "vigente": original.vigente}
        original.vigente = False
        original.motivo_correccion = motivo
        try:
            compensatoria = self.repo.guardar(SesionEmpaque(lote_empaque_id=lote.id, origen_tipo=original.origen_tipo, origen_id=original.origen_id, cantidades_por_talla=cantidades, paquetes_snapshot=paquetes, observacion=datos.get("observacion"), accion="ANULAR" if anular else "CORREGIR", vigente=not anular, corregida_de_id=original.id, motivo_correccion=motivo, clave_idempotencia=clave, solicitud_hash=hash_solicitud, registrado_por=usuario_id))
            for paquete in paquetes:
                self.repo.guardar(PaqueteProduccion(lote_empaque_id=lote.id, sesion_empaque_id=compensatoria.id, codigo=paquete["codigo"], tipo_empaque=paquete["tipoEmpaque"], cantidades_por_talla=paquete["cantidadesPorTalla"], etiqueta=paquete["etiqueta"], creado_por=usuario_id))
            self.repo.guardar(HistorialEmpaque(lote_empaque_id=lote.id, sesion_empaque_id=compensatoria.id, accion="SESION_ANULADA" if anular else "SESION_CORREGIDA", valores_anteriores=anterior, valores_nuevos={**solicitud, "sesionCompensatoriaId": compensatoria.id}, actor_id=usuario_id, motivo=motivo))
            lote.estado = "PARCIAL" if any(empacado[t] + cantidades[t] for t in TALLAS) else "ABIERTO"
            lote.estado_cierre = None
            lote.motivo_cierre = motivo
            lote.cerrado_por = None
            lote.cerrado_en = None
            self.repo.confirmar()
        except IntegrityError:
            self.repo.deshacer()
            raise self._error("DUPLICATE_PACKING_SESSION", "La clave o un código de paquete ya existe.", 409)
        return self._respuesta("Sesión de empaque corregida correctamente.", {**self._empaque_dict(orden, lote), "sesionCorregidaId": original.id, "eventoId": compensatoria.id, "duplicado": False})

    def cerrar(self, orden_id: str, datos: dict, usuario_id: int):
        self._autorizar(usuario_id, "CERRAR_EMPAQUE")
        orden = self._orden(orden_id)
        lote = self._lote(orden, usuario_id, crear=False, con_bloqueo=True)
        if lote is None:
            raise self._error("NO_APPROVED_QUANTITY", "No hay empaque iniciado para esta orden.", 409)
        if lote.estado == "COMPLETO":
            return self._respuesta("El empaque ya estaba cerrado como completo.", {**self._empaque_dict(orden, lote), "duplicado": True})
        resumen = self._empaque_dict(orden, lote)
        estado = datos["estado_cierre"]
        if estado == "COMPLETO" and resumen["totalPendiente"] != 0:
            raise self._error("INVALID_PACKING_STATE", "El cierre completo requiere empacar todas las unidades aprobadas por talla.", 409)
        if estado == "PARCIAL" and resumen["totalEmpacado"] == 0:
            raise self._error("INVALID_PACKING_STATE", "El cierre parcial requiere al menos una unidad empacada.", 409)
        motivo = datos.get("motivo")
        if estado == "PARCIAL" and not motivo:
            raise self._error("INVALID_PACKING_STATE", "El cierre parcial requiere motivo.", 422)
        anterior = {"estado": lote.estado, "pendientePorTalla": resumen["pendientePorTalla"]}
        lote.estado = estado
        lote.estado_cierre = estado
        lote.motivo_cierre = motivo
        lote.cerrado_por = usuario_id
        lote.cerrado_en = datetime.now(timezone.utc)
        self.repo.guardar(HistorialEmpaque(lote_empaque_id=lote.id, accion="EMPAQUE_CERRADO", valores_anteriores=anterior, valores_nuevos={"estado": estado, "pendientePorTalla": resumen["pendientePorTalla"]}, actor_id=usuario_id, motivo=motivo))
        self.repo.confirmar()
        return self._respuesta("Empaque cerrado correctamente.", self._empaque_dict(orden, lote))
