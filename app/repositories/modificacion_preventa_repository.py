from sqlalchemy.orm import Session, joinedload

from app.domain.coleccion import Coleccion
from app.domain.pedido_mayorista import PedidoMayorista, PedidoMayoristaLinea
from app.domain.modificacion_preventa import (
    CancelacionExcepcionalPedidoMayorista,
    DetalleSolicitudModificacionPreventa,
    HistorialModificacionPreventa,
    SolicitudModificacionPreventa,
    VersionDemandaPreventa,
)
from app.domain.usuario import Rol, Usuario, UsuarioRol


class ModificacionPreventaRepository:
    def __init__(self, db: Session):
        self.db = db

    def es_administrador(self, usuario_id: int) -> bool:
        return self.db.query(UsuarioRol).join(Rol, Rol.id == UsuarioRol.rol_id).filter(
            UsuarioRol.usuario_id == usuario_id,
            Rol.codigo.in_(("ADMINISTRADOR", "SUPERADMINISTRADOR")),
            Rol.activo.is_(True),
        ).first() is not None

    def obtener_pedido(self, referencia: str) -> PedidoMayorista | None:
        q = self.db.query(PedidoMayorista).options(joinedload(PedidoMayorista.lineas))
        return q.filter(PedidoMayorista.id == int(referencia)).first() if referencia.isdigit() else q.filter(PedidoMayorista.codigo == referencia.strip()).first()

    def coleccion(self, coleccion_id: int) -> Coleccion | None:
        return self.db.get(Coleccion, coleccion_id)

    def cancelacion_pedido(self, pedido_id: int):
        return self.db.query(CancelacionExcepcionalPedidoMayorista).filter_by(pedido_id=pedido_id).first()

    def pedido_cancelado(self, pedido_id: int) -> bool:
        return self.cancelacion_pedido(pedido_id) is not None

    def obtener_solicitud(self, referencia: str) -> SolicitudModificacionPreventa | None:
        q = self.db.query(SolicitudModificacionPreventa)
        return q.filter(SolicitudModificacionPreventa.id == int(referencia)).first() if referencia.isdigit() else q.filter(SolicitudModificacionPreventa.codigo == referencia.strip()).first()

    def por_clave_solicitud(self, clave: str):
        return self.db.query(SolicitudModificacionPreventa).filter_by(clave_idempotencia=clave).first()

    def por_clave_aprobacion(self, clave: str):
        return self.db.query(SolicitudModificacionPreventa).filter_by(clave_aprobacion=clave).first()

    def detalles(self, solicitud_id: int):
        return self.db.query(DetalleSolicitudModificacionPreventa).filter_by(solicitud_id=solicitud_id).order_by(DetalleSolicitudModificacionPreventa.id).all()

    def solicitudes_pedido(self, pedido_id: int):
        return self.db.query(SolicitudModificacionPreventa).filter_by(pedido_id=pedido_id).order_by(SolicitudModificacionPreventa.solicitada_en.desc(), SolicitudModificacionPreventa.id.desc()).all()

    def historial(self, solicitud_id: int):
        return self.db.query(HistorialModificacionPreventa).filter_by(solicitud_id=solicitud_id).order_by(HistorialModificacionPreventa.fecha_hora, HistorialModificacionPreventa.id).all()

    def usuario(self, usuario_id: int) -> Usuario | None:
        return self.db.get(Usuario, usuario_id)

    def linea(self, pedido_id: int, linea_id: int):
        return self.db.query(PedidoMayoristaLinea).filter_by(pedido_id=pedido_id, id=linea_id).first()

    def version_demanda_actual(self, coleccion_id: int):
        return self.db.query(VersionDemandaPreventa).filter_by(coleccion_id=coleccion_id).order_by(VersionDemandaPreventa.numero_version.desc()).first()

    def versiones_demanda(self, coleccion_id: int):
        return self.db.query(VersionDemandaPreventa).filter_by(coleccion_id=coleccion_id).order_by(VersionDemandaPreventa.numero_version).all()

    def lineas_demanda(self, coleccion_id: int):
        return self.db.query(PedidoMayoristaLinea).join(
            PedidoMayorista, PedidoMayorista.id == PedidoMayoristaLinea.pedido_id
        ).filter(
            PedidoMayorista.estado == "CONFIRMADO",
            PedidoMayoristaLinea.modalidad == "PREVENTA",
            PedidoMayoristaLinea.coleccion_id == coleccion_id,
            ~self.db.query(CancelacionExcepcionalPedidoMayorista.id).filter(
                CancelacionExcepcionalPedidoMayorista.pedido_id == PedidoMayorista.id
            ).exists(),
        ).order_by(PedidoMayorista.id, PedidoMayoristaLinea.id).all()

    def agregar(self, entidad):
        self.db.add(entidad)
        self.db.flush()
        return entidad

    def registrar_historial(self, solicitud_id: int, accion: str, actor_id: int, anterior=None, nuevo=None, motivo=None, datos=None):
        self.db.add(HistorialModificacionPreventa(
            solicitud_id=solicitud_id, accion=accion, estado_anterior=anterior,
            estado_nuevo=nuevo, actor_id=actor_id, motivo=motivo, datos_cambio=datos,
        ))
        self.db.flush()

    def guardar(self):
        self.db.commit()

    def deshacer(self):
        self.db.rollback()
