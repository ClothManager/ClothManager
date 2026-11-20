
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.schemas import OrdenProduccionCrear
from app.core.database import get_db
from app.core.auth_dependencies import obtener_usuario_actual
from app.core.permisos import validar_permiso
from app.domain.usuario import Usuario
from app.repositories.produccion_repository import ProduccionRepository
from app.services.produccion_service import ProduccionService


router = APIRouter(
    prefix="/api/v1/produccion",
    tags=["Producción"],
)


def verificar_permiso_produccion(
    usuario: Usuario,
    db: Session,
    accion: str,
):
    validar_permiso(
        db=db,
        usuario_id=usuario.id,
        modulo="MOD-03",
        recurso="ORDEN_PRODUCCION",
        accion=accion,
    )


# ==========================================
# CREAR ORDEN DE PRODUCCIÓN
# ==========================================

@router.post("/ordenes", status_code=status.HTTP_201_CREATED)
def crear_orden(
    datos: OrdenProduccionCrear,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_produccion(usuario, db, "CREAR")

    repositorio = ProduccionRepository(db)
    servicio = ProduccionService(repositorio)

    orden = servicio.crear_orden(
        datos=datos.model_dump(),
        responsable_id=usuario.id,
    )

    return {
        "success": True,
        "mensaje": "Orden de producción creada correctamente",
        "data": {
            "id": orden.id,
            "codigo": orden.codigo,
            "tipo": orden.tipo,
            "prioridad": orden.prioridad,
            "estado": orden.estado,
            "cantidad_planificada": float(orden.cantidad_planificada),
            "cantidad_producida": float(orden.cantidad_producida),
            "responsable_id": orden.responsable_id,
        },
    }


# ==========================================
# LISTAR ÓRDENES DE PRODUCCIÓN
# ==========================================

@router.get("/ordenes")
def listar_ordenes(
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_produccion(usuario, db, "CONSULTAR")

    repositorio = ProduccionRepository(db)
    ordenes = repositorio.listar_ordenes()

    return {
        "success": True,
        "mensaje": "Órdenes consultadas correctamente",
        "data": [
            {
                "id": orden.id,
                "codigo": orden.codigo,
                "tipo": orden.tipo,
                "prioridad": orden.prioridad,
                "estado": orden.estado,
                "cantidad_planificada": float(orden.cantidad_planificada),
                "cantidad_producida": float(orden.cantidad_producida),
                "responsable_id": orden.responsable_id,
            }
            for orden in ordenes
        ],
    }


# ==========================================
# CONSULTAR UNA ORDEN
# ==========================================

@router.get("/ordenes/{orden_id}")
def consultar_orden(
    orden_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_produccion(usuario, db, "CONSULTAR")

    repositorio = ProduccionRepository(db)
    servicio = ProduccionService(repositorio)

    orden = servicio.obtener_orden(orden_id)
    lineas = repositorio.obtener_lineas(orden_id)

    return {
        "success": True,
        "mensaje": "Orden consultada correctamente",
        "data": {
            "id": orden.id,
            "codigo": orden.codigo,
            "tipo": orden.tipo,
            "prioridad": orden.prioridad,
            "estado": orden.estado,
            "cantidad_planificada": float(orden.cantidad_planificada),
            "cantidad_producida": float(orden.cantidad_producida),
            "responsable_id": orden.responsable_id,
            "lineas": [
                {
                    "id": linea.id,
                    "producto_id": linea.producto_id,
                    "variante_id": linea.variante_id,
                    "sku_snapshot": linea.sku_snapshot,
                    "cantidad_objetivo": float(linea.cantidad_objetivo),
                    "cantidad_buena": float(linea.cantidad_buena),
                    "cantidad_rechazada": float(linea.cantidad_rechazada),
                }
                for linea in lineas
            ],
        },
    }
