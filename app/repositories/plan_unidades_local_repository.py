from sqlalchemy.orm import Session

from app.domain.coleccion import Coleccion
from app.domain.parametro import Color
from app.domain.plan_unidades_local import (
    PlanProduccionColeccion,
    PlanProduccionColeccionDetalle,
    PlanProduccionColeccionSnapshot,
    ProyeccionVentaLocal,
    ProyeccionVentaLocalHistorial,
    TALLAS_PLAN,
)
from app.domain.referencia import Referencia
from app.repositories.pedido_consolidado_repository import (
    PedidoConsolidadoRepository,
)
from app.domain.usuario import Rol, UsuarioRol


class PlanUnidadesLocalRepository:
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

    def obtener_coleccion(self, coleccion_id: int):
        return self.db.get(Coleccion, coleccion_id)

    def obtener_referencia(self, referencia_id: int):
        return self.db.get(Referencia, referencia_id)

    def obtener_color(self, color_id: int):
        return self.db.get(Color, color_id)

    def obtener_lineas_mayoristas_validas(self, coleccion_id: int):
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
            .order_by(PedidoMayorista.id, PedidoMayoristaLinea.id)
            .all()
        )

    def proyecciones_coleccion(self, coleccion_id: int):
        return (
            self.db.query(ProyeccionVentaLocal)
            .filter(ProyeccionVentaLocal.coleccion_id == coleccion_id)
            .all()
        )

    def obtener_proyeccion(
        self,
        coleccion_id: int,
        referencia_id: int,
        color_id: int,
        talla: str,
        canal: str,
    ):
        return (
            self.db.query(ProyeccionVentaLocal)
            .filter_by(
                coleccion_id=coleccion_id,
                referencia_id=referencia_id,
                color_id=color_id,
                talla=talla,
                canal=canal,
            )
            .first()
        )

    def historial_por_clave(self, clave: str):
        return (
            self.db.query(ProyeccionVentaLocalHistorial)
            .filter_by(clave_idempotencia=clave)
            .first()
        )

    def guardar_historial(self, registro) -> None:
        self.db.add(registro)
        self.db.flush()

    def guardar_proyeccion(self, registro) -> None:
        self.db.add(registro)
        self.db.flush()

    def ultima_version_plan(self, coleccion_id: int):
        return (
            self.db.query(PlanProduccionColeccion)
            .filter_by(coleccion_id=coleccion_id)
            .order_by(PlanProduccionColeccion.numero_version.desc())
            .first()
        )

    def obtener_plan_version(self, coleccion_id: int, version: int):
        return (
            self.db.query(PlanProduccionColeccion)
            .filter_by(
                coleccion_id=coleccion_id,
                numero_version=version,
            )
            .first()
        )

    def detalles_plan(self, plan_id: int):
        return (
            self.db.query(PlanProduccionColeccionDetalle)
            .filter_by(plan_id=plan_id)
            .order_by(
                PlanProduccionColeccionDetalle.referencia_id,
                PlanProduccionColeccionDetalle.color_id,
                PlanProduccionColeccionDetalle.talla,
            )
            .all()
        )

    def guardar_plan(self, plan, detalles: list) -> None:
        self.db.add(plan)
        self.db.flush()

        for detalle in detalles:
            detalle.plan_id = plan.id
            self.db.add(detalle)

        self.db.flush()

    def guardar(self) -> None:
        self.db.commit()

    def deshacer(self) -> None:
        self.db.rollback()

    def obtener_plan_snapshot_por_clave(self, clave: str):
        return (
            self.db.query(PlanProduccionColeccionSnapshot)
            .filter_by(clave_idempotencia=clave)
            .first()
        )

    def ultima_version_snapshot(self, coleccion_id: int):
        return (
            self.db.query(PlanProduccionColeccionSnapshot)
            .filter_by(coleccion_id=coleccion_id)
            .order_by(PlanProduccionColeccionSnapshot.numero_version.desc())
            .first()
        )

    def obtener_version_snapshot(self, coleccion_id: int, version: int):
        return (
            self.db.query(PlanProduccionColeccionSnapshot)
            .filter_by(coleccion_id=coleccion_id, numero_version=version)
            .first()
        )

    def guardar_plan_snapshot(self, plan) -> None:
        self.db.add(plan)
        self.db.flush()

    def lineas_mayoristas_validas(self, coleccion_id: int):
        return PedidoConsolidadoRepository(
            self.db
        ).obtener_lineas_confirmadas(coleccion_id)
