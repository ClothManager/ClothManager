from sqlalchemy.orm import Session, joinedload

from app.domain.cliente_mayorista import ClienteMayorista
from app.domain.catalogo import CatalogoParametro, ValorParametro
from app.domain.parametro import Color, Talla
from app.domain.plan_talla_referencia import PlanTallaReferencia
from app.domain.precio_referencia import PrecioReferencia
from app.domain.referencia import Referencia
from app.domain.pedido_whatsapp import HistorialPedidoWhatsApp, PedidoWhatsApp, PedidoWhatsAppLinea


class PedidoWhatsAppRepository:
    def __init__(self, db: Session):
        self.db = db

    def permiso_administrativo(self, usuario_id: int) -> bool:
        from app.domain.usuario import Rol, UsuarioRol
        return self.db.query(UsuarioRol).join(Rol, Rol.id == UsuarioRol.rol_id).filter(
            UsuarioRol.usuario_id == usuario_id, Rol.codigo == "ADMINISTRADOR", Rol.activo.is_(True)
        ).first() is not None

    def buscar_variante(self, referencia_id: int, talla_id: int):
        return (
            self.db.query(Referencia, Color, Talla, PrecioReferencia)
            .join(Color, Color.id == Referencia.color_id)
            .join(Talla, Talla.id == talla_id)
            .join(PlanTallaReferencia, (PlanTallaReferencia.referencia_id == Referencia.id) & (PlanTallaReferencia.talla_id == Talla.id))
            .join(PrecioReferencia, PrecioReferencia.referencia_id == Referencia.id)
            .filter(Referencia.id == referencia_id, Referencia.activo.is_(True), Color.activo.is_(True), Talla.activo.is_(True), PlanTallaReferencia.cantidad_planeada > 0)
            .first()
        )

    def obtener_moneda_activa(self, codigo: str):
        return (self.db.query(ValorParametro).join(CatalogoParametro, CatalogoParametro.id == ValorParametro.catalogo_id)
                .filter(CatalogoParametro.codigo == "MONEDA", CatalogoParametro.activo.is_(True),
                        ValorParametro.codigo == codigo, ValorParametro.activo.is_(True)).first())

    def obtener(self, pedido_id: int):
        return self.db.query(PedidoWhatsApp).options(joinedload(PedidoWhatsApp.lineas)).filter(PedidoWhatsApp.id == pedido_id).first()

    def obtener_por_clave(self, clave: str):
        return self.db.query(PedidoWhatsApp).options(joinedload(PedidoWhatsApp.lineas)).filter(PedidoWhatsApp.clave_idempotencia == clave).first()

    def listar(self, estado=None, cliente=None, responsable=None, desde=None, hasta=None, page=1, page_size=50):
        q = self.db.query(PedidoWhatsApp)
        if estado: q = q.filter(PedidoWhatsApp.estado == estado)
        if cliente: q = q.filter(PedidoWhatsApp.cliente_nombre.ilike(f"%{cliente}%"))
        if responsable: q = q.filter(PedidoWhatsApp.creado_por == responsable)
        if desde: q = q.filter(PedidoWhatsApp.creado_en >= desde)
        if hasta: q = q.filter(PedidoWhatsApp.creado_en <= hasta)
        total = q.count()
        rows = q.options(joinedload(PedidoWhatsApp.lineas)).order_by(PedidoWhatsApp.creado_en.desc(), PedidoWhatsApp.id.desc()).offset((page-1)*page_size).limit(page_size).all()
        return rows, total

    def agregar(self, objeto):
        self.db.add(objeto)
        self.db.flush()
        return objeto

    def guardar(self): self.db.commit()
    def deshacer(self): self.db.rollback()

    def registrar_historial(self, pedido_id: int, responsable_id: int, accion: str, detalle=None):
        self.db.add(HistorialPedidoWhatsApp(pedido_id=pedido_id, responsable_id=responsable_id, accion=accion, detalle=detalle))
        self.db.flush()

    def historial(self, pedido_id: int):
        return self.db.query(HistorialPedidoWhatsApp).filter_by(pedido_id=pedido_id).order_by(HistorialPedidoWhatsApp.fecha, HistorialPedidoWhatsApp.id).all()
