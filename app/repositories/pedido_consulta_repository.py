from sqlalchemy.orm import Session, selectinload

from app.domain.pedido_mayorista import HistorialPedidoMayorista, PedidoMayorista
from app.domain.pedido_web import EventoIntegracionWeb, PedidoWeb
from app.domain.pedido_whatsapp import HistorialPedidoWhatsApp, PedidoWhatsApp
from app.domain.modificacion_preventa import CancelacionExcepcionalPedidoMayorista
from app.domain.usuario import Rol, Usuario, UsuarioRol


class PedidoConsultaRepository:
    """Lecturas unificadas sobre los pedidos ya persistidos por cada canal."""

    def __init__(self, db: Session):
        self.db = db

    def es_administrador(self, usuario_id: int) -> bool:
        return self.db.query(UsuarioRol).join(Rol, Rol.id == UsuarioRol.rol_id).filter(
            UsuarioRol.usuario_id == usuario_id,
            Rol.codigo.in_(("ADMINISTRADOR", "SUPERADMINISTRADOR")),
            Rol.activo.is_(True),
        ).first() is not None

    def usuario(self, usuario_id: int) -> Usuario | None:
        return self.db.get(Usuario, usuario_id)

    def listar_canal(self, canal: str):
        if canal == "WEB":
            return self.db.query(PedidoWeb).options(
                selectinload(PedidoWeb.comprador),
                selectinload(PedidoWeb.direccion),
                selectinload(PedidoWeb.lineas),
            ).all()
        if canal == "WHATSAPP":
            return self.db.query(PedidoWhatsApp).options(
                selectinload(PedidoWhatsApp.lineas),
            ).all()
        return self.db.query(PedidoMayorista).options(
            selectinload(PedidoMayorista.lineas),
        ).all()

    def obtener(self, canal: str, referencia: str):
        if canal == "WEB":
            consulta = self.db.query(PedidoWeb).options(
                selectinload(PedidoWeb.comprador),
                selectinload(PedidoWeb.direccion),
                selectinload(PedidoWeb.lineas),
            )
            return self._por_id_o_codigo(consulta, PedidoWeb, referencia)
        if canal == "WHATSAPP":
            consulta = self.db.query(PedidoWhatsApp).options(selectinload(PedidoWhatsApp.lineas))
            return self._por_id_o_codigo(consulta, PedidoWhatsApp, referencia)
        consulta = self.db.query(PedidoMayorista).options(selectinload(PedidoMayorista.lineas))
        return self._por_id_o_codigo(consulta, PedidoMayorista, referencia)

    def _por_id_o_codigo(self, consulta, modelo, referencia: str):
        if referencia.isdigit():
            return consulta.filter(modelo.id == int(referencia)).first()
        return consulta.filter(modelo.codigo == referencia.strip()).first()

    def historial(self, canal: str, pedido):
        if canal == "MAYORISTA":
            return self.db.query(HistorialPedidoMayorista).filter_by(pedido_id=pedido.id).order_by(
                HistorialPedidoMayorista.fecha_hora.asc(), HistorialPedidoMayorista.id.asc()
            ).all()
        if canal == "WHATSAPP":
            return self.db.query(HistorialPedidoWhatsApp).filter_by(pedido_id=pedido.id).order_by(
                HistorialPedidoWhatsApp.fecha.asc(), HistorialPedidoWhatsApp.id.asc()
            ).all()
        return self.db.query(EventoIntegracionWeb).filter_by(
            plataforma=pedido.plataforma,
            external_order_id=pedido.external_order_id,
        ).order_by(EventoIntegracionWeb.recibido_en.asc(), EventoIntegracionWeb.id.asc()).all()

    def actor(self, usuario_id: int | None) -> Usuario | None:
        return self.db.get(Usuario, usuario_id) if usuario_id is not None else None

    def pedido_mayorista_cancelado(self, pedido_id: int) -> bool:
        return self.db.query(CancelacionExcepcionalPedidoMayorista.id).filter_by(pedido_id=pedido_id).first() is not None
