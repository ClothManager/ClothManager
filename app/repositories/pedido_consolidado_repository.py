from sqlalchemy.orm import Session

from app.domain.coleccion import Coleccion
from app.domain.modificacion_preventa import (
    CancelacionExcepcionalPedidoMayorista,
)
from app.domain.pedido_mayorista import (
    PedidoMayorista,
    PedidoMayoristaLinea,
)
from app.domain.usuario import Rol, UsuarioRol


class PedidoConsolidadoRepository:
    def __init__(self, db: Session):
        self.db = db

    def es_administrador(self, usuario_id: int) -> bool:
        return (
            self.db.query(UsuarioRol)
            .join(Rol, Rol.id == UsuarioRol.rol_id)
            .filter(
                UsuarioRol.usuario_id == usuario_id,
                Rol.codigo.in_(
                    ("ADMINISTRADOR", "SUPERADMINISTRADOR")
                ),
                Rol.activo.is_(True),
            )
            .first()
            is not None
        )

    def obtener_coleccion(self, coleccion_id: int) -> Coleccion | None:
        return self.db.get(Coleccion, coleccion_id)

    def obtener_lineas_confirmadas(self, coleccion_id: int):
        pedido_cancelado = (
            self.db.query(CancelacionExcepcionalPedidoMayorista.id)
            .filter(
                CancelacionExcepcionalPedidoMayorista.pedido_id
                == PedidoMayorista.id
            )
            .exists()
        )

        return (
            self.db.query(PedidoMayorista, PedidoMayoristaLinea)
            .join(
                PedidoMayoristaLinea,
                PedidoMayoristaLinea.pedido_id == PedidoMayorista.id,
            )
            .filter(
                PedidoMayorista.estado == "CONFIRMADO",
                PedidoMayoristaLinea.modalidad == "PREVENTA",
                PedidoMayoristaLinea.coleccion_id == coleccion_id,
                ~pedido_cancelado,
            )
            .order_by(
                PedidoMayorista.id,
                PedidoMayoristaLinea.id,
            )
            .all()
        )