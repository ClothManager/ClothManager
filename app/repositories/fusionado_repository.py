from sqlalchemy.orm import Session

from app.domain.ejecucion_corte import CierreCorte, RegistroCorte
from app.domain.fusionado import HistorialFusionado, LoteFusionado, RegistroFusionado
from app.domain.orden_trazo import OrdenTrazo
from app.domain.usuario import Rol, Usuario, UsuarioRol


class FusionadoRepository:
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

    def obtener_orden(self, orden_id: int):
        return self.db.get(OrdenTrazo, orden_id)

    def cierre_corte(self, orden_id: int):
        return self.db.query(CierreCorte).filter_by(orden_trazo_id=orden_id).first()

    def reportes_corte(self, orden_id: int):
        return (
            self.db.query(RegistroCorte)
            .filter_by(orden_trazo_id=orden_id)
            .order_by(RegistroCorte.id)
            .all()
        )

    def lote_por_orden(self, orden_id: int):
        return self.db.query(LoteFusionado).filter_by(orden_trazo_id=orden_id).first()

    def obtener_lote(self, lote_id: int):
        return self.db.get(LoteFusionado, lote_id)

    def guardar_lote(self, lote: LoteFusionado):
        self.db.add(lote)
        self.db.flush()
        return lote

    def sesiones_lote(self, lote_id: int, vigentes: bool | None = None):
        consulta = self.db.query(RegistroFusionado).filter_by(lote_id=lote_id)
        if vigentes is not None:
            consulta = consulta.filter_by(vigente=vigentes)
        return consulta.order_by(RegistroFusionado.id).all()

    def obtener_sesion(self, sesion_id: int):
        return self.db.get(RegistroFusionado, sesion_id)

    def sesion_por_clave(self, clave: str):
        return (
            self.db.query(RegistroFusionado)
            .filter_by(clave_idempotencia=clave)
            .first()
        )

    def guardar_sesion(self, sesion: RegistroFusionado):
        self.db.add(sesion)
        self.db.flush()
        return sesion

    def guardar_historial(self, historial: HistorialFusionado):
        self.db.add(historial)
        self.db.flush()

    def historial_lote(self, lote_id: int):
        return (
            self.db.query(HistorialFusionado)
            .filter_by(lote_id=lote_id)
            .order_by(HistorialFusionado.id)
            .all()
        )

    def confirmar(self):
        self.db.commit()

    def deshacer(self):
        self.db.rollback()
