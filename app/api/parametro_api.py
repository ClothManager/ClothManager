
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.schemas import (
    ColorActualizar,
    ColorCrear,
    ColorEstadoActualizar,
)
from app.core.auth_dependencies import obtener_usuario_actual
from app.core.database import get_db
from app.core.permisos import validar_permiso
from app.domain.usuario import Usuario
from app.repositories.parametro_repository import ParametroRepository
from app.services.parametro_service import ParametroService


router = APIRouter(
    prefix="/api/v1/parametros",
    tags=["Parámetros"],
)


def _error_parametro(
    codigo: str,
    message: str,
    codigo_http: int,
) -> HTTPException:
    return HTTPException(
        status_code=codigo_http,
        detail={
            "codigo": codigo,
            "message": message,
            "detalle": [],
        },
    )


def _autorizar_parametro(
    db: Session,
    usuario_id: int,
    recurso: str,
    accion: str,
) -> None:
    """
    Valida los permisos granulares para la administración
    de parámetros del sistema.

    El SUPERADMINISTRADOR conserva el acceso global
    mediante validar_permiso().
    """

    validar_permiso(
        db=db,
        usuario_id=usuario_id,
        modulo="MOD-10",
        recurso=recurso,
        accion=accion,
    )


def _representar_talla(talla) -> dict:
    return {
        "id": talla.id,
        "codigo": talla.codigo,
        "nombre": talla.nombre,
        "orden": talla.orden,
        "activo": talla.activo,
    }


def _representar_color(color) -> dict:
    return {
        "id": color.id,
        "codigo": color.codigo,
        "nombre": color.nombre,
        "activo": color.activo,
        "version": color.version,
    }


