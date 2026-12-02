from sqlalchemy.orm import Session, joinedload

from app.domain.asignacion_taller import AsignacionTaller, HistorialAsignacionTaller
from app.domain.catalogo import CatalogoParametro, ValorParametro
from app.domain.compra_insumo import Proveedor
from app.domain.fusionado import LoteFusionado, RegistroFusionado
from app.domain.orden_trazo import OrdenTrazo
from app.domain.usuario import Rol, Usuario, UsuarioRol


class AsignacionTallerRepository:
    ESTADOS_RESERVAN_CANTIDAD = (
        "PROGRAMADA",
        "EN_TRANSITO",
        "RECIBIDA_PARCIAL",
        "RECIBIDA",
        "DIFERENCIA",
    )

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
        return (
            self.db.query(OrdenTrazo)
            .options(joinedload(OrdenTrazo.tallas))
            .filter(OrdenTrazo.id == orden_id)
            .first()
        )

    def proveedor(self, proveedor_id: int):
        return self.db.get(Proveedor, proveedor_id)

    def etapa_activa(self, codigo: str):
        return (
            self.db.query(ValorParametro)
            .join(CatalogoParametro, CatalogoParametro.id == ValorParametro.catalogo_id)
            .filter(
                CatalogoParametro.codigo == "ETAPA_PRODUCCION",
                CatalogoParametro.activo.is_(True),
                ValorParametro.codigo == codigo,
                ValorParametro.activo.is_(True),
            )
            .first()
        )

    def lote_fusionado_orden(self, orden_id: int):
        return self.db.query(LoteFusionado).filter_by(orden_trazo_id=orden_id).first()

    def sesiones_fusionado(self, lote_id: int):
        return (
            self.db.query(RegistroFusionado)
            .filter_by(lote_id=lote_id, vigente=True)
            .order_by(RegistroFusionado.id)
            .all()
        )

    def asignaciones_orden(self, orden_id: int):
        return (
            self.db.query(AsignacionTaller)
            .filter_by(orden_trazo_id=orden_id)
            .order_by(AsignacionTaller.id)
            .all()
        )

    def asignacion(self, asignacion_id: int):
        return self.db.get(AsignacionTaller, asignacion_id)

    def asignacion_por_clave(self, clave: str):
        return (
            self.db.query(AsignacionTaller)
            .filter_by(clave_idempotencia=clave)
            .first()
        )

    def guardar_asignacion(self, asignacion: AsignacionTaller):
        self.db.add(asignacion)
        self.db.flush()
        return asignacion

    def guardar_historial(self, historial: HistorialAsignacionTaller):
        self.db.add(historial)
        self.db.flush()

    def historial_asignacion(self, asignacion_id: int):
        return (
            self.db.query(HistorialAsignacionTaller)
            .filter_by(asignacion_id=asignacion_id)
            .order_by(HistorialAsignacionTaller.id)
            .all()
        )

    def confirmar(self):
        self.db.commit()

    def deshacer(self):
        self.db.rollback()
