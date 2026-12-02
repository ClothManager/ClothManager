import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4
from app.domain.plan_unidades_local import PlanProduccionColeccionSnapshot
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.core.permisos import validar_permiso
from app.domain.plan_unidades_local import (
    PlanProduccionColeccionSnapshot,
    ProyeccionVentaLocal,
    ProyeccionVentaLocalHistorial,
    TALLAS_PLAN,
)
from app.repositories.plan_unidades_local_repository import (
    PlanUnidadesLocalRepository,
)


class PlanUnidadesLocalService:
    MODULO = "MOD-03"
    RECURSO = "DEMANDA_PRODUCCION"

    def __init__(self, repo: PlanUnidadesLocalRepository):
        self.repo = repo

    @staticmethod
    def _error(codigo: str, mensaje: str, status_code: int):
        return HTTPException(
            status_code=status_code,
            detail={
                "codigo": codigo,
                "message": mensaje,
                "detalle": [],
            },
        )

    def _autorizar(self, usuario_id: int, accion: str):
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
        canonico = json.dumps(
            datos,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        return hashlib.sha256(canonico.encode("utf-8")).hexdigest()

    @staticmethod
    def _normalizar_cantidades(cantidades: dict) -> dict[str, int]:
        salida = {talla: 0 for talla in TALLAS_PLAN}

        for talla, cantidad in cantidades.items():
            talla = talla.strip().upper()
            if talla not in TALLAS_PLAN:
                raise PlanUnidadesLocalService._error(
                    "INVALID_SIZE",
                    "Solo se permiten las tallas S, M, L, XL y XXL.",
                    422,
                )
            if isinstance(cantidad, bool) or not isinstance(cantidad, int):
                raise PlanUnidadesLocalService._error(
                    "INVALID_QUANTITY",
                    "Las cantidades deben ser números enteros.",
                    422,
                )
            if cantidad < 0:
                raise PlanUnidadesLocalService._error(
                    "INVALID_QUANTITY",
                    "Las cantidades no pueden ser negativas.",
                    422,
                )
            salida[talla] = cantidad

        return salida

    def _validar_referencia_color(
        self,
        coleccion_id: int,
        referencia_id: int,
        color_id: int,
    ):
        referencia = self.repo.obtener_referencia(referencia_id)
        color = self.repo.obtener_color(color_id)

        if referencia is None or referencia.coleccion_id != coleccion_id:
            raise self._error(
                "REFERENCE_NOT_FOUND",
                "La referencia no existe o no pertenece a la colección.",
                404,
            )
        if referencia.color_id != color_id or color is None:
            raise self._error(
                "COLOR_NOT_FOUND",
                "El color no existe o no corresponde a la referencia.",
                404,
            )
        if not referencia.activo:
            raise self._error(
                "REFERENCE_INACTIVE",
                "La referencia está inactiva.",
                422,
            )
        if hasattr(color, "activo") and not color.activo:
            raise self._error(
                "COLOR_INACTIVE",
                "El color está inactivo.",
                422,
            )

        return referencia, color

    def _consolidar_fuente_mayorista(
        self,
        coleccion_id: int,
    ) -> tuple[dict, dict]:
        """Toma el mismo conjunto elegible de HU-016 y conserva su origen."""
        grupos = {}

        for pedido, linea in self.repo.lineas_mayoristas_validas(coleccion_id):
            llave = (linea.referencia_id, linea.color_id)
            fila = grupos.setdefault(
                llave,
                {
                    "referenciaId": linea.referencia_id,
                    "referencia": linea.referencia_snapshot,
                    "colorId": linea.color_id,
                    "color": linea.color_snapshot,
                    "cantidadesPorTalla": {t: 0 for t in TALLAS_PLAN},
                    "origenes": [],
                },
            )
            aporte = {}
            for talla in TALLAS_PLAN:
                cantidad = int((linea.cantidades_por_talla or {}).get(talla, 0))
                if cantidad < 0:
                    raise self._error(
                        "INVALID_SOURCE_LINE",
                        "Una línea mayorista contiene cantidades inválidas.",
                        422,
                    )
                fila["cantidadesPorTalla"][talla] += cantidad
                aporte[talla] = cantidad
            fila["origenes"].append(
                {
                    "pedidoId": pedido.id,
                    "pedidoCodigo": pedido.codigo,
                    "lineaPedidoId": linea.id,
                    "clienteId": pedido.cliente_id,
                    "cantidadesPorTalla": aporte,
                }
            )

        mayorista = {
            (ref_id, color_id): {
                talla: int(fila["cantidadesPorTalla"][talla])
                for talla in TALLAS_PLAN
            }
            for (ref_id, color_id), fila in grupos.items()
        }
        snapshot = {
            "coleccionId": coleccion_id,
            "referencias": [
                {
                    **fila,
                    "totalUnidades": sum(fila["cantidadesPorTalla"].values()),
                }
                for _, fila in sorted(grupos.items())
            ],
        }
        return snapshot, mayorista

    def _construir_detalle_plan(
        self,
        mayorista: dict,
        proyecciones: list,
    ) -> list:
        propias = {}
        for proyeccion in proyecciones:
            llave = (proyeccion.referencia_id, proyeccion.color_id)
            fila = propias.setdefault(
                llave,
                {
                    "WEB": {t: 0 for t in TALLAS_PLAN},
                    "WHATSAPP": {t: 0 for t in TALLAS_PLAN},
                },
            )
            fila[proyeccion.canal][proyeccion.talla] = int(proyeccion.cantidad)

        llaves = set(mayorista) | set(propias)
        detalle = []
        for referencia_id, color_id in sorted(llaves):
            cantidades_mayoristas = mayorista.get(
                (referencia_id, color_id), {t: 0 for t in TALLAS_PLAN}
            )
            cantidades_propias = propias.get(
                (referencia_id, color_id),
                {
                    "WEB": {t: 0 for t in TALLAS_PLAN},
                    "WHATSAPP": {t: 0 for t in TALLAS_PLAN},
                },
            )
            for talla in TALLAS_PLAN:
                qty_mayorista = cantidades_mayoristas[talla]
                qty_web = cantidades_propias["WEB"][talla]
                qty_whatsapp = cantidades_propias["WHATSAPP"][talla]
                detalle.append(
                    {
                        "referenciaId": referencia_id,
                        "colorId": color_id,
                        "talla": talla,
                        "cantidadMayorista": qty_mayorista,
                        "cantidadPropiaWeb": qty_web,
                        "cantidadPropiaWhatsapp": qty_whatsapp,
                        "cantidadTotalPlaneada": (
                            qty_mayorista + qty_web + qty_whatsapp
                        ),
                    }
                )
        return detalle

    def _crear_plan_snapshot(
        self,
        coleccion,
        clave_idempotencia: str,
        motivo: str,
        usuario_id: int,
    ):
        request_hash = self._hash(
            {"coleccionId": coleccion.id, "motivo": motivo}
        )
        existente = self.repo.obtener_plan_snapshot_por_clave(
            clave_idempotencia
        )
        if existente is not None:
            if existente.hash_solicitud != request_hash:
                raise self._error(
                    "IDEMPOTENCY_CONFLICT",
                    "La clave ya se usó con datos diferentes.",
                    409,
                )
            return existente, True

        fuente, mayorista = self._consolidar_fuente_mayorista(coleccion.id)
        proyecciones = self.repo.proyecciones_coleccion(coleccion.id)
        detalle = self._construir_detalle_plan(mayorista, proyecciones)
        fuente_hash = self._hash(fuente)
        proyecciones_hash = self._hash(
            [
                {
                    "referenciaId": p.referencia_id,
                    "colorId": p.color_id,
                    "talla": p.talla,
                    "canal": p.canal,
                    "cantidad": int(p.cantidad),
                    "motivo": p.motivo,
                }
                for p in sorted(
                    proyecciones,
                    key=lambda x: (
                        x.referencia_id, x.color_id, x.talla, x.canal
                    ),
                )
            ]
        )

        anterior = self.repo.ultima_version_snapshot(coleccion.id)
        cerrada = (
            coleccion.estado == "COMPLETADA"
            or datetime.now(timezone.utc).date()
            > coleccion.fecha_cierre_preventa
        )
        estado = "CONGELADO" if cerrada else "VIGENTE"

        if (
            anterior is not None
            and anterior.consolidado_mayorista_hash == fuente_hash
            and anterior.hash_proyecciones == proyecciones_hash
            and anterior.estado == estado
        ):
            return anterior, True

        detalle_totales = {
            campo: sum(int(fila[campo]) for fila in detalle)
            for campo in (
                "cantidadMayorista",
                "cantidadPropiaWeb",
                "cantidadPropiaWhatsapp",
                "cantidadTotalPlaneada",
            )
        }
        plan = PlanProduccionColeccionSnapshot(
            coleccion_id=coleccion.id,
            numero_version=anterior.numero_version + 1 if anterior else 1,
            version_anterior_id=anterior.id if anterior else None,
            consolidado_mayorista_hash=fuente_hash,
            consolidado_mayorista_snapshot=fuente,
            detalle=detalle,
            hash_proyecciones=proyecciones_hash,
            estado=estado,
            total_mayorista=detalle_totales["cantidadMayorista"],
            total_propio_web=detalle_totales["cantidadPropiaWeb"],
            total_propio_whatsapp=detalle_totales["cantidadPropiaWhatsapp"],
            total_planeado=detalle_totales["cantidadTotalPlaneada"],
            motivo=motivo,
            clave_idempotencia=clave_idempotencia,
            hash_solicitud=request_hash,
            generado_por=usuario_id,
        )
        self.repo.guardar_plan_snapshot(plan)
        return plan, False

    def actualizar_proyeccion(
        self,
        coleccion_id: int,
        datos: dict,
        usuario_id: int,
    ) -> dict:
        coleccion = self.repo.obtener_coleccion(coleccion_id)
        if coleccion is None:
            raise self._error(
                "COLLECTION_NOT_FOUND",
                "La colección indicada no existe.",
                404,
            )

        plan_actual = self.repo.ultima_version_snapshot(coleccion_id)
        plan_congelado = bool(
            (plan_actual is not None and plan_actual.estado == "CONGELADO")
            or coleccion.estado == "COMPLETADA"
            or datetime.now(timezone.utc).date()
            > coleccion.fecha_cierre_preventa
        )
        self._autorizar(
            usuario_id,
            "CONFIGURAR_CONGELADO" if plan_congelado else "CONFIGURAR",
        )

        referencia_id = datos["referencia_id"]
        color_id = datos["color_id"]
        canal = datos["canal"].upper()
        motivo = datos["motivo"].strip()
        clave = datos["clave_idempotencia"].strip()
        cantidades = self._normalizar_cantidades(
            datos["cantidades_por_talla"]
        )

        if canal not in ("WEB", "WHATSAPP"):
            raise self._error(
                "INVALID_CHANNEL",
                "El canal debe ser WEB o WHATSAPP.",
                422,
            )
        if not motivo:
            raise self._error(
                "VALIDATION_ERROR",
                "Debes indicar el motivo de la proyección.",
                422,
            )
        if not clave:
            raise self._error(
                "VALIDATION_ERROR",
                "Debes indicar la clave de idempotencia.",
                422,
            )

        self._validar_referencia_color(
            coleccion_id,
            referencia_id,
            color_id,
        )

        hash_solicitud = self._hash(
            {
                "coleccionId": coleccion_id,
                "referenciaId": referencia_id,
                "colorId": color_id,
                "canal": canal,
                "motivo": motivo,
                "cantidadesPorTalla": cantidades,
            }
        )

        try:
            resultado = []
            for talla in TALLAS_PLAN:
                anterior = self.repo.obtener_proyeccion(
                    coleccion_id,
                    referencia_id,
                    color_id,
                    talla,
                    canal,
                )
                valor_anterior = anterior.cantidad if anterior else 0

                clave_talla = f"{clave}:{talla}"
                if len(clave_talla) > 100:
                    clave_talla = hashlib.sha256(
                        clave_talla.encode("utf-8")
                    ).hexdigest()
                existente = self.repo.historial_por_clave(clave_talla)
                if existente:
                    if existente.hash_solicitud != hash_solicitud:
                        raise self._error(
                            "IDEMPOTENCY_CONFLICT",
                            "La clave de idempotencia ya se usó con otros datos.",
                            409,
                        )
                    resultado.append(
                        {
                            "talla": talla,
                            "cantidad": existente.cantidad_nueva,
                        }
                    )
                    continue

                if anterior is None:
                    anterior = ProyeccionVentaLocal(
                        coleccion_id=coleccion_id,
                        referencia_id=referencia_id,
                        color_id=color_id,
                        talla=talla,
                        canal=canal,
                        cantidad=cantidades[talla],
                        motivo=motivo,
                        usuario_id=usuario_id,
                        actualizado_en=datetime.now(timezone.utc),
                    )
                    self.repo.guardar_proyeccion(anterior)
                else:
                    anterior.cantidad = cantidades[talla]
                    anterior.motivo = motivo
                    anterior.usuario_id = usuario_id
                    anterior.actualizado_en = datetime.now(timezone.utc)

                self.repo.guardar_historial(
                    ProyeccionVentaLocalHistorial(
                        proyeccion_id=anterior.id,
                        cantidad_anterior=valor_anterior,
                        cantidad_nueva=cantidades[talla],
                        motivo=motivo,
                        usuario_id=usuario_id,
                        clave_idempotencia=clave_talla,
                        hash_solicitud=hash_solicitud,
                    )
                )
                resultado.append(
                    {"talla": talla, "cantidad": cantidades[talla]}
                )

            plan_reversionado = None
            if plan_congelado:
                clave_plan = "HU17-CONG-" + hashlib.sha256(
                    clave.encode("utf-8")
                ).hexdigest()[:32]
                plan_reversionado, _ = self._crear_plan_snapshot(
                    coleccion=coleccion,
                    clave_idempotencia=clave_plan,
                    motivo=motivo,
                    usuario_id=usuario_id,
                )

            self.repo.guardar()
        except HTTPException:
            self.repo.deshacer()
            raise
        except IntegrityError as exc:
            self.repo.deshacer()
            raise self._error(
                "IDEMPOTENCY_CONFLICT",
                "La operación ya fue registrada con esa clave.",
                409,
            ) from exc
        except Exception:
            self.repo.deshacer()
            raise

        data_respuesta = {
            "coleccionId": coleccion_id,
            "referenciaId": referencia_id,
            "colorId": color_id,
            "canal": canal,
            "motivo": motivo,
            "cantidadesPorTalla": {
                fila["talla"]: fila["cantidad"] for fila in resultado
            },
            "total": sum(fila["cantidad"] for fila in resultado),
        }
        if plan_reversionado is not None:
            data_respuesta["versionPlanCreada"] = plan_reversionado.numero_version

        return {
            "success": True,
            "message": "Proyección de venta local actualizada correctamente.",
            "data": data_respuesta,
            "trace_id": str(uuid4()),
        }

    def generar_plan(
        self,
        coleccion_id: int,
        clave_idempotencia: str,
        motivo: str,
        usuario_id: int,
    ) -> dict:
        self._autorizar(usuario_id, "CONFIGURAR")
        coleccion = self.repo.obtener_coleccion(coleccion_id)
        if coleccion is None:
            raise self._error(
                "COLLECTION_NOT_FOUND",
                "La colección indicada no existe.",
                404,
            )

        motivo = motivo.strip()
        clave_idempotencia = clave_idempotencia.strip()
        if not motivo or not clave_idempotencia:
            raise self._error(
                "VALIDATION_ERROR",
                "Debes indicar el motivo y la clave de idempotencia.",
                422,
            )

        try:
            plan, duplicado = self._crear_plan_snapshot(
                coleccion=coleccion,
                clave_idempotencia=clave_idempotencia,
                motivo=motivo,
                usuario_id=usuario_id,
            )
            self.repo.guardar()
        except IntegrityError as exc:
            self.repo.deshacer()
            raise self._error(
                "IDEMPOTENCY_CONFLICT",
                "La clave ya se utilizó para generar un plan.",
                409,
            ) from exc
        except Exception:
            self.repo.deshacer()
            raise

        return self._respuesta_snapshot(plan, duplicado=duplicado)

    def consultar_plan(
        self,
        coleccion_id: int,
        version: int | None,
        usuario_id: int,
    ) -> dict:
        self._autorizar(usuario_id, "CONSULTAR")
        coleccion = self.repo.obtener_coleccion(coleccion_id)
        if coleccion is None:
            raise self._error(
                "COLLECTION_NOT_FOUND",
                "La colección indicada no existe.",
                404,
            )

        plan = (
            self.repo.obtener_version_snapshot(coleccion_id, version)
            if version is not None
            else self.repo.ultima_version_snapshot(coleccion_id)
        )
        if plan is None:
            raise self._error(
                "PLAN_NOT_FOUND",
                "La colección todavía no tiene una versión de plan.",
                404,
            )

        return self._respuesta_snapshot(plan, consultado=True)

    @staticmethod
    def _respuesta_snapshot(
        plan,
        duplicado: bool = False,
        consultado: bool = False,
    ) -> dict:
        return {
            "success": True,
            "message": (
                "El plan ya estaba registrado."
                if duplicado
                else (
                    "Plan de unidades consultado correctamente."
                    if consultado
                    else "Plan de unidades generado correctamente."
                )
            ),
            "data": {
                "coleccionId": plan.coleccion_id,
                "versionPlanId": plan.id,
                "versionPlan": plan.numero_version,
                "versionAnteriorId": plan.version_anterior_id,
                "versionConsolidadoMayorista": (
                    "HU16-" + plan.consolidado_mayorista_hash[:16]
                ),
                "versionConsolidadoMayoristaHash": (
                    plan.consolidado_mayorista_hash
                ),
                "consolidadoMayorista": plan.consolidado_mayorista_snapshot,
                "estado": plan.estado,
                "totalMayorista": plan.total_mayorista,
                "totalPropioWeb": plan.total_propio_web,
                "totalPropioWhatsapp": plan.total_propio_whatsapp,
                "totalPlaneado": plan.total_planeado,
                "detalle": plan.detalle,
                "duplicado": duplicado,
            },
            "trace_id": str(uuid4()),
        }
