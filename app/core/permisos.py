
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.domain.usuario import (
    Permiso,
    Rol,
    RolPermiso,
    Usuario,
    UsuarioRol,
)


def validar_permiso(
    db: Session,
    usuario_id: int,
    modulo: str,
    recurso: str,
    accion: str,
) -> None:

    # 1. Verificar que el usuario exista y esté activo.
    usuario = db.get(Usuario, usuario_id)

    if usuario is None or usuario.estado != "ACTIVO":
        raise HTTPException(
            status_code=401,
            detail="El usuario no existe o está inactivo",
        )

    # 2. Comprobar si tiene asignado el rol SUPERADMINISTRADOR.
    es_superadministrador = (
        db.query(Rol.id)
        .join(
            UsuarioRol,
            UsuarioRol.rol_id == Rol.id,
        )
        .filter(
            UsuarioRol.usuario_id == usuario_id,
            Rol.codigo == "SUPERADMINISTRADOR",
            Rol.activo.is_(True),
        )
        .first()
    )

    # El superadministrador puede ejecutar cualquier acción
    # protegida mediante esta función.
    if es_superadministrador is not None:
        return

    # 3. Validación normal para los demás usuarios.
    permiso_asignado = (
        db.query(Permiso.id)
        .select_from(Usuario)
        .join(
            UsuarioRol,
            UsuarioRol.usuario_id == Usuario.id,
        )
        .join(
            Rol,
            Rol.id == UsuarioRol.rol_id,
        )
        .join(
            RolPermiso,
            RolPermiso.rol_id == Rol.id,
        )
        .join(
            Permiso,
            Permiso.id == RolPermiso.permiso_id,
        )
        .filter(
            Usuario.id == usuario_id,
            Usuario.estado == "ACTIVO",
            Rol.activo.is_(True),
            Permiso.activo.is_(True),
            Permiso.modulo == modulo.upper(),
            Permiso.recurso == recurso.upper(),
            Permiso.accion == accion.upper(),
        )
        .first()
    )

    if permiso_asignado is None:
        raise HTTPException(
            status_code=403,
            detail="El usuario no tiene permiso para realizar esta acción",
        )
