from sqlalchemy.orm import Session, joinedload

from app.domain.coleccion import Coleccion
from app.domain.orden_trazo import OrdenTrazo
from app.domain.parametro import Color
from app.domain.plan_unidades_local import PlanProduccionColeccionSnapshot
from app.domain.referencia import Referencia


class OrdenTrazoRepository:
    def __init__(self, db: Session):
        self.db = db

    def es_administrador(self, usuario_id: int) -> bool:
        from app.domain.usuario import Rol, UsuarioRol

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

    def obtener_plan(self, plan_id: int):
        return self.db.get(PlanProduccionColeccionSnapshot, plan_id)

    def ultimo_plan(self, coleccion_id: int):
        return (
            self.db.query(PlanProduccionColeccionSnapshot)
            .filter_by(coleccion_id=coleccion_id)
            .order_by(PlanProduccionColeccionSnapshot.numero_version.desc())
            .first()
        )

    def orden_variante(
        self,
        coleccion_id: int,
        version_plan_id: int,
        referencia_id: int,
        color_id: int,
    ):
        return (
            self.db.query(OrdenTrazo)
            .options(joinedload(OrdenTrazo.tallas))
            .filter(
                OrdenTrazo.coleccion_id == coleccion_id,
                OrdenTrazo.version_plan_id == version_plan_id,
                OrdenTrazo.referencia_id == referencia_id,
                OrdenTrazo.color_id == color_id,
                OrdenTrazo.estado != "CANCELADA",
            )
            .first()
        )

    def obtener_orden(self, orden_id: int):
        return (
            self.db.query(OrdenTrazo)
            .options(joinedload(OrdenTrazo.tallas))
            .filter(OrdenTrazo.id == orden_id)
            .first()
        )

    def listar_ordenes(
        self,
        coleccion_id: int | None = None,
        referencia_id: int | None = None,
        color_id: int | None = None,
        estado: str | None = None,
    ):
        consulta = self.db.query(OrdenTrazo).options(joinedload(OrdenTrazo.tallas))
        if coleccion_id is not None:
            consulta = consulta.filter(OrdenTrazo.coleccion_id == coleccion_id)
        if referencia_id is not None:
            consulta = consulta.filter(OrdenTrazo.referencia_id == referencia_id)
        if color_id is not None:
            consulta = consulta.filter(OrdenTrazo.color_id == color_id)
        if estado is not None:
            consulta = consulta.filter(OrdenTrazo.estado == estado)
        return consulta.order_by(OrdenTrazo.id.desc()).all()

    def guardar(self, orden: OrdenTrazo) -> None:
        self.db.add(orden)
        self.db.flush()

    def confirmar(self) -> None:
        self.db.commit()

    def deshacer(self) -> None:
        self.db.rollback()
