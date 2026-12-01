from sqlalchemy.orm import Session, joinedload

from app.domain.catalogo import CatalogoParametro, ValorParametro
from app.domain.cliente_mayorista import ClienteMayorista
from app.domain.coleccion import Coleccion
from app.domain.parametro import Color, Talla
from app.domain.plan_talla_referencia import PlanTallaReferencia
from app.domain.precio_referencia import PrecioReferencia
from app.domain.referencia import Referencia
from app.domain.pedido_mayorista import HistorialPedidoMayorista, PedidoMayorista
from app.domain.modificacion_preventa import CancelacionExcepcionalPedidoMayorista
from app.domain.usuario import Rol, UsuarioRol


class PedidoMayoristaRepository:
    def __init__(self, db: Session):
        self.db = db

    def es_administrador(self, usuario_id: int) -> bool:
        return self.db.query(UsuarioRol).join(Rol, Rol.id == UsuarioRol.rol_id).filter(
            UsuarioRol.usuario_id == usuario_id, Rol.codigo.in_(("ADMINISTRADOR", "SUPERADMINISTRADOR")), Rol.activo.is_(True)
        ).first() is not None

    def cliente(self, cliente_id: int):
        return self.db.get(ClienteMayorista, cliente_id)

    def clasificacion(self, clasificacion_id: int):
        return self.db.query(ValorParametro).join(CatalogoParametro, CatalogoParametro.id == ValorParametro.catalogo_id).filter(
            ValorParametro.id == clasificacion_id, ValorParametro.activo.is_(True),
            CatalogoParametro.codigo == "TIPO_CLIENTE_MAYORISTA", CatalogoParametro.activo.is_(True)
        ).first()

    def moneda_activa(self, codigo: str) -> bool:
        return self.db.query(ValorParametro.id).join(CatalogoParametro, CatalogoParametro.id == ValorParametro.catalogo_id).filter(
            ValorParametro.codigo == codigo.upper(), ValorParametro.activo.is_(True),
            CatalogoParametro.codigo == "MONEDA", CatalogoParametro.activo.is_(True)
        ).first() is not None

    def referencia_color(self, referencia_id: int, color_id: int):
        return self.db.query(Referencia, Color).join(Color, Color.id == Referencia.color_id).filter(
            Referencia.id == referencia_id, Color.id == color_id
        ).first()

    def precio(self, referencia_id: int):
        return self.db.query(PrecioReferencia).filter_by(referencia_id=referencia_id).first()

    def plan_tallas(self, referencia_id: int):
        filas = (self.db.query(Talla.codigo, PlanTallaReferencia.cantidad_planeada)
                 .join(PlanTallaReferencia, PlanTallaReferencia.talla_id == Talla.id)
                 .filter(PlanTallaReferencia.referencia_id == referencia_id).all())
        return {codigo: cantidad for codigo, cantidad in filas}

    def coleccion(self, coleccion_id: int):
        return self.db.get(Coleccion, coleccion_id)

    def pedido(self, pedido_id: int):
        return self.db.query(PedidoMayorista).options(joinedload(PedidoMayorista.lineas)).filter(PedidoMayorista.id == pedido_id).first()

    def pedido_cancelado(self, pedido_id: int) -> bool:
        return self.db.query(CancelacionExcepcionalPedidoMayorista.id).filter_by(pedido_id=pedido_id).first() is not None

    def por_idempotencia(self, clave: str):
        return self.db.query(PedidoMayorista).options(joinedload(PedidoMayorista.lineas)).filter_by(idempotency_key=clave).first()

    def listar(self, cliente_id=None, estado=None, modalidad=None, desde=None, hasta=None, page=1, page_size=50):
        q = self.db.query(PedidoMayorista)
        if cliente_id: q = q.filter(PedidoMayorista.cliente_id == cliente_id)
        cancelacion = self.db.query(CancelacionExcepcionalPedidoMayorista.id).filter(
            CancelacionExcepcionalPedidoMayorista.pedido_id == PedidoMayorista.id
        ).exists()
        estado = estado.upper() if estado else None
        if estado == "CANCELADO": q = q.filter(cancelacion)
        elif estado == "CONFIRMADO": q = q.filter(PedidoMayorista.estado == estado, ~cancelacion)
        elif estado: q = q.filter(PedidoMayorista.estado == estado)
        if modalidad: q = q.filter(PedidoMayorista.lineas.any(modalidad=modalidad))
        if desde: q = q.filter(PedidoMayorista.fecha_pedido >= desde)
        if hasta: q = q.filter(PedidoMayorista.fecha_pedido <= hasta)
        total = q.count()
        rows = q.options(joinedload(PedidoMayorista.lineas)).order_by(PedidoMayorista.fecha_pedido.desc(), PedidoMayorista.id.desc()).offset((page-1)*page_size).limit(page_size).all()
        return rows, total

    def agregar(self, pedido):
        self.db.add(pedido); self.db.flush(); return pedido

    def guardar(self): self.db.commit()
    def deshacer(self): self.db.rollback()

    def registrar_historial(self, pedido_id, actor_id, accion, anterior=None, nuevo=None, motivo=None):
        self.db.add(HistorialPedidoMayorista(pedido_id=pedido_id, actor_id=actor_id, accion=accion, estado_anterior=anterior, estado_nuevo=nuevo, motivo=motivo)); self.db.flush()

    def historial(self, pedido_id):
        return self.db.query(HistorialPedidoMayorista).filter_by(pedido_id=pedido_id).order_by(HistorialPedidoMayorista.fecha_hora, HistorialPedidoMayorista.id).all()
