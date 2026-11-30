
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status

from app.core.security import (
    crear_token_acceso,
    generar_token_secreto,
    hash_contrasena,
    hash_token,
    verificar_contrasena,
)

from app.domain.autenticacion import (
    CredencialUsuario,
    EventoSeguridad,
    SesionUsuario,
    TokenCuenta,
)

from app.repositories.autenticacion_repository import (
    AutenticacionRepository,
)


# ============================================================
# CONFIGURACIÓN
# ============================================================

TIPO_ACTIVACION = "ACTIVACION"
TIPO_RECUPERACION = "RECUPERACION"

INTENTOS_MAXIMOS = 5
MINUTOS_BLOQUEO = 15

HORAS_TOKEN_ACTIVACION = 24
MINUTOS_TOKEN_RECUPERACION = 30
DIAS_REFRESH_TOKEN = 7


# ============================================================
# SERVICIO DE AUTENTICACIÓN
# ============================================================

class AutenticacionService:

    def __init__(self, repositorio: AutenticacionRepository):
        self.repositorio = repositorio

    # ========================================================
    # UTILIDADES INTERNAS
    # ========================================================

    @staticmethod
    def _ahora() -> datetime:
        return datetime.now(timezone.utc)

    @staticmethod
    def _normalizar_fecha(fecha: datetime) -> datetime:
        """
        Normaliza fechas provenientes de bases de datos que
        pueden devolver datetimes sin información de zona horaria.
        """
        if fecha.tzinfo is None:
            return fecha.replace(tzinfo=timezone.utc)

        return fecha.astimezone(timezone.utc)

    @staticmethod
    def _error(
        codigo: int,
        mensaje: str,
    ) -> HTTPException:
        return HTTPException(
            status_code=codigo,
            detail=mensaje,
        )

    def _registrar_evento(
        self,
        usuario_id: int | None,
        evento: str,
        resultado: str,
        ip: str | None = None,
        detalle: str | None = None,
    ) -> None:
        registro = EventoSeguridad(
            usuario_id=usuario_id,
            evento=evento,
            resultado=resultado,
            ip=ip,
            detalle_seguro=detalle,
        )

        self.repositorio.registrar_evento(registro)

    def _registrar_fallo_login(
        self,
        usuario_id: int | None,
        ip: str | None,
    ) -> None:
        self._registrar_evento(
            usuario_id=usuario_id,
            evento="INICIO_SESION",
            resultado="FALLIDO",
            ip=ip,
            detalle="Credenciales incorrectas o cuenta no disponible.",
        )

        self.repositorio.guardar_cambios()

    def _crear_sesion(
        self,
        usuario_id: int,
        dispositivo: str | None = None,
    ) -> tuple[SesionUsuario, str]:
        refresh_token = generar_token_secreto()

        sesion = SesionUsuario(
            usuario_id=usuario_id,
            token_renovacion_hash=hash_token(refresh_token),
            expira_en=self._ahora() + timedelta(
                days=DIAS_REFRESH_TOKEN
            ),
            dispositivo=dispositivo[:200] if dispositivo else None,
        )

        self.repositorio.agregar_sesion(sesion)

        return sesion, refresh_token

    def _respuesta_tokens(
        self,
        usuario_id: int,
        sesion_id: int,
        refresh_token: str,
    ) -> dict:
        return {
            "access_token": crear_token_acceso(
                usuario_id,
                sesion_id,
            ),
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "expires_in": 60 * 30,
        }

    # ========================================================
    # 1. CREAR TOKEN DE ACTIVACIÓN
    # ========================================================

    def crear_token_activacion(
        self,
        usuario_id: int,
    ) -> str:

        usuario = self.repositorio.obtener_usuario_por_id(
            usuario_id
        )

        if usuario is None:
            raise self._error(
                status.HTTP_404_NOT_FOUND,
                "Usuario no encontrado.",
            )

        if usuario.estado != "ACTIVO":
            raise self._error(
                status.HTTP_400_BAD_REQUEST,
                "No se puede activar un usuario inactivo.",
            )

        credencial = self.repositorio.obtener_credencial(
            usuario_id
        )

        if credencial is not None:
            raise self._error(
                status.HTTP_409_CONFLICT,
                "El usuario ya tiene credenciales activadas.",
            )

        self.repositorio.invalidar_tokens_cuenta(
            usuario_id,
            TIPO_ACTIVACION,
        )

        token = generar_token_secreto()

        registro = TokenCuenta(
            usuario_id=usuario_id,
            tipo=TIPO_ACTIVACION,
            token_hash=hash_token(token),
            expira_en=self._ahora() + timedelta(
                hours=HORAS_TOKEN_ACTIVACION
            ),
        )

        self.repositorio.agregar_token_cuenta(registro)

        self._registrar_evento(
            usuario_id=usuario_id,
            evento="SOLICITUD_ACTIVACION",
            resultado="EXITOSO",
            detalle="Se generó un token de activación.",
        )

        self.repositorio.guardar_cambios()

        return token

    # ========================================================
    # 2. ACTIVAR CREDENCIALES
    # ========================================================

    def activar_credenciales(
        self,
        token: str,
        contrasena: str,
    ) -> None:

        if not token or not token.strip():
            raise self._error(
                status.HTTP_400_BAD_REQUEST,
                "Token de activación inválido.",
            )

        token_registro = self.repositorio.buscar_token_cuenta(
            hash_token(token),
            TIPO_ACTIVACION,
        )

        if token_registro is None or token_registro.usado_en is not None:
            raise self._error(
                status.HTTP_400_BAD_REQUEST,
                "El token de activación no es válido o ya fue utilizado.",
            )

        if self._normalizar_fecha(
            token_registro.expira_en
        ) <= self._ahora():
            raise self._error(
                status.HTTP_400_BAD_REQUEST,
                "El token de activación ha expirado.",
            )

        usuario = self.repositorio.obtener_usuario_por_id(
            token_registro.usuario_id
        )

        if usuario is None or usuario.estado != "ACTIVO":
            raise self._error(
                status.HTTP_403_FORBIDDEN,
                "El usuario no está disponible para activación.",
            )

        credencial_existente = self.repositorio.obtener_credencial(
            usuario.id
        )

        if credencial_existente is not None:
            raise self._error(
                status.HTTP_409_CONFLICT,
                "El usuario ya tiene credenciales registradas.",
            )

        credencial = CredencialUsuario(
            usuario_id=usuario.id,
            hash_contrasena=hash_contrasena(contrasena),
            fallos_consecutivos=0,
            debe_cambiar_contrasena=False,
        )

        self.repositorio.agregar_credencial(credencial)

        token_registro.usado_en = self._ahora()

        self._registrar_evento(
            usuario_id=usuario.id,
            evento="ACTIVACION_CREDENCIALES",
            resultado="EXITOSO",
            detalle="Las credenciales fueron activadas.",
        )

        self.repositorio.guardar_cambios()

    # ========================================================
    # 3. INICIAR SESIÓN
    # ========================================================

    def iniciar_sesion(
        self,
        identificador: str,
        contrasena: str,
        dispositivo: str | None = None,
        ip: str | None = None,
    ) -> dict:

        usuario = self.repositorio.buscar_usuario(
            identificador
        )

        if usuario is None:
            self._registrar_fallo_login(None, ip)

            raise self._error(
                status.HTTP_401_UNAUTHORIZED,
                "Credenciales incorrectas.",
            )

        if usuario.estado != "ACTIVO":
            self._registrar_fallo_login(usuario.id, ip)

            raise self._error(
                status.HTTP_403_FORBIDDEN,
                "El usuario se encuentra inactivo.",
            )

        credencial = self.repositorio.obtener_credencial(
            usuario.id
        )

        if credencial is None:
            self._registrar_fallo_login(usuario.id, ip)

            raise self._error(
                status.HTTP_401_UNAUTHORIZED,
                "Credenciales incorrectas.",
            )

        ahora = self._ahora()

        if credencial.bloqueada_hasta is not None:
            fecha_bloqueo = self._normalizar_fecha(
                credencial.bloqueada_hasta
            )

            if fecha_bloqueo > ahora:
                raise self._error(
                    status.HTTP_423_LOCKED,
                    "Cuenta bloqueada temporalmente. Intente más tarde.",
                )

            credencial.bloqueada_hasta = None
            credencial.fallos_consecutivos = 0

        contrasena_valida = verificar_contrasena(
            contrasena,
            credencial.hash_contrasena,
        )

        if not contrasena_valida:
            credencial.fallos_consecutivos += 1

            if credencial.fallos_consecutivos >= INTENTOS_MAXIMOS:
                credencial.bloqueada_hasta = (
                    ahora + timedelta(minutes=MINUTOS_BLOQUEO)
                )

            self._registrar_evento(
                usuario_id=usuario.id,
                evento="INICIO_SESION",
                resultado="FALLIDO",
                ip=ip,
                detalle="Contraseña incorrecta.",
            )

            self.repositorio.guardar_cambios()

            if credencial.bloqueada_hasta is not None:
                raise self._error(
                    status.HTTP_423_LOCKED,
                    "Cuenta bloqueada durante 15 minutos por intentos fallidos.",
                )

            raise self._error(
                status.HTTP_401_UNAUTHORIZED,
                "Credenciales incorrectas.",
            )

        credencial.fallos_consecutivos = 0
        credencial.bloqueada_hasta = None

        sesion, refresh_token = self._crear_sesion(
            usuario_id=usuario.id,
            dispositivo=dispositivo,
        )

        self._registrar_evento(
            usuario_id=usuario.id,
            evento="INICIO_SESION",
            resultado="EXITOSO",
            ip=ip,
            detalle="Inicio de sesión correcto.",
        )

        self.repositorio.guardar_cambios()

        respuesta = self._respuesta_tokens(
            usuario.id,
            sesion.id,
            refresh_token,
        )

        respuesta["usuario"] = {
            "id": usuario.id,
            "nombres": usuario.nombres,
            "apellidos": usuario.apellidos,
            "correo": usuario.correo,
            "nombre_usuario": usuario.nombre_usuario,
            "area": usuario.area,
            "estado": usuario.estado,
        }

        respuesta["debe_cambiar_contrasena"] = (
            credencial.debe_cambiar_contrasena
        )

        return respuesta

    # ========================================================
    # 4. RENOVAR SESIÓN
    # ========================================================

    def renovar_sesion(
        self,
        refresh_token: str,
    ) -> dict:

        if not refresh_token or not refresh_token.strip():
            raise self._error(
                status.HTTP_401_UNAUTHORIZED,
                "Token de renovación inválido.",
            )

        sesion = self.repositorio.buscar_sesion_por_refresh_hash(
            hash_token(refresh_token)
        )

        if sesion is None or sesion.revocada_en is not None:
            raise self._error(
                status.HTTP_401_UNAUTHORIZED,
                "La sesión no es válida o fue revocada.",
            )

        ahora = self._ahora()

        if self._normalizar_fecha(sesion.expira_en) <= ahora:
            self.repositorio.revocar_sesion(sesion)
            self.repositorio.guardar_cambios()

            raise self._error(
                status.HTTP_401_UNAUTHORIZED,
                "La sesión ha expirado. Inicie sesión nuevamente.",
            )

        usuario = self.repositorio.obtener_usuario_por_id(
            sesion.usuario_id
        )

        if usuario is None or usuario.estado != "ACTIVO":
            self.repositorio.revocar_sesion(sesion)
            self.repositorio.guardar_cambios()

            raise self._error(
                status.HTTP_403_FORBIDDEN,
                "El usuario no está autorizado para renovar la sesión.",
            )

        # Rotación del refresh token:
        # el token anterior deja de ser válido inmediatamente.
        nuevo_refresh_token = generar_token_secreto()

        sesion.token_renovacion_hash = hash_token(
            nuevo_refresh_token
        )

        sesion.ultimo_uso_en = ahora
        sesion.expira_en = ahora + timedelta(
            days=DIAS_REFRESH_TOKEN
        )

        self._registrar_evento(
            usuario_id=usuario.id,
            evento="RENOVACION_SESION",
            resultado="EXITOSO",
            detalle="Se renovó la sesión y se rotó el token.",
        )

        self.repositorio.guardar_cambios()

        return self._respuesta_tokens(
            usuario.id,
            sesion.id,
            nuevo_refresh_token,
        )

    # ========================================================
    # 5. CERRAR SESIÓN
    # ========================================================

    def cerrar_sesion(
        self,
        usuario_id: int,
        refresh_token: str,
    ) -> None:

        if not refresh_token or not refresh_token.strip():
            raise self._error(
                status.HTTP_400_BAD_REQUEST,
                "Token de renovación inválido.",
            )

        sesion = self.repositorio.buscar_sesion_por_refresh_hash(
            hash_token(refresh_token)
        )

        if sesion is None or sesion.usuario_id != usuario_id:
            raise self._error(
                status.HTTP_404_NOT_FOUND,
                "No se encontró una sesión válida para este usuario.",
            )

        if sesion.revocada_en is None:
            self.repositorio.revocar_sesion(sesion)

        self._registrar_evento(
            usuario_id=usuario_id,
            evento="CIERRE_SESION",
            resultado="EXITOSO",
            detalle="La sesión fue cerrada.",
        )

        self.repositorio.guardar_cambios()

    # ========================================================
    # 6. CAMBIAR CONTRASEÑA
    # ========================================================

    def cambiar_contrasena(
        self,
        usuario_id: int,
        contrasena_actual: str,
        contrasena_nueva: str,
    ) -> None:

        usuario = self.repositorio.obtener_usuario_por_id(
            usuario_id
        )

        if usuario is None or usuario.estado != "ACTIVO":
            raise self._error(
                status.HTTP_403_FORBIDDEN,
                "El usuario no está disponible.",
            )

        credencial = self.repositorio.obtener_credencial(
            usuario_id
        )

        if credencial is None:
            raise self._error(
                status.HTTP_404_NOT_FOUND,
                "No se encontraron credenciales para el usuario.",
            )

        if not verificar_contrasena(
            contrasena_actual,
            credencial.hash_contrasena,
        ):
            self._registrar_evento(
                usuario_id=usuario_id,
                evento="CAMBIO_CONTRASENA",
                resultado="FALLIDO",
                detalle="La contraseña actual no coincide.",
            )

            self.repositorio.guardar_cambios()

            raise self._error(
                status.HTTP_400_BAD_REQUEST,
                "La contraseña actual es incorrecta.",
            )

        if verificar_contrasena(
            contrasena_nueva,
            credencial.hash_contrasena,
        ):
            raise self._error(
                status.HTTP_400_BAD_REQUEST,
                "La nueva contraseña debe ser diferente de la actual.",
            )

        credencial.hash_contrasena = hash_contrasena(
            contrasena_nueva
        )

        credencial.actualizada_en = self._ahora()
        credencial.fallos_consecutivos = 0
        credencial.bloqueada_hasta = None
        credencial.debe_cambiar_contrasena = False

        # Se revocan todas las sesiones, incluida la actual.
        self.repositorio.revocar_todas_las_sesiones(
            usuario_id
        )

        self._registrar_evento(
            usuario_id=usuario_id,
            evento="CAMBIO_CONTRASENA",
            resultado="EXITOSO",
            detalle="La contraseña fue actualizada.",
        )

        self.repositorio.guardar_cambios()

    # ========================================================
    # 7. SOLICITAR RECUPERACIÓN
    # ========================================================

    def solicitar_recuperacion(
        self,
        correo: str,
    ) -> str | None:

        if not isinstance(correo, str) or not correo.strip():
            return None

        usuario = self.repositorio.buscar_usuario(
            correo.strip()
        )

        # No revelar si el correo está registrado.
        if (
            usuario is None
            or usuario.estado != "ACTIVO"
            or usuario.correo.lower() != correo.strip().lower()
        ):
            return None

        credencial = self.repositorio.obtener_credencial(
            usuario.id
        )

        if credencial is None:
            return None

        self.repositorio.invalidar_tokens_cuenta(
            usuario.id,
            TIPO_RECUPERACION,
        )

        token = generar_token_secreto()

        registro = TokenCuenta(
            usuario_id=usuario.id,
            tipo=TIPO_RECUPERACION,
            token_hash=hash_token(token),
            expira_en=self._ahora() + timedelta(
                minutes=MINUTOS_TOKEN_RECUPERACION
            ),
        )

        self.repositorio.agregar_token_cuenta(registro)

        self._registrar_evento(
            usuario_id=usuario.id,
            evento="SOLICITUD_RECUPERACION",
            resultado="EXITOSO",
            detalle="Se generó un token de recuperación.",
        )

        self.repositorio.guardar_cambios()

        return token

    # ========================================================
    # 8. CONFIRMAR RECUPERACIÓN
    # ========================================================

    def confirmar_recuperacion(
        self,
        token: str,
        contrasena_nueva: str,
    ) -> None:

        if not token or not token.strip():
            raise self._error(
                status.HTTP_400_BAD_REQUEST,
                "Token de recuperación inválido.",
            )

        registro = self.repositorio.buscar_token_cuenta(
            hash_token(token),
            TIPO_RECUPERACION,
        )

        if registro is None or registro.usado_en is not None:
            raise self._error(
                status.HTTP_400_BAD_REQUEST,
                "El token de recuperación no es válido o ya fue utilizado.",
            )

        if self._normalizar_fecha(registro.expira_en) <= self._ahora():
            raise self._error(
                status.HTTP_400_BAD_REQUEST,
                "El token de recuperación ha expirado.",
            )

        usuario = self.repositorio.obtener_usuario_por_id(
            registro.usuario_id
        )

        if usuario is None or usuario.estado != "ACTIVO":
            raise self._error(
                status.HTTP_403_FORBIDDEN,
                "El usuario no está disponible.",
            )

        credencial = self.repositorio.obtener_credencial(
            usuario.id
        )

        if credencial is None:
            raise self._error(
                status.HTTP_404_NOT_FOUND,
                "No se encontraron credenciales para el usuario.",
            )

        credencial.hash_contrasena = hash_contrasena(
            contrasena_nueva
        )

        credencial.actualizada_en = self._ahora()
        credencial.fallos_consecutivos = 0
        credencial.bloqueada_hasta = None
        credencial.debe_cambiar_contrasena = False

        registro.usado_en = self._ahora()

        # Invalidar otros tokens de recuperación pendientes.
        self.repositorio.invalidar_tokens_cuenta(
            usuario.id,
            TIPO_RECUPERACION,
        )

        # Revocar todas las sesiones por seguridad.
        self.repositorio.revocar_todas_las_sesiones(
            usuario.id
        )

        self._registrar_evento(
            usuario_id=usuario.id,
            evento="RECUPERACION_CONTRASENA",
            resultado="EXITOSO",
            detalle="La contraseña fue recuperada.",
        )

        self.repositorio.guardar_cambios()
