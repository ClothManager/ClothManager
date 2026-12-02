from sqlalchemy.orm import Session, joinedload

from app.domain.ejecucion_corte import CierreCorte, RegistroCorte
from app.domain.orden_trazo import OrdenTrazo
from app.domain.orden_trazo_complementaria import (
    HistorialOrdenTrazoComplementaria,
    OrdenTrazoComplementaria,
)
from app.domain.usuario import Rol, Usuario, UsuarioRol


class OrdenTrazoComplementariaRepository:
    def __init__(self, db: Session):
        self.db = db

    def es_administrador(self, usuario_id: int) -> bool:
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

    def obtener_usuario(self, usuario_id: int):
        return self.db.get(Usuario, usuario_id)

    def obtener_orden_origen(self, orden_id: int, bloquear: bool = False):
        consulta = (
            self.db.query(OrdenTrazo)
            .options(joinedload(OrdenTrazo.tallas))
            .filter(OrdenTrazo.id == orden_id)
        )
        if bloquear:
            consulta = consulta.with_for_update()
        return consulta.first()

    def cierre_orden(self, orden_id: int):
        return (
            self.db.query(CierreCorte)
            .filter(CierreCorte.orden_trazo_id == orden_id)
            .first()
        )

    def reportes_corte(self, orden_id: int):
        return (
            self.db.query(RegistroCorte)
            .filter(RegistroCorte.orden_trazo_id == orden_id)
            .order_by(RegistroCorte.id)
            .all()
        )

    def complementarias_orden(self, orden_id: int):
        return (
            self.db.query(OrdenTrazoComplementaria)
            .options(joinedload(OrdenTrazoComplementaria.historial))
            .filter(OrdenTrazoComplementaria.orden_origen_id == orden_id)
            .order_by(OrdenTrazoComplementaria.id)
            .all()
        )

    def obtener_complementaria(self, complementaria_id: int):
        return (
            self.db.query(OrdenTrazoComplementaria)
            .options(joinedload(OrdenTrazoComplementaria.historial))
            .filter(OrdenTrazoComplementaria.id == complementaria_id)
            .first()
        )

    def complementaria_por_clave(self, clave: str):
        return (
            self.db.query(OrdenTrazoComplementaria)
            .options(joinedload(OrdenTrazoComplementaria.historial))
            .filter(OrdenTrazoComplementaria.clave_idempotencia == clave)
            .first()
        )

    def guardar(self, orden: OrdenTrazoComplementaria, evento: HistorialOrdenTrazoComplementaria):
        evento.orden = orden
        self.db.add(orden)
        self.db.flush()
        self.db.add(evento)
        self.db.flush()

    def guardar_evento(self, evento: HistorialOrdenTrazoComplementaria) -> None:
        self.db.add(evento)
        self.db.flush()

    def confirmar(self) -> None:
        self.db.commit()

    def deshacer(self) -> None:
        self.db.rollback()
