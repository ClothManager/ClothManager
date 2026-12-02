from sqlalchemy.orm import Session

from app.domain.ejecucion_corte import (
    AsignacionCortador,
    CierreCorte,
    RegistroCorte,
)
from app.domain.orden_trazo import OrdenTrazo
from app.domain.usuario import Rol, Usuario, UsuarioRol


class EjecucionCorteRepository:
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

    def asignaciones_orden(self, orden_id: int):
        return (
            self.db.query(AsignacionCortador)
            .filter_by(orden_trazo_id=orden_id)
            .order_by(AsignacionCortador.id)
            .all()
        )

    def obtener_asignacion(self, asignacion_id: int):
        return self.db.get(AsignacionCortador, asignacion_id)

    def asignacion_cortador(self, orden_id: int, cortador_id: int):
        return (
            self.db.query(AsignacionCortador)
            .filter_by(orden_trazo_id=orden_id, cortador_id=cortador_id)
            .first()
        )

    def reportes_orden(self, orden_id: int):
        return (
            self.db.query(RegistroCorte)
            .filter_by(orden_trazo_id=orden_id)
            .order_by(RegistroCorte.id)
            .all()
        )

    def reporte_por_clave(self, clave: str):
        return (
            self.db.query(RegistroCorte)
            .filter_by(clave_idempotencia=clave)
            .first()
        )

    def cierre_orden(self, orden_id: int):
        return (
            self.db.query(CierreCorte)
            .filter_by(orden_trazo_id=orden_id)
            .first()
        )

    def guardar_asignaciones(self, asignaciones: list[AsignacionCortador]) -> None:
        self.db.add_all(asignaciones)
        self.db.flush()

    def guardar_reporte(self, reporte: RegistroCorte) -> None:
        self.db.add(reporte)
        self.db.flush()

    def guardar_cierre(self, cierre: CierreCorte) -> None:
        self.db.add(cierre)
        self.db.flush()

    def confirmar(self) -> None:
        self.db.commit()

    def deshacer(self) -> None:
        self.db.rollback()
