
import uuid

from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.schemas import (
    OrdenProduccionCrear,
    CambiarPrioridadRequest,
    ProgramarOrdenRequest,
    CancelarOrdenRequest,
    ProveedorInsumoCrear,
    ProveedorInsumoActualizar,
    OrdenCompraInsumoCrear,
    AprobarOrdenCompraRequest,
    EnviarOrdenCompraRequest,
    CancelarOrdenCompraRequest,
    RecepcionInsumoCrear,
    BodegaCrear,
    BodegaActualizar,
    EtapaRegistroCrear,
    EtapaRegistroRespuesta,
    CerrarEtapaRequest,
    ReabrirEtapaRequest,
)

from app.core.database import get_db
from app.core.auth_dependencies import obtener_usuario_actual
from app.core.permisos import validar_permiso

from app.domain.usuario import Usuario

from app.repositories.produccion_repository import ProduccionRepository
from app.repositories.compras_repository import ComprasRepository
from app.services.produccion_service import ProduccionService
from app.services.compras_service import ComprasService


router = APIRouter(
    prefix="/api/v1/produccion",
    tags=["Producción"],
)


# =====================================================
# UTILIDADES Y PERMISOS
# =====================================================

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


def verificar_permiso_compras(
    usuario: Usuario,
    db: Session,
    recurso: str,
    accion: str,
):
    validar_permiso(
        db=db,
        usuario_id=usuario.id,
        modulo="MOD-03",
        recurso=recurso,
        accion=accion,
    )


def respuesta_compra(mensaje: str, data, codigo: int = 200):
    return {
        "success": True,
        "mensaje": mensaje,
        "data": data,
        "trace_id": str(uuid.uuid4()),
    }


def serializar_proveedor(proveedor):
    documento = proveedor.numero_documento or ""

    if len(documento) > 4:
        documento_visible = (
            "*" * (len(documento) - 4) + documento[-4:]
        )
    else:
        documento_visible = "*" * len(documento)

    return {
        "id": proveedor.id,
        "codigo": proveedor.codigo,
        "tipo_documento": proveedor.tipo_documento,
        "numero_documento": documento_visible,
        "nombre": proveedor.nombre,
        "contacto": proveedor.contacto,
        "email": proveedor.email,
        "telefono": proveedor.telefono,
        "pais": proveedor.pais,
        "direccion": proveedor.direccion,
        "condiciones_pago": proveedor.condiciones_pago,
        "estado": proveedor.estado,
        "version": proveedor.version,
    }


def serializar_orden(orden):
    return {
        "id": orden.id,
        "codigo": orden.codigo,
        "proveedor_id": orden.proveedor_id,
        "estado": orden.estado,
        "moneda": orden.moneda,
        "fecha_solicitud": orden.fecha_solicitud,
        "fecha_requerida": orden.fecha_requerida,
        "subtotal": str(orden.subtotal),
        "total": str(orden.total),
        "solicitada_por": orden.solicitada_por,
        "aprobada_por": orden.aprobada_por,
        "aprobada_en": orden.aprobada_en,
        "enviada_en": orden.enviada_en,
        "version": orden.version,
    }


def serializar_recepcion(recepcion):
    return {
        "id": recepcion.id,
        "orden_id": recepcion.orden_id,
        "bodega_id": recepcion.bodega_id,
        "event_id": recepcion.event_id,
        "proveedor_documento": recepcion.proveedor_documento,
        "fecha_recepcion": recepcion.fecha_recepcion,
        "recibida_por": recepcion.recibida_por,
        "observacion": recepcion.observacion,
        "estado": recepcion.estado,
    }


# =====================================================
# SERIALIZADORES HU-026 - BODEGAS E INVENTARIO
# =====================================================

def serializar_bodega(bodega):
    return {
        "id": bodega.id,
        "codigo": bodega.codigo,
        "nombre": bodega.nombre,
        "ubicacion": bodega.ubicacion,
        "estado": bodega.estado,
        "creado_por": bodega.creado_por,
        "creado_en": bodega.creado_en,
        "actualizado_en": bodega.actualizado_en,
    }


def serializar_existencia(existencia):
    return {
        "id": existencia.id,
        "bodega_id": existencia.bodega_id,
        "insumo_id": existencia.insumo_id,
        "unidad_medida_id": existencia.unidad_medida_id,
        "cantidad_disponible": str(existencia.cantidad_disponible),
        "actualizado_en": existencia.actualizado_en,
    }


