from uuid import uuid4

from fastapi import HTTPException

from app.core.permisos import validar_permiso
from app.domain.pedido_consolidado import ConsolidadoPedidosColeccion
from app.repositories.pedido_consolidado_repository import (
    PedidoConsolidadoRepository,
)


class PedidoConsolidadoService:
    def __init__(self, repo: PedidoConsolidadoRepository):
        self.repo = repo

    @staticmethod
    def _error(codigo: str, mensaje: str, status_code: int):
        return HTTPException(
            status_code=status_code,
            detail={
                "codigo": codigo,
                "message": mensaje,
                "detalle": [],
            },
        )

    def _autorizar(self, usuario_id: int):
        if not self.repo.es_administrador(usuario_id):
            validar_permiso(
                self.repo.db,
                usuario_id,
                "MOD-03",
                "COLECCIONES",
                "CONSULTAR",
            )

    def consultar_consolidado(
        self,
        coleccion_id: int,
        usuario_id: int,
    ) -> dict:
        self._autorizar(usuario_id)

        coleccion = self.repo.obtener_coleccion(coleccion_id)
        if coleccion is None:
            raise self._error(
                "COLLECTION_NOT_FOUND",
                "La colección indicada no existe.",
                404,
            )

        consolidado = ConsolidadoPedidosColeccion(
            coleccion_id=coleccion.id,
            coleccion=coleccion.nombre,
            codigo_coleccion=coleccion.codigo,
        )

        for pedido, linea in self.repo.obtener_lineas_confirmadas(
            coleccion_id
        ):
            consolidado.agregar_linea(pedido, linea)

        return {
            "success": True,
            "message": "Pedidos de la colección consolidados correctamente.",
            "data": consolidado.a_dict(),
            "trace_id": str(uuid4()),
        }