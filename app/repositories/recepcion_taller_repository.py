from sqlalchemy.orm import Session

from app.domain.asignacion_taller import AsignacionTaller
from app.domain.recepcion_taller import (
    CierreRecepcionTaller,
    EntregaTaller,
    HistorialRecepcionTaller,
    RecepcionTaller,
)
from app.domain.usuario import Rol, Usuario, UsuarioRol


class RecepcionTallerRepository:
    def __init__(self, db: Session):
        self.db = db

    def usuario(self, usuario_id: int):
        return self.db.get(Usuario, usuario_id)

    def es_administrador(self, usuario_id: int) -> bool:
        usuario = self.usuario(usuario_id)
        if usuario is None or usuario.estado != "ACTIVO":
            return False
        return (
            self.db.query(UsuarioRol)
            .join(Rol, Rol.id == UsuarioRol.rol_id)
            .filter(
                UsuarioRol.usuario_id == usuario_id,
                Rol.codigo.in_(("ADMINISTRADOR", "SUPERADMINISTRADOR")),
                Rol.activo.is_(True),
            )
            .first()
            is not None
        )

    def asignacion(self, asignacion_id: int):
        return self.db.get(AsignacionTaller, asignacion_id)

    def entrega(self, entrega_id: int):
        return self.db.get(EntregaTaller, entrega_id)

    def entregas(self, asignacion_id: int):
        return (
            self.db.query(EntregaTaller)
            .filter_by(asignacion_id=asignacion_id)
            .order_by(EntregaTaller.id)
            .all()
        )

    def entrega_por_clave(self, clave: str):
        return self.db.query(EntregaTaller).filter_by(clave_idempotencia=clave).first()

    def recepcion(self, recepcion_id: int):
        return self.db.get(RecepcionTaller, recepcion_id)

    def recepciones(self, asignacion_id: int, solo_vigentes: bool = False):
        consulta = self.db.query(RecepcionTaller).filter_by(asignacion_id=asignacion_id)
        if solo_vigentes:
            consulta = consulta.filter_by(vigente=True)
        return consulta.order_by(RecepcionTaller.id).all()

    def recepcion_por_clave(self, clave: str):
        return self.db.query(RecepcionTaller).filter_by(clave_idempotencia=clave).first()

    def cierre(self, asignacion_id: int):
        return (
            self.db.query(CierreRecepcionTaller)
            .filter_by(asignacion_id=asignacion_id)
            .first()
        )

    def historial(self, asignacion_id: int):
        return (
            self.db.query(HistorialRecepcionTaller)
            .filter_by(asignacion_id=asignacion_id)
            .order_by(HistorialRecepcionTaller.id)
            .all()
        )

    def guardar(self, entidad):
        self.db.add(entidad)
        self.db.flush()
        return entidad

    def confirmar(self):
        self.db.commit()

    def deshacer(self):
        self.db.rollback()
