
from datetime import datetime, timezone

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import leer_token_acceso
from app.domain.usuario import Usuario
from app.repositories.autenticacion_repository import AutenticacionRepository


bearer = HTTPBearer(auto_error=False)


def obtener_usuario_actual(
    credenciales: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> Usuario:
    error_no_autenticado = HTTPException(
        status_code=401,
        detail="Autenticación requerida o sesión inválida",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # 1. Verificar que se haya enviado el token Bearer.
    if credenciales is None:
        raise error_no_autenticado

    # 2. Validar el JWT y extraer los identificadores.
    try:
        contenido = leer_token_acceso(credenciales.credentials)

        usuario_id = int(contenido["sub"])
        sesion_id = int(contenido["sid"])

        if usuario_id <= 0 or sesion_id <= 0:
            raise error_no_autenticado

    except (InvalidTokenError, KeyError, TypeError, ValueError):
        raise error_no_autenticado

    # 3. Consultar usuario y sesión.
    repositorio = AutenticacionRepository(db)

    usuario = repositorio.obtener_usuario_por_id(usuario_id)
    sesion = repositorio.obtener_sesion(sesion_id)

    # 4. Verificar que el usuario exista y esté activo.
    if usuario is None or usuario.estado != "ACTIVO":
        raise error_no_autenticado

    # 5. Verificar que la sesión exista y pertenezca al usuario.
    if sesion is None or sesion.usuario_id != usuario.id:
        raise error_no_autenticado

    # 6. Rechazar sesiones revocadas.
    if sesion.revocada_en is not None:
        raise error_no_autenticado

    # 7. Verificar la expiración de la sesión.
    expiracion = sesion.expira_en

    if expiracion is None:
        raise error_no_autenticado

    if expiracion.tzinfo is None:
        expiracion = expiracion.replace(tzinfo=timezone.utc)

    if expiracion <= datetime.now(timezone.utc):
        raise error_no_autenticado

    # 8. Devolver el usuario autenticado.
    return usuario
