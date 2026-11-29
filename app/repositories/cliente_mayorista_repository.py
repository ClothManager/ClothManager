from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.domain.catalogo import CatalogoParametro, ValorParametro
from app.domain.cliente_mayorista import (
    ClienteMayorista,
    HistorialClasificacionCliente,
)
from app.domain.usuario import Rol, UsuarioRol


class ClienteMayoristaRepository:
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

    def obtener_valor_catalogo_activo(
        self,
        catalogo_codigo: str,
        valor_id: int,
    ) -> ValorParametro | None:
        return (
            self.db.query(ValorParametro)
            .join(
                CatalogoParametro,
                CatalogoParametro.id == ValorParametro.catalogo_id,
            )
            .filter(
                ValorParametro.id == valor_id,
                ValorParametro.activo.is_(True),
                CatalogoParametro.codigo == catalogo_codigo,
                CatalogoParametro.activo.is_(True),
            )
            .first()
        )

    def obtener_valor_por_id(self, valor_id: int) -> ValorParametro | None:
        return self.db.get(ValorParametro, valor_id)

    def obtener_por_id(self, cliente_id: int) -> ClienteMayorista | None:
        return self.db.get(ClienteMayorista, cliente_id)

    def obtener_detalle(self, cliente_id: int):
        cliente = self.obtener_por_id(cliente_id)
        if cliente is None:
            return None

        tipo_documento = self.obtener_valor_por_id(
            cliente.tipo_documento_id
        )
        tipo_mayorista = self.obtener_valor_por_id(
            cliente.tipo_mayorista_id
        )

        if tipo_documento is None or tipo_mayorista is None:
            return None

        return cliente, tipo_documento, tipo_mayorista

    def obtener_por_identificacion(
        self,
        tipo_documento_id: int,
        identificacion: str,
        excluir_id: int | None = None,
    ) -> ClienteMayorista | None:
        consulta = self.db.query(ClienteMayorista).filter(
            ClienteMayorista.tipo_documento_id == tipo_documento_id,
            func.lower(ClienteMayorista.identificacion)
            == identificacion.strip().lower(),
        )

        if excluir_id is not None:
            consulta = consulta.filter(ClienteMayorista.id != excluir_id)

        return consulta.first()

    def listar(
        self,
        buscar: str | None,
        tipo_mayorista_id: int | None,
        estado: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[ClienteMayorista], int]:
        consulta = self.db.query(ClienteMayorista)

        if buscar:
            termino = f"%{buscar.strip()}%"
            consulta = consulta.filter(
                or_(
                    ClienteMayorista.identificacion.ilike(termino),
                    ClienteMayorista.nombre_razon_social.ilike(termino),
                    ClienteMayorista.correo.ilike(termino),
                    ClienteMayorista.telefono.ilike(termino),
                )
            )

        if tipo_mayorista_id is not None:
            consulta = consulta.filter(
                ClienteMayorista.tipo_mayorista_id
                == tipo_mayorista_id
            )

        if estado:
            consulta = consulta.filter(
                ClienteMayorista.estado == estado.upper()
            )

        total = consulta.count()
        clientes = (
            consulta.order_by(ClienteMayorista.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return clientes, total

    def agregar(self, cliente: ClienteMayorista) -> ClienteMayorista:
        self.db.add(cliente)
        self.db.flush()
        return cliente

    def agregar_historial(
        self,
        historial: HistorialClasificacionCliente,
    ) -> None:
        self.db.add(historial)
        self.db.flush()

    def actualizar_si_version_coincide(
        self,
        cliente_id: int,
        version: int,
        cambios: dict,
    ) -> bool:
        filas = (
            self.db.query(ClienteMayorista)
            .filter(
                ClienteMayorista.id == cliente_id,
                ClienteMayorista.version == version,
            )
            .update(cambios, synchronize_session=False)
        )
        return filas == 1

    def guardar(self) -> None:
        self.db.commit()

    def deshacer(self) -> None:
        self.db.rollback()