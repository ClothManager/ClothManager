import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.core.permisos import validar_permiso
from app.domain.orden_trazo_complementaria import (
    HistorialOrdenTrazoComplementaria,
    OrdenTrazoComplementaria,
)
from app.repositories.orden_trazo_complementaria_repository import (
    OrdenTrazoComplementariaRepository,
)


TALLAS_COMPLEMENTARIA = ("S", "M", "L", "XL", "XXL")
ESTADOS_CORTE_QUE_PERMITEN_COMPLEMENTARIA = {
    "PARCIAL",
    "CERRADO_CON_DIFERENCIA",
}


class OrdenTrazoComplementariaService:
    MODULO = "MOD-03"
    RECURSO = "ORDENES_TRAZO"

    def __init__(self, repo: OrdenTrazoComplementariaRepository):
        self.repo = repo

    @staticmethod
    def _error(codigo: str, mensaje: str, status_code: int, detalles=None):
        return HTTPException(
            status_code=status_code,
            detail={
                "codigo": codigo,
                "message": mensaje,
                "detalle": detalles or [],
            },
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

    @staticmethod
    def _normalizar_cantidades(cantidades: dict) -> dict[str, int]:
        resultado = {talla: 0 for talla in TALLAS_COMPLEMENTARIA}
        vistas: set[str] = set()
        for talla, cantidad in cantidades.items():
            codigo = talla.strip().upper() if isinstance(talla, str) else ""
            if codigo not in TALLAS_COMPLEMENTARIA or codigo in vistas:
                raise OrdenTrazoComplementariaService._error(
                    "INVALID_SIZE",
                    "Solo se permiten una vez las tallas S, M, L, XL y XXL.",
                    422,
                )
            if (
                isinstance(cantidad, bool)
                or not isinstance(cantidad, int)
                or cantidad < 0
            ):
                raise OrdenTrazoComplementariaService._error(
                    "INVALID_QUANTITY",
                    "Las cantidades deben ser enteros no negativos.",
                    422,
                )
            vistas.add(codigo)
            resultado[codigo] = cantidad
        if not any(resultado.values()):
            raise OrdenTrazoComplementariaService._error(
                "INVALID_QUANTITY",
                "La distribución debe incluir al menos una cantidad positiva.",
                422,
            )
        return resultado

    @staticmethod
    def _sumar(base: dict[str, int], aporte: dict | None) -> None:
        for talla in TALLAS_COMPLEMENTARIA:
            base[talla] += int((aporte or {}).get(talla, 0))

    def _calcular_faltantes(self, orden_origen, complementarias: list) -> dict:
        objetivo = {talla: 0 for talla in TALLAS_COMPLEMENTARIA}
        for fila in orden_origen.tallas:
            if fila.talla in objetivo:
                objetivo[fila.talla] += int(fila.cantidad_objetivo)

        cortado = {talla: 0 for talla in TALLAS_COMPLEMENTARIA}
        for reporte in self.repo.reportes_corte(orden_origen.id):
            self._sumar(cortado, reporte.cantidades_cortadas_por_talla)

        faltante = {
            talla: max(objetivo[talla] - cortado[talla], 0)
            for talla in TALLAS_COMPLEMENTARIA
        }
        cubierto = {talla: 0 for talla in TALLAS_COMPLEMENTARIA}
        for complementaria in complementarias:
            if complementaria.estado != "CANCELADA":
                self._sumar(cubierto, complementaria.cantidades_por_talla)

        disponible = {
            talla: max(faltante[talla] - cubierto[talla], 0)
            for talla in TALLAS_COMPLEMENTARIA
        }
        excedido = {
            talla: max(cubierto[talla] - faltante[talla], 0)
            for talla in TALLAS_COMPLEMENTARIA
        }
        return {
            "objetivoPorTalla": objetivo,
            "cortadoPorTalla": cortado,
            "faltantePorTalla": faltante,
            "cubiertoPorComplementariasActivas": cubierto,
            "faltanteDisponiblePorTalla": disponible,
            "excedenteComprometidoPorTalla": excedido,
        }

    def _obtener_origen(self, orden_origen_id: int, bloquear: bool = False):
        orden = self.repo.obtener_orden_origen(orden_origen_id, bloquear=bloquear)
        if orden is None:
            raise self._error(
                "TRACE_ORDER_NOT_FOUND", "La orden de trazo origen no existe.", 404
            )
        return orden

    @staticmethod
    def _serializar(orden: OrdenTrazoComplementaria, duplicado=False) -> dict:
        return {
            "id": orden.id,
            "ordenComplementariaId": orden.codigo,
            "codigo": orden.codigo,
            "ordenOrigenId": orden.orden_origen_snapshot["codigo"],
            "ordenOrigenDbId": orden.orden_origen_id,
            "ordenOrigen": orden.orden_origen_snapshot,
            "coleccionId": orden.coleccion_id,
            "referenciaId": orden.referencia_id,
            "colorId": orden.color_id,
            "esComplementaria": True,
            "cantidadesPorTalla": orden.cantidades_por_talla,
            "totalUnidades": orden.total_unidades,
            "estado": orden.estado,
            "motivo": orden.motivo,
            "claveIdempotencia": orden.clave_idempotencia,
            "creadaPor": orden.creada_por,
            "creadaEn": orden.creada_en.isoformat(),
            "canceladaPor": orden.cancelada_por,
            "canceladaEn": (
                orden.cancelada_en.isoformat() if orden.cancelada_en else None
            ),
            "motivoCancelacion": orden.motivo_cancelacion,
            "historial": [
                {
                    "accion": evento.accion,
                    "estadoAnterior": evento.estado_anterior,
                    "estadoNuevo": evento.estado_nuevo,
                    "cantidadesPorTalla": evento.cantidades_por_talla,
                    "actorId": evento.actor_id,
                    "fechaHora": evento.fecha_hora.isoformat(),
                    "motivo": evento.motivo,
                }
                for evento in orden.historial
            ],
            "duplicado": duplicado,
        }

    def consultar_faltantes(self, orden_origen_id: int, usuario_id: int) -> dict:
        self._autorizar(usuario_id, "CONSULTAR_COMPLEMENTARIA")
        orden = self._obtener_origen(orden_origen_id)
        cierre = self.repo.cierre_orden(orden.id)
        complementarias = self.repo.complementarias_orden(orden.id)
        calculo = self._calcular_faltantes(orden, complementarias)
        return {
            "success": True,
            "message": "Faltantes consultados correctamente.",
            "data": {
                "ordenOrigenId": orden.codigo,
                "ordenOrigenDbId": orden.id,
                "estadoOrdenOrigen": orden.estado,
                "estadoCierreCorte": cierre.estado if cierre else None,
                **calculo,
                "totalFaltanteDisponible": sum(
                    calculo["faltanteDisponiblePorTalla"].values()
                ),
            },
            "trace_id": str(uuid4()),
        }

    @staticmethod
    def _hash_solicitud(orden_id: int, cantidades: dict, motivo: str | None) -> str:
        canonico = json.dumps(
            {"ordenOrigenId": orden_id, "cantidadesPorTalla": cantidades, "motivo": motivo},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        return hashlib.sha256(canonico.encode("utf-8")).hexdigest()

    def crear(self, orden_origen_id: int, datos: dict, usuario_id: int) -> dict:
        self._autorizar(usuario_id, "CREAR_COMPLEMENTARIA")
        orden = self._obtener_origen(orden_origen_id, bloquear=True)
        if orden.estado == "CANCELADA":
            raise self._error(
                "INVALID_ORDER_STATE", "La orden origen está cancelada.", 422
            )

        referencia_body = datos.get("orden_origen_id")
        if referencia_body and referencia_body not in (orden.codigo, str(orden.id)):
            raise self._error(
                "INVALID_ORDER_STATE",
                "La ordenOrigenId del cuerpo no coincide con la orden de la ruta.",
                422,
            )

        cantidades = self._normalizar_cantidades(datos["cantidades_por_talla"])
        clave = datos["clave_idempotencia"].strip()
        motivo = datos.get("motivo")
        motivo = motivo.strip() if motivo else None
        hash_solicitud = self._hash_solicitud(orden.id, cantidades, motivo)

        existente_clave = self.repo.complementaria_por_clave(clave)
        if existente_clave is not None:
            if existente_clave.hash_solicitud != hash_solicitud:
                raise self._error(
                    "DUPLICATE_COMPLEMENTARY_ORDER",
                    "La clave de idempotencia ya se usó con otra solicitud.",
                    409,
                )
            return {
                "success": True,
                "message": "La solicitud ya había creado esta orden complementaria.",
                "data": self._serializar(existente_clave, duplicado=True),
                "trace_id": str(uuid4()),
            }

        cierre = self.repo.cierre_orden(orden.id)
        if (
            cierre is None
            or cierre.estado not in ESTADOS_CORTE_QUE_PERMITEN_COMPLEMENTARIA
        ):
            raise self._error(
                "CUT_NOT_CLOSED",
                "La orden requiere un corte cerrado parcial o con diferencia autorizada.",
                409,
            )

        complementarias = self.repo.complementarias_orden(orden.id)
        calculo = self._calcular_faltantes(orden, complementarias)
        disponible = calculo["faltanteDisponiblePorTalla"]

        equivalente = next(
            (
                item
                for item in complementarias
                if item.estado != "CANCELADA"
                and item.cantidades_por_talla == cantidades
            ),
            None,
        )
        if equivalente is not None:
            return {
                "success": True,
                "message": "Ya existe una orden complementaria activa equivalente.",
                "data": self._serializar(equivalente, duplicado=True),
                "trace_id": str(uuid4()),
            }

        if not any(disponible.values()):
            raise self._error(
                "NO_SHORTFALL_AVAILABLE",
                "No hay unidades faltantes disponibles para crear otra complementaria.",
                409,
            )

        excedidas = {
            talla: {"solicitada": cantidades[talla], "disponible": disponible[talla]}
            for talla in TALLAS_COMPLEMENTARIA
            if cantidades[talla] > disponible[talla]
        }
        if excedidas:
            raise self._error(
                "COMPLEMENTARY_QUANTITY_EXCEEDED",
                "La cantidad solicitada supera el faltante disponible por talla.",
                409,
                [{"talla": talla, **valores} for talla, valores in excedidas.items()],
            )

        ahora = datetime.now(timezone.utc)
        nueva = OrdenTrazoComplementaria(
            codigo=f"OTC-{ahora:%Y%m%d}-{uuid4().hex[:8].upper()}",
            orden_origen_id=orden.id,
            coleccion_id=orden.coleccion_id,
            referencia_id=orden.referencia_id,
            color_id=orden.color_id,
            orden_origen_snapshot={
                "id": orden.id,
                "codigo": orden.codigo,
                "coleccion": orden.coleccion_snapshot,
                "referencia": orden.referencia_snapshot,
                "color": orden.color_snapshot,
                "versionPlanId": orden.version_plan_id,
                "numeroVersionPlan": orden.numero_version_plan,
                "hashPlan": orden.hash_plan_snapshot,
            },
            cantidades_por_talla=cantidades,
            total_unidades=sum(cantidades.values()),
            estado="PENDIENTE",
            motivo=motivo,
            clave_idempotencia=clave,
            hash_solicitud=hash_solicitud,
            creada_por=usuario_id,
        )
        evento = HistorialOrdenTrazoComplementaria(
            accion="CREADA",
            estado_anterior=None,
            estado_nuevo="PENDIENTE",
            cantidades_por_talla=cantidades,
            actor_id=usuario_id,
            fecha_hora=ahora,
            motivo=motivo,
        )
        try:
            self.repo.guardar(nueva, evento)
            self.repo.confirmar()
        except IntegrityError as exc:
            self.repo.deshacer()
            retry = self.repo.complementaria_por_clave(clave)
            if retry is not None and retry.hash_solicitud == hash_solicitud:
                return {
                    "success": True,
                    "message": "La solicitud ya había creado esta orden complementaria.",
                    "data": self._serializar(retry, duplicado=True),
                    "trace_id": str(uuid4()),
                }
            raise self._error(
                "DUPLICATE_COMPLEMENTARY_ORDER",
                "La solicitud coincide con una orden complementaria activa existente.",
                409,
            ) from exc
        except Exception:
            self.repo.deshacer()
            raise

        recalculo = self._calcular_faltantes(
            orden, self.repo.complementarias_orden(orden.id)
        )
        return {
            "success": True,
            "message": "Orden complementaria creada correctamente.",
            "data": {
                **self._serializar(nueva),
                "faltantePendientePorTalla": recalculo[
                    "faltanteDisponiblePorTalla"
                ],
            },
            "trace_id": str(uuid4()),
        }

    def listar(self, orden_origen_id: int, usuario_id: int) -> dict:
        self._autorizar(usuario_id, "CONSULTAR_COMPLEMENTARIA")
        orden = self._obtener_origen(orden_origen_id)
        filas = self.repo.complementarias_orden(orden.id)
        return {
            "success": True,
            "message": "Órdenes complementarias consultadas correctamente.",
            "data": [self._serializar(fila) for fila in filas],
            "meta": {"total": len(filas)},
            "trace_id": str(uuid4()),
        }

    def cancelar(
        self,
        orden_origen_id: int,
        complementaria_id: int,
        motivo: str,
        usuario_id: int,
    ) -> dict:
        self._autorizar(usuario_id, "CANCELAR_COMPLEMENTARIA")
        orden = self._obtener_origen(orden_origen_id)
        complementaria = self.repo.obtener_complementaria(complementaria_id)
        if (
            complementaria is None
            or complementaria.orden_origen_id != orden.id
        ):
            raise self._error(
                "TRACE_ORDER_NOT_FOUND",
                "La orden complementaria no existe para esta orden origen.",
                404,
            )
        if complementaria.estado == "CANCELADA":
            return {
                "success": True,
                "message": "La orden complementaria ya estaba cancelada.",
                "data": self._serializar(complementaria, duplicado=True),
                "trace_id": str(uuid4()),
            }

        ahora = datetime.now(timezone.utc)
        estado_anterior = complementaria.estado
        complementaria.estado = "CANCELADA"
        complementaria.cancelada_por = usuario_id
        complementaria.cancelada_en = ahora
        complementaria.motivo_cancelacion = motivo.strip()
        evento = HistorialOrdenTrazoComplementaria(
            orden_complementaria_id=complementaria.id,
            accion="CANCELADA",
            estado_anterior=estado_anterior,
            estado_nuevo="CANCELADA",
            cantidades_por_talla=complementaria.cantidades_por_talla,
            actor_id=usuario_id,
            fecha_hora=ahora,
            motivo=motivo.strip(),
        )
        evento.orden = complementaria
        try:
            self.repo.guardar_evento(evento)
            self.repo.confirmar()
        except Exception:
            self.repo.deshacer()
            raise

        return {
            "success": True,
            "message": "Orden complementaria cancelada; el faltante quedó disponible nuevamente.",
            "data": self._serializar(complementaria),
            "trace_id": str(uuid4()),
        }
