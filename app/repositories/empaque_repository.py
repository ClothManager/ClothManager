from sqlalchemy.orm import Session

from app.domain.asignacion_taller import AsignacionTaller
from app.domain.empaque import HistorialEmpaque, LoteEmpaque, PaqueteProduccion, SesionEmpaque
from app.domain.orden_trazo import OrdenTrazo
from app.domain.recepcion_taller import RecepcionTaller
from app.domain.revision_prenda import CasoRevisionDetalleTalla, CasoRevisionPrenda
from app.domain.usuario import Rol, Usuario, UsuarioRol


class EmpaqueRepository:
    def __init__(self, db: Session):
        self.db = db

    def usuario(self, usuario_id: int):
        return self.db.get(Usuario, usuario_id)

    def es_administrador(self, usuario_id: int) -> bool:
        return (
            self.db.query(UsuarioRol)
            .join(Rol, Rol.id == UsuarioRol.rol_id)
            .filter(UsuarioRol.usuario_id == usuario_id, Rol.codigo.in_(("ADMINISTRADOR", "SUPERADMINISTRADOR")), Rol.activo.is_(True))
            .first() is not None
        )

    def orden(self, orden_id: str):
        consulta = self.db.query(OrdenTrazo).filter(OrdenTrazo.codigo == orden_id)
        if orden_id.isdigit():
            consulta = self.db.query(OrdenTrazo).filter((OrdenTrazo.codigo == orden_id) | (OrdenTrazo.id == int(orden_id)))
        return consulta.first()

    def lote(self, orden_id: int, con_bloqueo: bool = False):
        consulta = self.db.query(LoteEmpaque).filter_by(orden_trazo_id=orden_id)
        if con_bloqueo:
            consulta = consulta.with_for_update()
        return consulta.first()

    def lote_por_id(self, lote_id: int, con_bloqueo: bool = False):
        consulta = self.db.query(LoteEmpaque).filter_by(id=lote_id)
        if con_bloqueo:
            consulta = consulta.with_for_update()
        return consulta.first()

    def crear_lote(self, lote: LoteEmpaque):
        self.db.add(lote)
        self.db.flush()
        return lote

    def asignaciones_recibidas(self, orden_id: int):
        return (self.db.query(AsignacionTaller).filter(
            AsignacionTaller.orden_trazo_id == orden_id,
            AsignacionTaller.estado.in_(("RECIBIDA", "RECIBIDA_PARCIAL", "DIFERENCIA")),
        ).order_by(AsignacionTaller.id).all())

    def recepciones_validas(self, asignacion_id: int):
        return (self.db.query(RecepcionTaller).filter_by(asignacion_id=asignacion_id, vigente=True).order_by(RecepcionTaller.id).all())

    def casos_recepcion(self, recepcion_id: int):
        return (self.db.query(CasoRevisionPrenda).filter_by(recepcion_origen_id=recepcion_id).order_by(CasoRevisionPrenda.id).all())

    def casos_orden(self, orden_id: int):
        return self.db.query(CasoRevisionPrenda).filter_by(orden_trazo_id=orden_id).order_by(CasoRevisionPrenda.id).all()

    def caso(self, caso_id: int):
        return self.db.get(CasoRevisionPrenda, caso_id)

    def detalles_caso(self, caso_id: int):
        return self.db.query(CasoRevisionDetalleTalla).filter_by(caso_revision_id=caso_id).all()

    def sesiones(self, lote_id: int):
        return self.db.query(SesionEmpaque).filter_by(lote_empaque_id=lote_id).order_by(SesionEmpaque.id).all()

    def sesion(self, sesion_id: int, con_bloqueo: bool = False):
        consulta = self.db.query(SesionEmpaque).filter_by(id=sesion_id)
        if con_bloqueo:
            consulta = consulta.with_for_update()
        return consulta.first()

    def sesion_por_clave(self, clave: str):
        return self.db.query(SesionEmpaque).filter_by(clave_idempotencia=clave).first()

    def paquetes_sesion(self, sesion_id: int):
        return self.db.query(PaqueteProduccion).filter_by(sesion_empaque_id=sesion_id).order_by(PaqueteProduccion.id).all()

    def historial(self, lote_id: int):
        return self.db.query(HistorialEmpaque).filter_by(lote_empaque_id=lote_id).order_by(HistorialEmpaque.id).all()

    def guardar(self, entidad):
        self.db.add(entidad)
        self.db.flush()
        return entidad

    def confirmar(self):
        self.db.commit()

    def deshacer(self):
        self.db.rollback()
