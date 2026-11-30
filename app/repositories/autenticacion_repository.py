
from datetime import datetime, timezone

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.domain.autenticacion import (
    CredencialUsuario,
    EventoSeguridad,
    SesionUsuario,
    TokenCuenta,
)
from app.domain.usuario import Usuario


class AutenticacionRepository:
    def __init__(self, db: Session):
        self.db = db

    # =========================================================
    # USUARIOS
    # =========================================================

    def buscar_usuario(self, identificador: str) -> Usuario | None:
        if not isinstance(identificador, str) or not identificador.strip():
            return None

        identificador = identificador.strip().lower()

        return (
            self.db.query(Usuario)
            .filter(
                or_(
                    func.lower(Usuario.nombre_usuario) == identificador,
                    func.lower(Usuario.correo) == identificador,
                )
            )
            .first()
        )

    def obtener_usuario_por_id(self, usuario_id: int) -> Usuario | None:
        if not isinstance(usuario_id, int) or usuario_id <= 0:
            return None

        return self.db.get(Usuario, usuario_id)

    # =========================================================
    # CREDENCIALES
    # =========================================================

    def obtener_credencial(
        self,
        usuario_id: int,
    ) -> CredencialUsuario | None:
        if not isinstance(usuario_id, int) or usuario_id <= 0:
            return None

        return self.db.get(CredencialUsuario, usuario_id)

    def agregar_credencial(
        self,
        credencial: CredencialUsuario,
    ) -> CredencialUsuario:
        self.db.add(credencial)
        self.db.flush()

        return credencial

    # =========================================================
    # SESIONES
    # =========================================================

    def obtener_sesion(
        self,
        sesion_id: int,
    ) -> SesionUsuario | None:
        if not isinstance(sesion_id, int) or sesion_id <= 0:
            return None

        return self.db.get(SesionUsuario, sesion_id)

    def buscar_sesion_por_refresh_hash(
        self,
        token_hash: str,
    ) -> SesionUsuario | None:
        if not isinstance(token_hash, str) or not token_hash.strip():
            return None

        return (
            self.db.query(SesionUsuario)
            .filter(
                SesionUsuario.token_renovacion_hash == token_hash
            )
            .first()
        )

    def listar_sesiones(
        self,
        usuario_id: int,
    ) -> list[SesionUsuario]:
        if not isinstance(usuario_id, int) or usuario_id <= 0:
            return []

        return (
            self.db.query(SesionUsuario)
            .filter(
                SesionUsuario.usuario_id == usuario_id
            )
            .order_by(SesionUsuario.creada_en.desc())
            .all()
        )

    def agregar_sesion(
        self,
        sesion: SesionUsuario,
    ) -> SesionUsuario:
        self.db.add(sesion)
        self.db.flush()

        return sesion

    def revocar_sesion(
        self,
        sesion: SesionUsuario,
    ) -> None:
        if sesion.revocada_en is None:
            sesion.revocada_en = datetime.now(timezone.utc)
            self.db.flush()

    def revocar_todas_las_sesiones(
        self,
        usuario_id: int,
    ) -> None:
        if not isinstance(usuario_id, int) or usuario_id <= 0:
            return

        ahora = datetime.now(timezone.utc)

        (
            self.db.query(SesionUsuario)
            .filter(
                SesionUsuario.usuario_id == usuario_id,
                SesionUsuario.revocada_en.is_(None),
            )
            .update(
                {"revocada_en": ahora},
                synchronize_session=False,
            )
        )

        self.db.flush()

    # =========================================================
    # TOKENS DE CUENTA
    # =========================================================

    def buscar_token_cuenta(
        self,
        token_hash: str,
        tipo: str,
    ) -> TokenCuenta | None:
        if (
            not isinstance(token_hash, str)
            or not token_hash.strip()
            or not isinstance(tipo, str)
            or not tipo.strip()
        ):
            return None

        return (
            self.db.query(TokenCuenta)
            .filter(
                TokenCuenta.token_hash == token_hash,
                TokenCuenta.tipo == tipo,
            )
            .first()
        )

    def agregar_token_cuenta(
        self,
        token: TokenCuenta,
    ) -> TokenCuenta:
        self.db.add(token)
        self.db.flush()

        return token

    def invalidar_tokens_cuenta(
        self,
        usuario_id: int,
        tipo: str,
    ) -> None:
        if (
            not isinstance(usuario_id, int)
            or usuario_id <= 0
            or not isinstance(tipo, str)
            or not tipo.strip()
        ):
            return

        (
            self.db.query(TokenCuenta)
            .filter(
                TokenCuenta.usuario_id == usuario_id,
                TokenCuenta.tipo == tipo,
                TokenCuenta.usado_en.is_(None),
            )
            .update(
                {
                    "usado_en": datetime.now(timezone.utc)
                },
                synchronize_session=False,
            )
        )

        self.db.flush()

    # =========================================================
    # EVENTOS DE SEGURIDAD
    # =========================================================

    def registrar_evento(
        self,
        evento: EventoSeguridad,
    ) -> EventoSeguridad:
        self.db.add(evento)
        self.db.flush()

        return evento

    # =========================================================
    # TRANSACCIONES
    # =========================================================

    def guardar_cambios(self) -> None:
        self.db.commit()

    def deshacer_cambios(self) -> None:
        self.db.rollback()