@router.get("/{tipo}")
def listar_parametros(
    tipo: str,
    buscar: str | None = None,
    activo: bool | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    tipo_normalizado = tipo.strip().upper()

    if tipo_normalizado not in ("TALLA", "COLOR"):
        raise _error_parametro(
            "PARAMETER_NOT_FOUND",
            f"El catálogo '{tipo}' no está disponible.",
            status.HTTP_404_NOT_FOUND,
        )

    recurso = (
        "TALLAS"
        if tipo_normalizado == "TALLA"
        else "COLORES"
    )

    _autorizar_parametro(
        db=db,
        usuario_id=usuario.id,
        recurso=recurso,
        accion="CONSULTAR",
    )

    servicio = ParametroService(ParametroRepository(db))

    if tipo_normalizado == "TALLA":
        registros, total = servicio.listar_tallas(
            buscar=buscar,
            activo=activo,
            page=page,
            page_size=page_size,
        )

        data = [
            _representar_talla(talla)
            for talla in registros
        ]

    else:
        registros, total = servicio.listar_colores(
            buscar=buscar,
            activo=activo,
            page=page,
            page_size=page_size,
        )

        data = [
            _representar_color(color)
            for color in registros
        ]

    return {
        "success": True,
        "message": "Consulta de parámetros exitosa",
        "data": data,
        "meta": {
            "page": page,
            "page_size": page_size,
            "total": total,
        },
        "trace_id": str(uuid4()),
    }


@router.get("/{tipo}/{registro_id}")
def consultar_parametro(
    tipo: str,
    registro_id: int,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    tipo_normalizado = tipo.strip().upper()

    if tipo_normalizado not in ("TALLA", "COLOR"):
        raise _error_parametro(
            "PARAMETER_NOT_FOUND",
            f"El catálogo '{tipo}' no está disponible.",
            status.HTTP_404_NOT_FOUND,
        )

    recurso = (
        "TALLAS"
        if tipo_normalizado == "TALLA"
        else "COLORES"
    )

    _autorizar_parametro(
        db=db,
        usuario_id=usuario.id,
        recurso=recurso,
        accion="CONSULTAR",
    )

    servicio = ParametroService(ParametroRepository(db))

    if tipo_normalizado == "TALLA":
        registro = servicio.consultar_talla(registro_id)
        data = _representar_talla(registro)

    else:
        registro = servicio.consultar_color(registro_id)
        data = _representar_color(registro)

    return {
        "success": True,
        "message": "Parámetro consultado correctamente",
        "data": data,
        "trace_id": str(uuid4()),
    }


@router.post(
    "/{tipo}",
    status_code=status.HTTP_201_CREATED,
)
def crear_parametro(
    tipo: str,
    datos: ColorCrear,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    tipo_normalizado = tipo.strip().upper()

    if tipo_normalizado == "TALLA":
        raise _error_parametro(
            "FIXED_CATALOG",
            "Las tallas son fijas y no se pueden crear ni modificar.",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    if tipo_normalizado != "COLOR":
        raise _error_parametro(
            "PARAMETER_NOT_FOUND",
            f"El catálogo '{tipo}' no está disponible.",
            status.HTTP_404_NOT_FOUND,
        )

    _autorizar_parametro(
        db=db,
        usuario_id=usuario.id,
        recurso="COLORES",
        accion="CREAR",
    )

    servicio = ParametroService(ParametroRepository(db))

    color, trace_id = servicio.crear_color(
        datos=datos.model_dump(),
        responsable_id=usuario.id,
    )

    return {
        "success": True,
        "message": "Color creado correctamente",
        "data": _representar_color(color),
        "trace_id": trace_id,
    }


@router.patch("/{tipo}/{registro_id}")
def actualizar_parametro(
    tipo: str,
    registro_id: int,
    datos: ColorActualizar,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    tipo_normalizado = tipo.strip().upper()

    if tipo_normalizado == "TALLA":
        raise _error_parametro(
            "FIXED_CATALOG",
            "Las tallas son fijas y no se pueden modificar.",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    if tipo_normalizado != "COLOR":
        raise _error_parametro(
            "PARAMETER_NOT_FOUND",
            f"El catálogo '{tipo}' no está disponible.",
            status.HTTP_404_NOT_FOUND,
        )

    _autorizar_parametro(
        db=db,
        usuario_id=usuario.id,
        recurso="COLORES",
        accion="MODIFICAR",
    )

    servicio = ParametroService(ParametroRepository(db))

    color, trace_id = servicio.actualizar_color(
        color_id=registro_id,
        datos=datos.model_dump(),
        responsable_id=usuario.id,
    )

    return {
        "success": True,
        "message": "Color actualizado correctamente",
        "data": _representar_color(color),
        "trace_id": trace_id,
    }


@router.patch("/{tipo}/{registro_id}/estado")
def cambiar_estado_parametro(
    tipo: str,
    registro_id: int,
    datos: ColorEstadoActualizar,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    tipo_normalizado = tipo.strip().upper()

    if tipo_normalizado == "TALLA":
        raise _error_parametro(
            "FIXED_CATALOG",
            "Las tallas son fijas y no se pueden activar, inactivar ni eliminar.",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    if tipo_normalizado != "COLOR":
        raise _error_parametro(
            "PARAMETER_NOT_FOUND",
            f"El catálogo '{tipo}' no está disponible.",
            status.HTTP_404_NOT_FOUND,
        )

    accion_permiso = (
        "ACTIVAR"
        if datos.activo
        else "INACTIVAR"
    )

    _autorizar_parametro(
        db=db,
        usuario_id=usuario.id,
        recurso="COLORES",
        accion=accion_permiso,
    )

    servicio = ParametroService(ParametroRepository(db))

    color, trace_id = servicio.cambiar_estado_color(
        color_id=registro_id,
        datos=datos.model_dump(),
        responsable_id=usuario.id,
    )

    accion_mensaje = (
        "activado"
        if datos.activo
        else "inactivado"
    )

    return {
        "success": True,
        "message": f"Color {accion_mensaje} correctamente",
        "data": _representar_color(color),
        "trace_id": trace_id,
    }
