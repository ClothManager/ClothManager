from sqlalchemy.orm import Session

from app.domain.asignacion_taller import AsignacionTaller
from app.domain.fusionado import LoteFusionado, RegistroFusionado
from app.domain.orden_trazo import OrdenTrazo
from app.domain.parametro import Color
from app.domain.recepcion_taller import RecepcionTaller
from app.domain.revision_prenda import (
    CasoRevisionDetalleTalla,
    CasoRevisionPrenda,
    EventoRevisionPrenda,
)
from app.domain.referencia import Referencia
from app.domain.usuario import Rol, Usuario, UsuarioRol


class RevisionPrendaRepository:
    def __init__(self, db: Session):
        self.db = db

    def usuario(self, usuario_id: int):
        return self.db.get(Usuario, usuario_id)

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

    def tiene_rol_calidad(self, usuario_id: int) -> bool:
        return (
            self.db.query(UsuarioRol)
            .join(Rol, Rol.id == UsuarioRol.rol_id)
            .filter(
                UsuarioRol.usuario_id == usuario_id,
                Rol.codigo.in_(("CALIDAD", "REVISION_CALIDAD")),
                Rol.activo.is_(True),
            )
            .first()
            is not None
        )

    def orden(self, orden_id: str):
        consulta = self.db.query(OrdenTrazo).filter(OrdenTrazo.codigo == orden_id)
        if orden_id.isdigit():
            consulta = self.db.query(OrdenTrazo).filter(
                (OrdenTrazo.codigo == orden_id) | (OrdenTrazo.id == int(orden_id))
            )
        return consulta.first()

    def asignacion(self, asignacion_id: int):
        return self.db.get(AsignacionTaller, asignacion_id)

    def asignaciones_orden(self, orden_trazo_id: int):
        return (
            self.db.query(AsignacionTaller)
            .filter_by(orden_trazo_id=orden_trazo_id)
            .order_by(AsignacionTaller.id)
            .all()
        )

    def recepcion(self, recepcion_id: int):
        return self.db.get(RecepcionTaller, recepcion_id)

    def recepciones(self, asignacion_id: int, recepcion_id: int | None = None):
        consulta = self.db.query(RecepcionTaller).filter_by(
            asignacion_id=asignacion_id, vigente=True
        )
        if recepcion_id is not None:
            consulta = consulta.filter_by(id=recepcion_id)
        return consulta.order_by(RecepcionTaller.id).all()

    def lote_fusionado(self, lote_id: int):
        return self.db.get(LoteFusionado, lote_id)

    def sesiones_fusionado(self, lote_id: int):
        return (
            self.db.query(RegistroFusionado)
            .filter_by(lote_id=lote_id, vigente=True)
            .order_by(RegistroFusionado.id)
            .all()
        )

    def caso(self, caso_id: int, con_bloqueo: bool = False):
        consulta = self.db.query(CasoRevisionPrenda).filter_by(id=caso_id)
        if con_bloqueo:
            consulta = consulta.with_for_update()
        return consulta.first()

    def casos_orden(self, orden_trazo_id: int):
        return (
            self.db.query(CasoRevisionPrenda)
            .filter_by(orden_trazo_id=orden_trazo_id)
            .order_by(CasoRevisionPrenda.id)
            .all()
        )

    def casos_origen_taller(self, asignacion_id: int, recepcion_id: int | None = None):
        consulta = self.db.query(CasoRevisionPrenda).filter_by(
            asignacion_taller_id=asignacion_id
        )
        if recepcion_id is not None:
            consulta = consulta.filter(
                (CasoRevisionPrenda.recepcion_origen_id == recepcion_id)
                | (CasoRevisionPrenda.recepcion_origen_id.is_(None))
            )
        return consulta.all()

    def casos_lote_fusionado(self, lote_id: int):
        return self.db.query(CasoRevisionPrenda).filter_by(lote_fusionado_id=lote_id).all()

    def detalles(self, caso_id: int):
        return (
            self.db.query(CasoRevisionDetalleTalla)
            .filter_by(caso_revision_id=caso_id)
            .order_by(CasoRevisionDetalleTalla.id)
            .all()
        )

    def detalle(self, caso_id: int, talla: str):
        return (
            self.db.query(CasoRevisionDetalleTalla)
            .filter_by(caso_revision_id=caso_id, talla=talla)
            .first()
        )

    def evento(self, evento_id: int):
        return self.db.get(EventoRevisionPrenda, evento_id)

    def eventos(self, caso_id: int):
        return (
            self.db.query(EventoRevisionPrenda)
            .filter_by(caso_revision_id=caso_id)
            .order_by(EventoRevisionPrenda.id)
            .all()
        )

    def evento_por_clave(self, clave: str):
        return (
            self.db.query(EventoRevisionPrenda)
            .filter_by(clave_idempotencia=clave)
            .first()
        )

    def correccion_existente(self, evento_id: int):
        return (
            self.db.query(EventoRevisionPrenda)
            .filter_by(correccion_de_id=evento_id)
            .first()
        )

    def referencia(self, referencia_id: int):
        return self.db.get(Referencia, referencia_id)

    def color(self, color_id: int):
        return self.db.get(Color, color_id)

    def guardar(self, entidad):
        self.db.add(entidad)
        self.db.flush()
        return entidad

    def confirmar(self):
        self.db.commit()

    def deshacer(self):
        self.db.rollback()
