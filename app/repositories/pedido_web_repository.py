import re
import unicodedata

from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from app.domain.catalogo import ValorParametro
from app.domain.coleccion import Coleccion
from app.domain.parametro import Color, Talla
from app.domain.plan_talla_referencia import PlanTallaReferencia
from app.domain.referencia import Referencia
from app.domain.usuario import Rol, UsuarioRol
from app.domain.pedido_web import EventoIntegracionWeb, PedidoWeb


class PedidoWebRepository:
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

    @staticmethod
    def normalizar_componente_sku(valor: str) -> str:
        valor = unicodedata.normalize("NFKD", valor).encode("ascii", "ignore").decode("ascii")
        return re.sub(r"[^A-Z0-9]+", "-", valor.upper()).strip("-")

    def obtener_variante_por_sku(self, sku: str):
        variantes = (
            self.db.query(Referencia, Color, Talla)
            .join(Color, Color.id == Referencia.color_id)
            .join(PlanTallaReferencia, PlanTallaReferencia.referencia_id == Referencia.id)
            .join(Talla, Talla.id == PlanTallaReferencia.talla_id)
            .filter(
                Referencia.activo.is_(True),
                Color.activo.is_(True),
                Talla.activo.is_(True),
                PlanTallaReferencia.cantidad_planeada > 0,
            )
            .all()
        )
        sku_normalizado = self.normalizar_componente_sku(sku)
        for referencia, color, talla in variantes:
            candidato = "-".join((
                self.normalizar_componente_sku(referencia.nombre_referencia),
                self.normalizar_componente_sku(color.nombre),
                self.normalizar_componente_sku(talla.codigo),
            ))
            if candidato == sku_normalizado:
                return referencia, color, talla
        return None

    def obtener_pedido_por_externo(self, plataforma: str, order_id: str) -> PedidoWeb | None:
        return (
            self.db.query(PedidoWeb)
            .options(
                selectinload(PedidoWeb.comprador),
                selectinload(PedidoWeb.direccion),
                selectinload(PedidoWeb.lineas),
            )
            .filter(
                PedidoWeb.plataforma == plataforma,
                PedidoWeb.external_order_id == order_id,
            )
            .first()
        )

    def obtener_evento_por_pedido(self, plataforma: str, order_id: str) -> EventoIntegracionWeb | None:
        return (
            self.db.query(EventoIntegracionWeb)
            .filter(EventoIntegracionWeb.plataforma == plataforma, EventoIntegracionWeb.external_order_id == order_id)
            .order_by(EventoIntegracionWeb.id.desc())
            .first()
        )

    def existe_evento_contenido(self, plataforma: str, order_id: str, hash_contenido: str) -> bool:
        return (
            self.db.query(EventoIntegracionWeb.id)
            .filter(
                EventoIntegracionWeb.plataforma == plataforma,
                EventoIntegracionWeb.external_order_id == order_id,
                EventoIntegracionWeb.hash_contenido == hash_contenido,
            )
            .first()
            is not None
        )
    def obtener_evento(self, plataforma: str, event_id: str) -> EventoIntegracionWeb | None:
        return (
            self.db.query(EventoIntegracionWeb)
            .filter(
                EventoIntegracionWeb.plataforma == plataforma,
                EventoIntegracionWeb.external_event_id == event_id,
            )
            .first()
        )

    def agregar_pedido_y_evento(self, pedido: PedidoWeb, evento: EventoIntegracionWeb) -> None:
        self.db.add(pedido)
        self.db.flush()
        pedido.codigo = f"WEB-{pedido.id:06d}"
        evento.external_order_id = pedido.external_order_id
        self.db.add(evento)
        self.db.commit()
        self.db.refresh(pedido)

    def registrar_evento_conflicto(self, evento: EventoIntegracionWeb) -> None:
        self.db.add(evento)
        self.db.commit()

    def obtener_pedido(self, pedido_id: int) -> PedidoWeb | None:
        return (
            self.db.query(PedidoWeb)
            .options(
                selectinload(PedidoWeb.comprador),
                selectinload(PedidoWeb.direccion),
                selectinload(PedidoWeb.lineas),
            )
            .filter(PedidoWeb.id == pedido_id)
            .first()
        )

    def listar_pedidos(
        self,
        estado: str | None,
        desde,
        hasta,
        page: int,
        page_size: int,
    ) -> tuple[list[PedidoWeb], int]:
        consulta = self.db.query(PedidoWeb)
        if estado:
            consulta = consulta.filter(PedidoWeb.estado == estado)
        if desde:
            consulta = consulta.filter(PedidoWeb.recibido_en >= desde)
        if hasta:
            consulta = consulta.filter(PedidoWeb.recibido_en <= hasta)
        total = consulta.count()
        filas = (
            consulta.options(
                selectinload(PedidoWeb.comprador),
                selectinload(PedidoWeb.direccion),
                selectinload(PedidoWeb.lineas),
            )
            .order_by(PedidoWeb.recibido_en.desc(), PedidoWeb.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return filas, total

    def guardar(self) -> None:
        self.db.commit()

    def deshacer(self) -> None:
        self.db.rollback()