from dataclasses import dataclass, field


TALLAS = ("S", "M", "L", "XL", "XXL")


@dataclass
class ReferenciaColorConsolidada:
    referencia_id: int
    referencia: str
    color_id: int
    color: str
    cantidades_por_talla: dict[str, int] = field(
        default_factory=lambda: {talla: 0 for talla in TALLAS}
    )
    pedidos_ids: set[int] = field(default_factory=set)

    def agregar_linea(self, pedido_id: int, cantidades: dict) -> None:
        self.pedidos_ids.add(pedido_id)

        for talla in TALLAS:
            cantidad = int((cantidades or {}).get(talla, 0))
            if cantidad < 0:
                raise ValueError("Las cantidades no pueden ser negativas")
            self.cantidades_por_talla[talla] += cantidad

    @property
    def cantidad_total(self) -> int:
        return sum(self.cantidades_por_talla.values())

    def a_dict(self) -> dict:
        return {
            "referenciaId": self.referencia_id,
            "referencia": self.referencia,
            "colorId": self.color_id,
            "color": self.color,
            "cantidadesPorTalla": self.cantidades_por_talla,
            "cantidadTotal": self.cantidad_total,
        }


@dataclass
class ConsolidadoPedidosColeccion:
    coleccion_id: int
    coleccion: str
    codigo_coleccion: str
    referencias_color: dict[
        tuple[int, int], ReferenciaColorConsolidada
    ] = field(default_factory=dict)
    pedidos_ids: set[int] = field(default_factory=set)

    def agregar_linea(self, pedido, linea) -> None:
        self.pedidos_ids.add(pedido.id)
        llave = (linea.referencia_id, linea.color_id)

        if llave not in self.referencias_color:
            self.referencias_color[llave] = ReferenciaColorConsolidada(
                referencia_id=linea.referencia_id,
                referencia=linea.referencia_snapshot,
                color_id=linea.color_id,
                color=linea.color_snapshot,
            )

        self.referencias_color[llave].agregar_linea(
            pedido.id,
            linea.cantidades_por_talla,
        )

    def a_dict(self) -> dict:
        referencias = sorted(
            self.referencias_color.values(),
            key=lambda fila: (
                fila.referencia.casefold(),
                fila.color.casefold(),
                fila.referencia_id,
                fila.color_id,
            ),
        )

        return {
            "coleccionId": self.coleccion_id,
            "coleccion": self.coleccion,
            "codigoColeccion": self.codigo_coleccion,
            "pedidosIncluidos": len(self.pedidos_ids),
            "totalUnidades": sum(
                referencia.cantidad_total
                for referencia in referencias
            ),
            "referencias": [
                referencia.a_dict()
                for referencia in referencias
            ],
        }