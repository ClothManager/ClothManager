import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.core.permisos import validar_permiso
from app.domain.orden_trazo import OrdenTrazo, OrdenTrazoTalla
from app.repositories.orden_trazo_repository import OrdenTrazoRepository


TALLAS_ORDEN = ("S", "M", "L", "XL", "XXL")


class OrdenTrazoService:
    MODULO = "MOD-03"
    RECURSO = "ORDENES_TRAZO"

    def __init__(self, repo: OrdenTrazoRepository):
        self.repo = repo

    @staticmethod
    def _error(codigo: str, mensaje: str, status_code: int):
        return HTTPException(
            status_code=status_code,
            detail={"codigo": codigo, "message": mensaje, "detalle": []},
        )

    def _autorizar(self, usuario_id: int, accion: str) -> None:
        if not self.repo.es_administrador(usuario_id):
            validar_permiso(
                self.repo.db,
                usuario_id,
                self.MODULO,
                self.RECURSO,
                accion,
            )

    @staticmethod
    def _hash(datos: dict) -> str:
        serializado = json.dumps(
            datos, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        return hashlib.sha256(serializado.encode("utf-8")).hexdigest()

    @staticmethod
    def _serializar(orden: OrdenTrazo) -> dict:
        cantidades = {talla: 0 for talla in TALLAS_ORDEN}
        compromisos = {talla: 0 for talla in TALLAS_ORDEN}
        for fila in orden.tallas:
            cantidades[fila.talla] = fila.cantidad_objetivo
            compromisos[fila.talla] = fila.cantidad_mayorista

        return {
            "id": orden.id,
            "ordenId": orden.codigo,
            "codigo": orden.codigo,
            "coleccionId": orden.coleccion_id,
            "coleccion": orden.coleccion_snapshot,
            "referenciaId": orden.referencia_id,
            "referencia": orden.referencia_snapshot,
            "colorId": orden.color_id,
            "color": orden.color_snapshot,
            "versionPlanId": orden.version_plan_id,
            "numeroVersionPlan": orden.numero_version_plan,
            "hashPlan": orden.hash_plan_snapshot,
            "estado": orden.estado,
            "cantidadesPorTalla": cantidades,
            "compromisoMayoristaPorTalla": compromisos,
            "cantidadTotal": orden.cantidad_total,
            "observacion": orden.observacion,
            "creadoPor": orden.creado_por,
            "creadoEn": orden.creado_en.isoformat(),
        }

    def crear(self, datos: dict, usuario_id: int) -> dict:
        self._autorizar(usuario_id, "CREAR")
        coleccion_id = datos["coleccion_id"]
        plan_id = datos["version_plan_id"]
        referencia_id = datos["referencia_id"]
        color_id = datos["color_id"]

        coleccion = self.repo.obtener_coleccion(coleccion_id)
        if coleccion is None:
            raise self._error("COLLECTION_NOT_FOUND", "La colección no existe.", 404)

        plan = self.repo.obtener_plan(plan_id)
        if plan is None or plan.coleccion_id != coleccion_id:
            raise self._error(
                "PLAN_NOT_FOUND",
                "La versión del plan no existe para esa colección.",
                404,
            )
        plan_actual = self.repo.ultimo_plan(coleccion_id)
        if plan_actual is None or plan_actual.id != plan.id:
            raise self._error(
                "STALE_PLAN_VERSION",
                "La versión del plan está desactualizada; consulta la versión vigente.",
                409,
            )

        referencia = self.repo.obtener_referencia(referencia_id)
        if referencia is None or referencia.coleccion_id != coleccion_id:
            raise self._error(
                "REFERENCE_NOT_FOUND",
                "La referencia no existe o no pertenece a la colección.",
                404,
            )
        if not referencia.activo:
            raise self._error("REFERENCE_INACTIVE", "La referencia está inactiva.", 422)

        color = self.repo.obtener_color(color_id)
        if color is None or referencia.color_id != color_id:
            raise self._error(
                "COLOR_NOT_FOUND",
                "El color no existe o no corresponde a la referencia.",
                404,
            )
        if not color.activo:
            raise self._error("COLOR_INACTIVE", "El color está inactivo.", 422)

        filas_plan = [
            fila
            for fila in (plan.detalle or [])
            if int(fila.get("referenciaId", 0)) == referencia_id
            and int(fila.get("colorId", 0)) == color_id
        ]
        if not filas_plan:
            raise self._error(
                "PLAN_NOT_FOUND",
                "La referencia y el color no están incluidos en el plan vigente.",
                404,
            )

        planeado = {talla: 0 for talla in TALLAS_ORDEN}
        mayorista = {talla: 0 for talla in TALLAS_ORDEN}
        for fila in filas_plan:
            talla = str(fila.get("talla", "")).upper()
            if talla in planeado:
                planeado[talla] = int(fila.get("cantidadTotalPlaneada", 0))
                mayorista[talla] = int(fila.get("cantidadMayorista", 0))

        cantidades = {talla: 0 for talla in TALLAS_ORDEN}
        for talla, cantidad in datos["cantidades_por_talla"].items():
            cantidades[talla.strip().upper()] = cantidad
        if not any(cantidades.values()):
            raise self._error(
                "INVALID_SIZE_QUANTITY",
                "La orden debe incluir al menos una unidad.",
                422,
            )

        insuficientes = [
            talla
            for talla in TALLAS_ORDEN
            if cantidades[talla] < mayorista[talla]
        ]
        if insuficientes:
            raise self._error(
                "BELOW_WHOLESALE_COMMITMENT",
                "La orden no puede reducir compromisos mayoristas sin una modificación aprobada.",
                422,
            )
        if cantidades != planeado:
            raise self._error(
                "PLAN_QUANTITY_MISMATCH",
                "Las cantidades por talla deben coincidir con el plan vigente de HU-017.",
                422,
            )

        existente = self.repo.orden_variante(
            coleccion_id, plan_id, referencia_id, color_id
        )
        if existente is not None:
            raise self._error(
                "TRACE_ORDER_EXISTS",
                f"Ya existe la orden inicial {existente.codigo} para esta variante y plan.",
                409,
            )

        plan_hash = self._hash(
            {
                "planId": plan.id,
                "version": plan.numero_version,
                "consolidadoMayorista": plan.consolidado_mayorista_hash,
                "proyecciones": plan.hash_proyecciones,
            }
        )
        orden = OrdenTrazo(
            codigo=f"OT-{datetime.now(timezone.utc):%Y%m%d}-{uuid4().hex[:8].upper()}",
            coleccion_id=coleccion.id,
            referencia_id=referencia.id,
            color_id=color.id,
            version_plan_id=plan.id,
            numero_version_plan=plan.numero_version,
            coleccion_snapshot={
                "id": coleccion.id,
                "codigo": coleccion.codigo,
                "nombre": coleccion.nombre,
                "anio": coleccion.anio,
            },
            referencia_snapshot={
                "id": referencia.id,
                "codigo": referencia.codigo,
                "nombre": referencia.nombre_referencia,
            },
            color_snapshot={
                "id": color.id,
                "codigo": color.codigo,
                "nombre": color.nombre,
            },
            hash_plan_snapshot=plan_hash,
            estado="PENDIENTE_TRAZO",
            cantidad_total=sum(cantidades.values()),
            observacion=datos.get("observacion"),
            creado_por=usuario_id,
            tallas=[
                OrdenTrazoTalla(
                    talla=talla,
                    cantidad_objetivo=cantidades[talla],
                    cantidad_mayorista=mayorista[talla],
                )
                for talla in TALLAS_ORDEN
            ],
        )
        try:
            self.repo.guardar(orden)
            self.repo.confirmar()
        except IntegrityError as exc:
            self.repo.deshacer()
            raise self._error(
                "TRACE_ORDER_EXISTS",
                "Ya existe una orden inicial para esa variante y versión del plan.",
                409,
            ) from exc
        except Exception:
            self.repo.deshacer()
            raise

        return {
            "success": True,
            "message": "Orden de trazo creada correctamente.",
            "data": self._serializar(orden),
            "trace_id": str(uuid4()),
        }

    def listar(
        self,
        usuario_id: int,
        coleccion_id: int | None = None,
        referencia_id: int | None = None,
        color_id: int | None = None,
        estado: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> dict:
        self._autorizar(usuario_id, "CONSULTAR")
        filas = self.repo.listar_ordenes(
            coleccion_id, referencia_id, color_id,
            estado.strip().upper() if estado else None,
        )
        total = len(filas)
        inicio = (page - 1) * page_size
        return {
            "success": True,
            "message": "Órdenes de trazo consultadas correctamente.",
            "data": [self._serializar(fila) for fila in filas[inicio:inicio + page_size]],
            "meta": {"page": page, "page_size": page_size, "total": total},
            "trace_id": str(uuid4()),
        }

    def detalle(self, orden_id: int, usuario_id: int) -> dict:
        self._autorizar(usuario_id, "CONSULTAR")
        orden = self.repo.obtener_orden(orden_id)
        if orden is None:
            raise self._error("TRACE_ORDER_NOT_FOUND", "La orden de trazo no existe.", 404)
        return {
            "success": True,
            "message": "Orden de trazo consultada correctamente.",
            "data": self._serializar(orden),
            "trace_id": str(uuid4()),
        }
