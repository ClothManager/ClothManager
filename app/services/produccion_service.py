
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException, status

from app.domain.produccion import (
    OrdenProduccion,
    OrdenProduccionLinea,
    OrdenHistorial,
)
from app.domain.usuario import Usuario
from app.repositories.produccion_repository import ProduccionRepository


class ProduccionService:

    def __init__(self, repositorio: ProduccionRepository):
        self.repositorio = repositorio

    def crear_orden(self, datos: dict, responsable_id: int):
        # Validar que el responsable exista y esté activo.
        responsable = self.repositorio.db.get(Usuario, responsable_id)

        if responsable is None or responsable.estado != "ACTIVO":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="El responsable no existe o está inactivo",
            )

        tipo = datos["tipo"].upper()
        cliente_maquila_id = datos.get("cliente_maquila_id")

        if tipo == "MAQUILA" and cliente_maquila_id is None:
            raise HTTPException(
                status_code=422,
                detail="El cliente es obligatorio para órdenes de maquila",
            )

        lineas = datos.get("lineas", [])

        if not lineas:
            raise HTTPException(
                status_code=422,
                detail="La orden debe contener al menos una línea",
            )

        cantidad_total = sum(
            (Decimal(str(linea["cantidad_objetivo"])) for linea in lineas),
            Decimal("0"),
        )

        # Código único para la orden.
        codigo = f"OP-{datetime.now(timezone.utc):%Y%m%d}-{uuid4().hex[:8].upper()}"

        orden = OrdenProduccion(
            codigo=codigo,
            tipo=tipo,
            coleccion_id=datos.get("coleccion_id"),
            cliente_maquila_id=cliente_maquila_id,
            pedido_origen_id=datos.get("pedido_origen_id"),
            prioridad=datos.get("prioridad", "NORMAL"),
            estado="BORRADOR",
            fecha_inicio_programada=datos.get("fecha_inicio_programada"),
            fecha_fin_programada=datos.get("fecha_fin_programada"),
            responsable_id=datos.get("responsable_id") or responsable_id,
            cantidad_planificada=cantidad_total,
            cantidad_producida=Decimal("0"),
            version=1,
            creado_por=responsable_id,
        )

        try:
            self.repositorio.agregar_orden(orden)

            for linea_datos in lineas:
                linea = OrdenProduccionLinea(
                    orden_id=orden.id,
                    producto_id=linea_datos["producto_id"],
                    variante_id=linea_datos["variante_id"],
                    sku_snapshot=linea_datos["sku_snapshot"].strip(),
                    cantidad_objetivo=Decimal(
                        str(linea_datos["cantidad_objetivo"])
                    ),
                    cantidad_buena=Decimal("0"),
                    cantidad_rechazada=Decimal("0"),
                    unidad_id=linea_datos.get("unidad_id"),
                    version=1,
                )

                self.repositorio.agregar_linea(linea)

            historial = OrdenHistorial(
                orden_id=orden.id,
                accion="CREAR_ORDEN",
                antes=None,
                despues={
                    "codigo": orden.codigo,
                    "tipo": orden.tipo,
                    "prioridad": orden.prioridad,
                    "estado": orden.estado,
                    "cantidad_planificada": str(cantidad_total),
                    "lineas": len(lineas),
                },
                actor_id=responsable_id,
                motivo="Creación de orden de producción",
            )

            self.repositorio.agregar_historial(historial)
            self.repositorio.guardar_cambios()

            return orden

        except Exception:
            self.repositorio.deshacer_cambios()
            raise

    def obtener_orden(self, orden_id: int):
        orden = self.repositorio.obtener_por_id(orden_id)

        if orden is None:
            raise HTTPException(
                status_code=404,
                detail="Orden de producción no encontrada",
            )

        return orden

    def listar_ordenes(self):
        return self.repositorio.listar_ordenes()