def serializar_movimiento_bodega(movimiento):
    return {
        "id": movimiento.id,
        "tipo_movimiento": movimiento.tipo_movimiento,
        "orden_id": movimiento.orden_id,
        "recepcion_id": movimiento.recepcion_id,
        "recepcion_linea_id": movimiento.recepcion_linea_id,
        "insumo_id": movimiento.insumo_id,
        "bodega_id": movimiento.bodega_id,
        "cantidad": str(movimiento.cantidad),
        "unidad_medida_id": movimiento.unidad_medida_id,
        "fecha_hora": movimiento.fecha_hora,
        "usuario_id": movimiento.usuario_id,
    }


# =====================================================
# HU-027 - PRODUCCIÓN
# =====================================================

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


@router.post("/ordenes/{orden_id}/prioridad")
def cambiar_prioridad(
    orden_id: int,
    datos: CambiarPrioridadRequest,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_produccion(usuario, db, "PRIORIZAR")

    servicio = ProduccionService(ProduccionRepository(db))

    orden = servicio.cambiar_prioridad(
        orden_id=orden_id,
        nueva_prioridad=datos.prioridad,
        responsable_id=usuario.id,
        motivo=datos.motivo,
    )

    return {
        "success": True,
        "mensaje": "Prioridad actualizada correctamente",
        "data": {
            "id": orden.id,
            "codigo": orden.codigo,
            "prioridad": orden.prioridad,
            "estado": orden.estado,
            "version": orden.version,
        },
    }


@router.post("/ordenes/{orden_id}/programacion")
def programar_orden(
    orden_id: int,
    datos: ProgramarOrdenRequest,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_produccion(usuario, db, "PROGRAMAR")

    servicio = ProduccionService(ProduccionRepository(db))

    orden = servicio.programar_orden(
        orden_id=orden_id,
        fecha_inicio=datos.fecha_inicio,
        fecha_fin=datos.fecha_fin,
        responsable_id=usuario.id,
        motivo=datos.motivo,
    )

    return {
        "success": True,
        "mensaje": "Fechas de programación registradas",
        "data": {
            "id": orden.id,
            "codigo": orden.codigo,
            "estado": orden.estado,
            "fecha_inicio_programada": orden.fecha_inicio_programada,
            "fecha_fin_programada": orden.fecha_fin_programada,
            "version": orden.version,
        },
        "advertencia": (
            "La capacidad del taller y la disponibilidad de materiales "
            "aún no han sido verificadas."
        ),
    }


@router.post("/ordenes/{orden_id}/cancelar")
def cancelar_orden(
    orden_id: int,
    datos: CancelarOrdenRequest,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_produccion(usuario, db, "CANCELAR")

    servicio = ProduccionService(ProduccionRepository(db))

    orden = servicio.cancelar_orden(
        orden_id=orden_id,
        responsable_id=usuario.id,
        motivo=datos.motivo,
    )

    return {
        "success": True,
        "mensaje": "Orden cancelada correctamente",
        "data": {
            "id": orden.id,
            "codigo": orden.codigo,
            "estado": orden.estado,
            "motivo_cancelacion": orden.motivo_cancelacion,
            "cantidad_producida": float(orden.cantidad_producida),
            "version": orden.version,
        },
    }


# =====================================================
# HU-028 - EJECUCIÓN Y CONTROL DE ETAPAS
# =====================================================

def serializar_etapa(etapa):
    return {
        "id": etapa.id,
        "linea_id": etapa.linea_id,
        "etapa": etapa.etapa,
        "secuencia": etapa.secuencia,
        "responsable_id": etapa.responsable_id,
        "taller_id": etapa.taller_id,
        "fecha_inicio_programada": etapa.fecha_inicio_programada,
        "fecha_fin_programada": etapa.fecha_fin_programada,
        "capacidad_asignada": (
            str(etapa.capacidad_asignada)
            if etapa.capacidad_asignada is not None else None
        ),
        "estado": etapa.estado,
        "version": etapa.version,
    }


def verificar_etapa_pertenece_a_orden(servicio, orden_id: int, etapa_id: int):
    etapas = servicio.listar_etapas_orden(orden_id=orden_id)
    etapa = next((item for item in etapas if item.id == etapa_id), None)
    if etapa is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="La etapa no existe o no pertenece a la orden indicada.",
        )
    return etapa


@router.get("/ordenes/{orden_id}/etapas")
def listar_etapas_orden(
    orden_id: int,
    estado: str | None = Query(default=None, max_length=30),
    etapa: str | None = Query(default=None, max_length=30),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_produccion(usuario, db, "CONSULTAR")
    servicio = ProduccionService(ProduccionRepository(db))
    etapas = servicio.listar_etapas_orden(orden_id, estado=estado, etapa=etapa)
    return {
        "success": True,
        "mensaje": "Etapas de producción consultadas correctamente",
        "data": [serializar_etapa(item) for item in etapas],
        "trace_id": str(uuid.uuid4()),
    }


@router.post(
    "/ordenes/{orden_id}/etapas/{etapa_id}/registros",
    status_code=status.HTTP_201_CREATED,
)
def registrar_ejecucion_etapa(
    orden_id: int,
    etapa_id: int,
    datos: EtapaRegistroCrear,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_produccion(usuario, db, "REGISTRAR_ETAPA")
    servicio = ProduccionService(ProduccionRepository(db))
    verificar_etapa_pertenece_a_orden(servicio, orden_id, etapa_id)
    registro = servicio.registrar_ejecucion_etapa(
        etapa_programacion_id=etapa_id,
        datos=datos,
        actor_id=usuario.id,
        trace_id=str(uuid.uuid4()),
    )
    respuesta = EtapaRegistroRespuesta.model_validate(registro)
    return {
        "success": True,
        "mensaje": "Ejecución de etapa registrada correctamente",
        "data": respuesta.model_dump(mode="json"),
        "trace_id": registro.trace_id,
    }


@router.get("/ordenes/{orden_id}/etapas/{etapa_id}/registros")
def listar_registros_etapa(
    orden_id: int,
    etapa_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_produccion(usuario, db, "CONSULTAR")
    servicio = ProduccionService(ProduccionRepository(db))
    verificar_etapa_pertenece_a_orden(servicio, orden_id, etapa_id)
    registros = servicio.listar_registros_etapa(etapa_id)
    return {
        "success": True,
        "mensaje": "Registros de ejecución consultados correctamente",
        "data": [
            EtapaRegistroRespuesta.model_validate(item).model_dump(mode="json")
            for item in registros
        ],
        "trace_id": str(uuid.uuid4()),
    }


@router.post("/ordenes/{orden_id}/etapas/{etapa_id}/cerrar")
def cerrar_etapa(
    orden_id: int,
    etapa_id: int,
    datos: CerrarEtapaRequest,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_produccion(usuario, db, "CERRAR_ETAPA")
    servicio = ProduccionService(ProduccionRepository(db))
    verificar_etapa_pertenece_a_orden(servicio, orden_id, etapa_id)
    etapa = servicio.cerrar_etapa(
        etapa_programacion_id=etapa_id,
        actor_id=usuario.id,
        motivo=datos.motivo,
        trace_id=str(uuid.uuid4()),
    )
    return {
        "success": True,
        "mensaje": "Etapa cerrada correctamente",
        "data": serializar_etapa(etapa),
        "trace_id": str(uuid.uuid4()),
    }


@router.post("/ordenes/{orden_id}/etapas/{etapa_id}/reabrir")
def reabrir_etapa(
    orden_id: int,
    etapa_id: int,
    datos: ReabrirEtapaRequest,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    # La autorización se valida en el servidor; nunca se recibe es_supervisor
    # desde el cuerpo de la petición.
    verificar_permiso_produccion(usuario, db, "REABRIR_ETAPA")
    servicio = ProduccionService(ProduccionRepository(db))
    verificar_etapa_pertenece_a_orden(servicio, orden_id, etapa_id)
    etapa = servicio.reabrir_etapa(
        etapa_programacion_id=etapa_id,
        actor_id=usuario.id,
        motivo=datos.motivo,
        es_supervisor=True,
        trace_id=str(uuid.uuid4()),
    )
    return {
        "success": True,
        "mensaje": "Etapa reabierta correctamente",
        "data": serializar_etapa(etapa),
        "trace_id": str(uuid.uuid4()),
    }


@router.get("/ordenes/{orden_id}/avance")
def consultar_avance_orden(
    orden_id: int,
    por: str = Query(default="variante", pattern="^variante$"),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_produccion(usuario, db, "CONSULTAR")
    servicio = ProduccionService(ProduccionRepository(db))
    avance = servicio.obtener_avance_orden(orden_id)
    return {
        "success": True,
        "mensaje": "Avance de producción consultado correctamente",
        "por": por,
        "data": [
            {clave: (str(valor) if hasattr(valor, "as_tuple") else valor)
             for clave, valor in item.items()}
            for item in avance
        ],
        "trace_id": str(uuid.uuid4()),
    }


# =====================================================
# HU-026 - PROVEEDORES DE INSUMOS
# =====================================================

def obtener_compras_service(db: Session) -> ComprasService:
    """Construye el servicio de compras con su repositorio."""
    repositorio = ComprasRepository(db)
    return ComprasService(repositorio)


@router.post(
    "/proveedores-insumos",
    status_code=status.HTTP_201_CREATED,
)
def crear_proveedor_insumo(
    datos: ProveedorInsumoCrear,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(
        usuario, db, "PROVEEDOR_INSUMO", "CREAR"
    )

    servicio = obtener_compras_service(db)
    proveedor = servicio.crear_proveedor(
        datos=datos,
        usuario_id=usuario.id,
    )

    return respuesta_compra(
        "Proveedor creado correctamente",
        serializar_proveedor(proveedor),
        201,
    )


@router.get("/proveedores-insumos")
def listar_proveedores_insumos(
    estado: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(
        usuario, db, "PROVEEDOR_INSUMO", "CONSULTAR"
    )

    resultado = obtener_compras_service(db).listar_proveedores(
        estado=estado,
        page=page,
        page_size=page_size,
    )

    return {
        "success": True,
        "mensaje": "Proveedores consultados correctamente",
        "data": [
            serializar_proveedor(item)
            for item in resultado["items"]
        ],
        "meta": {
            "total": resultado["total"],
            "page": resultado["page"],
            "page_size": resultado["page_size"],
        },
        "trace_id": str(uuid.uuid4()),
    }


@router.patch("/proveedores-insumos/{proveedor_id}")
def actualizar_proveedor_insumo(
    proveedor_id: int,
    datos: ProveedorInsumoActualizar,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(
        usuario, db, "PROVEEDOR_INSUMO", "ACTUALIZAR"
    )

    proveedor = obtener_compras_service(db).actualizar_proveedor(
        proveedor_id=proveedor_id,
        datos=datos,
        usuario_id=usuario.id,
    )

    return respuesta_compra(
        "Proveedor actualizado correctamente",
        serializar_proveedor(proveedor),
    )


# =====================================================
# HU-026 - ÓRDENES DE COMPRA
# =====================================================

@router.post(
    "/ordenes-compra-insumos",
    status_code=status.HTTP_201_CREATED,
)
def crear_orden_compra_insumo(
    datos: OrdenCompraInsumoCrear,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(
        usuario, db, "ORDEN_COMPRA_INSUMO", "CREAR"
    )

    orden = obtener_compras_service(db).crear_orden(
        datos=datos,
        usuario_id=usuario.id,
    )

    return respuesta_compra(
        "Orden de compra creada correctamente",
        serializar_orden(orden),
        201,
    )


@router.get("/ordenes-compra-insumos")
def listar_ordenes_compra_insumos(
    proveedor_id: int | None = Query(default=None, gt=0),
    estado: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(
        usuario, db, "ORDEN_COMPRA_INSUMO", "CONSULTAR"
    )

    resultado = obtener_compras_service(db).listar_ordenes(
        proveedor_id=proveedor_id,
        estado=estado,
        page=page,
        page_size=page_size,
    )

    return {
        "success": True,
        "mensaje": "Órdenes de compra consultadas correctamente",
        "data": [
            serializar_orden(item)
            for item in resultado["items"]
        ],
        "meta": {
            "total": resultado["total"],
            "page": resultado["page"],
            "page_size": resultado["page_size"],
        },
        "trace_id": str(uuid.uuid4()),
    }


@router.get("/ordenes-compra-insumos/{orden_id}")
def consultar_orden_compra_insumo(
    orden_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(
        usuario, db, "ORDEN_COMPRA_INSUMO", "CONSULTAR"
    )

    resultado = obtener_compras_service(db).obtener_orden(orden_id)

    return {
        "success": True,
        "mensaje": "Orden de compra consultada correctamente",
        "data": {
            "orden": serializar_orden(resultado["orden"]),
            "lineas": [
                {
                    "id": linea.id,
                    "insumo_id": linea.insumo_id,
                    "codigo_snapshot": linea.codigo_snapshot,
                    "nombre_snapshot": linea.nombre_snapshot,
                    "unidad_id": linea.unidad_id,
                    "cantidad_ordenada": str(linea.cantidad_ordenada),
                    "cantidad_recibida": str(linea.cantidad_recibida),
                    "costo_unitario": str(linea.costo_unitario),
                    "subtotal": str(linea.subtotal),
                }
                for linea in resultado["lineas"]
            ],
        },
        "trace_id": str(uuid.uuid4()),
    }


@router.post("/ordenes-compra-insumos/{orden_id}/solicitar-aprobacion")
def solicitar_aprobacion_orden_compra_insumo(
    orden_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(
        usuario, db, "ORDEN_COMPRA_INSUMO", "SOLICITAR_APROBACION"
    )

    orden = obtener_compras_service(db).solicitar_aprobacion(
        orden_id=orden_id,
        usuario_id=usuario.id,
    )

    return respuesta_compra(
        "Orden de compra enviada a aprobación correctamente",
        serializar_orden(orden),
    )


@router.post("/ordenes-compra-insumos/{orden_id}/aprobar")
def aprobar_orden_compra_insumo(
    orden_id: int,
    datos: AprobarOrdenCompraRequest,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(
        usuario, db, "ORDEN_COMPRA_INSUMO", "APROBAR"
    )

    orden = obtener_compras_service(db).aprobar_orden(
        orden_id=orden_id,
        usuario_id=usuario.id,
        motivo=datos.motivo,
    )

    return respuesta_compra(
        "Orden de compra aprobada correctamente",
        serializar_orden(orden),
    )


@router.post("/ordenes-compra-insumos/{orden_id}/enviar")
def enviar_orden_compra_insumo(
    orden_id: int,
    datos: EnviarOrdenCompraRequest,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(
        usuario, db, "ORDEN_COMPRA_INSUMO", "ENVIAR"
    )

    orden = obtener_compras_service(db).enviar_orden(
        orden_id=orden_id,
        usuario_id=usuario.id,
        motivo=datos.motivo,
    )

    return respuesta_compra(
        "Orden de compra enviada correctamente",
        serializar_orden(orden),
    )


@router.post("/ordenes-compra-insumos/{orden_id}/cancelar")
def cancelar_orden_compra_insumo(
    orden_id: int,
    datos: CancelarOrdenCompraRequest,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(
        usuario, db, "ORDEN_COMPRA_INSUMO", "CANCELAR"
    )

    orden = obtener_compras_service(db).cancelar_orden(
        orden_id=orden_id,
        usuario_id=usuario.id,
        motivo=datos.motivo,
    )

    return respuesta_compra(
        "Orden de compra cancelada correctamente",
        serializar_orden(orden),
    )


# =====================================================
# HU-026 - RECEPCIÓN DE INSUMOS
# =====================================================

@router.post(
    "/ordenes-compra-insumos/{orden_id}/recepciones",
    status_code=status.HTTP_201_CREATED,
)
def registrar_recepcion_insumos(
    orden_id: int,
    datos: RecepcionInsumoCrear,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(
        usuario, db, "RECEPCION_INSUMO", "RECIBIR"
    )

    if datos.orden_id != orden_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El orden_id del cuerpo no coincide con la URL.",
        )

    recepcion = obtener_compras_service(db).registrar_recepcion(
        datos=datos,
        usuario_id=usuario.id,
    )

    return respuesta_compra(
        "Recepción registrada y enviada a la cola de integración de inventario.",
        serializar_recepcion(recepcion),
        201,
    )


@router.get("/recepciones-insumos")
def listar_recepciones_insumos(
    proveedor_id: int | None = Query(default=None, gt=0),
    estado: str | None = None,
    desde: datetime | None = None,
    hasta: datetime | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(
        usuario, db, "RECEPCION_INSUMO", "CONSULTAR"
    )

    resultado = obtener_compras_service(db).listar_recepciones(
        proveedor_id=proveedor_id,
        estado=estado,
        desde=desde,
        hasta=hasta,
        page=page,
        page_size=page_size,
    )

    return {
        "success": True,
        "mensaje": "Recepciones consultadas correctamente",
        "data": [
            serializar_recepcion(item)
            for item in resultado["items"]
        ],
        "meta": {
            "total": resultado["total"],
            "page": resultado["page"],
            "page_size": resultado["page_size"],
        },
        "trace_id": str(uuid.uuid4()),
    }


@router.get("/recepciones-insumos/{recepcion_id}")
def consultar_recepcion_insumo(
    recepcion_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(
        usuario, db, "RECEPCION_INSUMO", "CONSULTAR"
    )

    resultado = obtener_compras_service(db).obtener_recepcion(
        recepcion_id
    )
    recepcion = resultado["recepcion"]

    return {
        "success": True,
        "mensaje": "Recepción consultada correctamente",
        "data": {
            "recepcion": serializar_recepcion(recepcion),
            "lineas": [
                {
                    "id": linea.id,
                    "orden_linea_id": linea.orden_linea_id,
                    "cantidad_recibida": str(linea.cantidad_recibida),
                    "cantidad_aceptada": str(linea.cantidad_aceptada),
                    "cantidad_cuarentena": str(linea.cantidad_cuarentena),
                    "diferencia": linea.diferencia,
                    "motivo": linea.motivo,
                    "lote": linea.lote,
                }
                for linea in resultado["lineas"]
            ],
        },
        "trace_id": str(uuid.uuid4()),
    }


# =====================================================
# HU-026 - HISTORIAL DE COMPRAS
# =====================================================

@router.get("/compras/{entidad}/{entidad_id}/historial")
def consultar_historial_compras(
    entidad: str,
    entidad_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(
        usuario, db, "ORDEN_COMPRA_INSUMO", "CONSULTAR"
    )

    historial = obtener_compras_service(db).consultar_historial(
        entidad=entidad,
        entidad_id=entidad_id,
    )

    return {
        "success": True,
        "mensaje": "Historial consultado correctamente",
        "data": [
            {
                "id": item.id,
                "entidad": item.entidad,
                "entidad_id": item.entidad_id,
                "accion": item.accion,
                "antes": item.antes,
                "despues": item.despues,
                "actor_id": item.actor_id,
                "motivo": item.motivo,
                "fecha": item.fecha,
            }
            for item in historial
        ],
        "trace_id": str(uuid.uuid4()),
    }

# =====================================================
# HU-026 - INTEGRACIÓN DE COMPRAS CON INVENTARIO
# =====================================================

@router.post("/compras/procesar-eventos-outbox")
def procesar_eventos_outbox(
    limite: int = Query(default=100, ge=1, le=100),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    """
    Procesa los eventos pendientes de integración de recepciones
    de compras con el inventario.
    """
    verificar_permiso_compras(
        usuario,
        db,
        "RECEPCION_INSUMO",
        "RECIBIR",
    )

    servicio = obtener_compras_service(db)
    resultado = servicio.procesar_eventos_pendientes(
        limite=limite,
    )

    return {
        "success": True,
        "mensaje": "Procesamiento de eventos Outbox ejecutado.",
        "data": resultado,
        "trace_id": str(uuid.uuid4()),
    }



# =====================================================
# HU-026 - GESTIÓN DE BODEGAS
# =====================================================

@router.post(
    "/bodegas",
    status_code=status.HTTP_201_CREATED,
)
def crear_bodega(
    datos: BodegaCrear,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(usuario, db, "BODEGA", "CREAR")

    bodega = obtener_compras_service(db).crear_bodega(
        datos=datos,
        usuario_id=usuario.id,
    )

    return respuesta_compra(
        "Bodega creada correctamente",
        serializar_bodega(bodega),
        201,
    )


@router.get("/bodegas")
def listar_bodegas(
    estado: str | None = Query(default=None, max_length=20),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(usuario, db, "BODEGA", "CONSULTAR")

    resultado = obtener_compras_service(db).listar_bodegas(
        estado=estado,
        page=page,
        page_size=page_size,
    )

    return {
        "success": True,
        "mensaje": "Bodegas consultadas correctamente",
        "data": [serializar_bodega(item) for item in resultado["items"]],
        "meta": {
            "total": resultado["total"],
            "page": resultado["page"],
            "page_size": resultado["page_size"],
        },
        "trace_id": str(uuid.uuid4()),
    }


@router.get("/bodegas/{bodega_id}")
def consultar_bodega(
    bodega_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(usuario, db, "BODEGA", "CONSULTAR")

    bodega = obtener_compras_service(db).obtener_bodega(bodega_id)

    return respuesta_compra(
        "Bodega consultada correctamente",
        serializar_bodega(bodega),
    )


@router.patch("/bodegas/{bodega_id}")
def actualizar_bodega(
    bodega_id: int,
    datos: BodegaActualizar,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(usuario, db, "BODEGA", "ACTUALIZAR")

    bodega = obtener_compras_service(db).actualizar_bodega(
        bodega_id=bodega_id,
        datos=datos,
        usuario_id=usuario.id,
    )

    return respuesta_compra(
        "Bodega actualizada correctamente",
        serializar_bodega(bodega),
    )


@router.patch("/bodegas/{bodega_id}/desactivar")
def desactivar_bodega(
    bodega_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(usuario, db, "BODEGA", "DESACTIVAR")

    bodega = obtener_compras_service(db).desactivar_bodega(
        bodega_id=bodega_id,
        usuario_id=usuario.id,
    )

    return respuesta_compra(
        "Bodega desactivada correctamente",
        serializar_bodega(bodega),
    )


# =====================================================
# HU-026 - EXISTENCIAS DE INSUMOS
# =====================================================

@router.get("/existencias-insumos")
def listar_existencias_insumos(
    bodega_id: int | None = Query(default=None, gt=0),
    insumo_id: int | None = Query(default=None, gt=0),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(usuario, db, "EXISTENCIA_INSUMO", "CONSULTAR")

    resultado = obtener_compras_service(db).listar_existencias(
        bodega_id=bodega_id,
        insumo_id=insumo_id,
        page=page,
        page_size=page_size,
    )

    return {
        "success": True,
        "mensaje": "Existencias consultadas correctamente",
        "data": [
            serializar_existencia(item)
            for item in resultado["items"]
        ],
        "meta": {
            "total": resultado["total"],
            "page": resultado["page"],
            "page_size": resultado["page_size"],
        },
        "trace_id": str(uuid.uuid4()),
    }


@router.get("/bodegas/{bodega_id}/existencias")
def listar_existencias_bodega(
    bodega_id: int,
    insumo_id: int | None = Query(default=None, gt=0),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(usuario, db, "EXISTENCIA_INSUMO", "CONSULTAR")

    resultado = obtener_compras_service(db).listar_existencias(
        bodega_id=bodega_id,
        insumo_id=insumo_id,
        page=page,
        page_size=page_size,
    )

    return {
        "success": True,
        "mensaje": "Existencias de la bodega consultadas correctamente",
        "data": [
            serializar_existencia(item)
            for item in resultado["items"]
        ],
        "meta": {
            "total": resultado["total"],
            "page": resultado["page"],
            "page_size": resultado["page_size"],
        },
        "trace_id": str(uuid.uuid4()),
    }


# =====================================================
# HU-026 - MOVIMIENTOS DE INVENTARIO DE COMPRAS
# =====================================================

@router.get("/movimientos-bodega-compras")
def listar_movimientos_bodega_compras(
    bodega_id: int | None = Query(default=None, gt=0),
    insumo_id: int | None = Query(default=None, gt=0),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    verificar_permiso_compras(usuario, db, "MOVIMIENTO_BODEGA", "CONSULTAR")

    repositorio = ComprasRepository(db)
    movimientos = repositorio.listar_movimientos_bodega(
        bodega_id=bodega_id,
        insumo_id=insumo_id,
        page=page,
        page_size=page_size,
    )

    return {
        "success": True,
        "mensaje": "Movimientos de bodega consultados correctamente",
        "data": [
            serializar_movimiento_bodega(item)
            for item in movimientos
        ],
        "meta": {
            "page": page,
            "page_size": page_size,
            "cantidad_devuelta": len(movimientos),
        },
        "trace_id": str(uuid.uuid4()),
    }
