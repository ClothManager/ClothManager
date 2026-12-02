from sqlalchemy.orm import Session

from app.domain.catalogo import CatalogoParametro, ValorParametro
from app.domain.cliente_mayorista import ClienteMayorista
from app.domain.precio_referencia import PrecioReferencia
from app.domain.referencia import Referencia
from app.domain.usuario import Rol, UsuarioRol


class PrecioClienteRepository:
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

    def obtener_cliente(self, cliente_id: int) -> ClienteMayorista | None:
        return self.db.get(ClienteMayorista, cliente_id)

    def obtener_clasificacion_activa(
        self,
        tipo_mayorista_id: int,
    ) -> ValorParametro | None:
        return (
            self.db.query(ValorParametro)
            .join(
                CatalogoParametro,
                CatalogoParametro.id == ValorParametro.catalogo_id,
            )
            .filter(
                ValorParametro.id == tipo_mayorista_id,
                ValorParametro.activo.is_(True),
                CatalogoParametro.codigo == "TIPO_CLIENTE_MAYORISTA",
                CatalogoParametro.activo.is_(True),
            )
            .first()
        )

    def obtener_referencia(
        self,
        referencia_id: int,
    ) -> Referencia | None:
        return self.db.get(Referencia, referencia_id)

    def obtener_precios(
        self,
        referencia_id: int,
    ) -> PrecioReferencia | None:
        return (
            self.db.query(PrecioReferencia)
            .filter(PrecioReferencia.referencia_id == referencia_id)
            .first()
        )

    def moneda_activa(self, codigo: str) -> bool:
        return (
            self.db.query(ValorParametro.id)
            .join(
                CatalogoParametro,
                CatalogoParametro.id == ValorParametro.catalogo_id,
            )
            .filter(
                CatalogoParametro.codigo == "MONEDA",
                CatalogoParametro.activo.is_(True),
                ValorParametro.codigo == codigo.upper(),
                ValorParametro.activo.is_(True),
            )
            .first()
            is not None
        )