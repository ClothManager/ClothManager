import re

from pydantic import BaseModel, Field, StrictInt, field_validator
from typing import Any, Literal
from datetime import date, datetime
from decimal import Decimal
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    field_validator,
    model_validator,
)


AREAS_VALIDAS = {
    "ADMINISTRACION",
    "PRODUCCION",
    "BODEGA",
    "VENTAS",
    "CONTABILIDAD",
}

ESTADOS_VALIDOS = {"ACTIVO", "INACTIVO"}

TALLAS_VALIDAS_PLAN = {"S", "M", "L", "XL", "XXL"}
MAX_CANTIDAD_PLAN = 1_000_000


class DatosUsuario(BaseModel):
    nombres: str = Field(min_length=1, max_length=80)
    apellidos: str = Field(min_length=1, max_length=80)
    correo: str = Field(min_length=5, max_length=254)
    nombre_usuario: str = Field(min_length=1, max_length=50)
    area: str

    @field_validator("correo")
    @classmethod
    def validar_correo(cls, valor: str) -> str:
        valor = valor.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", valor):
            raise ValueError("El correo debe tener un formato válido")
        return valor

    @field_validator("nombre_usuario")
    @classmethod
    def normalizar_nombre_usuario(cls, valor: str) -> str:
        valor = valor.strip().lower()
        if not valor:
            raise ValueError("El nombre de usuario no puede estar vacío")
        return valor

    @field_validator("nombres", "apellidos")
    @classmethod
    def limpiar_nombres(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("Este campo no puede estar vacío")
        return valor

    @field_validator("area")
    @classmethod
    def validar_area(cls, valor: str) -> str:
        valor = valor.strip().upper()
        if valor not in AREAS_VALIDAS:
            raise ValueError("El área indicada no está permitida")
        return valor


class UsuarioCrear(DatosUsuario):
    roles: list[str] = Field(default_factory=list)
    estado: str = "ACTIVO"

    @field_validator("roles")
    @classmethod
    def normalizar_roles(cls, valores: list[str]) -> list[str]:
        return [valor.strip().upper() for valor in valores]

    @field_validator("estado")
    @classmethod
    def validar_estado(cls, valor: str) -> str:
        valor = valor.strip().upper()
        if valor not in ESTADOS_VALIDOS:
            raise ValueError("El estado debe ser ACTIVO o INACTIVO")
        return valor


class UsuarioActualizar(BaseModel):
    nombres: str | None = Field(default=None, min_length=1, max_length=80)
    apellidos: str | None = Field(default=None, min_length=1, max_length=80)
    correo: str | None = Field(default=None, min_length=5, max_length=254)
    nombre_usuario: str | None = Field(default=None, min_length=1, max_length=50)
    area: str | None = None
    estado: str | None = None

    @field_validator("correo")
    @classmethod
    def validar_correo(cls, valor: str | None) -> str | None:
        if valor is None:
            return None

        valor = valor.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", valor):
            raise ValueError("El correo debe tener un formato válido")
        return valor

    @field_validator("nombre_usuario")
    @classmethod
    def normalizar_nombre_usuario(
        cls,
        valor: str | None,
    ) -> str | None:
        if valor is None:
            return None

        valor = valor.strip().lower()
        if not valor:
            raise ValueError("El nombre de usuario no puede estar vacío")
        return valor

    @field_validator("nombres", "apellidos")
    @classmethod
    def limpiar_nombres_actualizados(
        cls,
        valor: str | None,
    ) -> str | None:
        if valor is None:
            return None

        valor = valor.strip()
        if not valor:
            raise ValueError("Este campo no puede estar vacío")
        return valor

    @field_validator("area")
    @classmethod
    def validar_area_actualizada(cls, valor: str | None) -> str | None:
        if valor is None:
            return None

        valor = valor.strip().upper()
        if valor not in AREAS_VALIDAS:
            raise ValueError("El área indicada no está permitida")
        return valor

    @field_validator("estado")
    @classmethod
    def validar_estado_actualizado(
        cls,
        valor: str | None,
    ) -> str | None:
        if valor is None:
            return None

        valor = valor.strip().upper()
        if valor not in ESTADOS_VALIDOS:
            raise ValueError("El estado debe ser ACTIVO o INACTIVO")
        return valor


class RolResumen(BaseModel):
    codigo: str
    nombre: str

    model_config = ConfigDict(from_attributes=True)


class UsuarioRespuesta(BaseModel):
    id: int
    nombres: str
    apellidos: str
    correo: str
    nombre_usuario: str
    area: str
    estado: str
    creado_en: datetime | None = None
    roles: list[str] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class RolCrear(BaseModel):
    codigo: str = Field(min_length=2, max_length=40)
    nombre: str = Field(min_length=1, max_length=80)
    descripcion: str | None = Field(default=None, max_length=250)

    @field_validator("codigo")
    @classmethod
    def normalizar_codigo_rol(cls, valor: str) -> str:
        return valor.strip().upper()

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre_rol(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre del rol no puede estar vacío")
        return valor


class RolActualizar(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=80)
    descripcion: str | None = Field(default=None, max_length=250)
    activo: bool | None = None

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre_actualizado(cls, valor: str | None) -> str | None:
        if valor is None:
            return None

        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre del rol no puede estar vacío")
        return valor


class RolesActualizar(BaseModel):
    roles: list[str]

    @field_validator("roles")
    @classmethod
    def normalizar_roles(cls, valores: list[str]) -> list[str]:
        return [valor.strip().upper() for valor in valores]


class PermisoEntrada(BaseModel):
    modulo: str = Field(min_length=1, max_length=30)
    recurso: str = Field(min_length=1, max_length=50)
    accion: str = Field(min_length=1, max_length=30)

    @field_validator("modulo", "recurso", "accion")
    @classmethod
    def normalizar_codigo_permiso(cls, valor: str) -> str:
        return valor.strip().upper()


class PermisosRolActualizar(BaseModel):
    permisos: list[PermisoEntrada]


class PermisoRespuesta(PermisoEntrada):
    id: int
    activo: bool

    model_config = ConfigDict(from_attributes=True)


class RolRespuesta(BaseModel):
    id: int
    codigo: str
    nombre: str
    descripcion: str | None = None
    activo: bool
    permisos: list[PermisoRespuesta] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class ActivarCredenciales(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    contrasena: str = Field(min_length=12, max_length=128)


class LoginRequest(BaseModel):
    identificador: str = Field(min_length=1, max_length=254)
    contrasena: str = Field(min_length=1, max_length=128)


class RenovarSesionRequest(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=200)


class CambiarContrasenaRequest(BaseModel):
    contrasena_actual: str = Field(min_length=1, max_length=128)
    contrasena_nueva: str = Field(min_length=12, max_length=128)


class SolicitarRecuperacionRequest(BaseModel):
    correo: str = Field(min_length=5, max_length=254)

    @field_validator("correo")
    @classmethod
    def validar_correo_recuperacion(cls, valor: str) -> str:
        valor = valor.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", valor):
            raise ValueError("El correo debe tener un formato válido")
        return valor


class ConfirmarRecuperacionRequest(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    contrasena_nueva: str = Field(min_length=12, max_length=128)


class TokenRespuesta(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    expires_in: int
    usuario_id: int
    nombre_usuario: str


class ColorCrear(BaseModel):
    nombre: str = Field(min_length=2, max_length=60)

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre_color(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre no puede estar vacío")
        return valor


class ColorActualizar(BaseModel):
    nombre: str = Field(min_length=2, max_length=60)
    version: int = Field(ge=1)

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre_color_actualizado(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre no puede estar vacío")
        return valor


class ColorRespuesta(BaseModel):
    id: int
    codigo: str
    nombre: str
    activo: bool
    version: int

    model_config = ConfigDict(from_attributes=True)


class TallaRespuesta(BaseModel):
    id: int
    codigo: str
    nombre: str
    orden: int
    activo: bool

    model_config = ConfigDict(from_attributes=True)


class ColorEstadoActualizar(BaseModel):
    activo: bool
    version: int = Field(ge=1)
    motivo: str = Field(min_length=5, max_length=250)

    @field_validator("motivo")
    @classmethod
    def limpiar_motivo(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El motivo no puede estar vacío")
        return valor


class CatalogoCrear(BaseModel):
    codigo: str = Field(min_length=2, max_length=40)
    nombre: str = Field(min_length=2, max_length=100)
    descripcion: str | None = Field(default=None, max_length=250)

    @field_validator("codigo")
    @classmethod
    def normalizar_codigo_catalogo(cls, valor: str) -> str:
        valor = valor.strip().upper()
        if not valor:
            raise ValueError("El código no puede estar vacío")
        return valor

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre_catalogo(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre no puede estar vacío")
        return valor


class CatalogoActualizar(BaseModel):
    nombre: str = Field(min_length=2, max_length=100)
    descripcion: str | None = Field(default=None, max_length=250)
    version: int = Field(ge=1)

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre_catalogo_actualizado(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre no puede estar vacío")
        return valor


class CatalogoEstadoActualizar(BaseModel):
    activo: bool
    version: int = Field(ge=1)
    motivo: str = Field(min_length=5, max_length=250)

    @field_validator("motivo")
    @classmethod
    def limpiar_motivo_catalogo(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El motivo no puede estar vacío")
        return valor


class ValorParametroCrear(BaseModel):
    codigo: str = Field(min_length=1, max_length=40)
    nombre: str = Field(min_length=1, max_length=100)
    orden: int = Field(default=1, ge=1)

    @field_validator("codigo")
    @classmethod
    def normalizar_codigo_valor(cls, valor: str) -> str:
        valor = valor.strip().upper()
        if not valor:
            raise ValueError("El código no puede estar vacío")
        return valor

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre_valor(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre no puede estar vacío")
        return valor


class ValorParametroActualizar(BaseModel):
    nombre: str = Field(min_length=1, max_length=100)
    orden: int = Field(ge=1)
    version: int = Field(ge=1)

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre_valor_actualizado(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre no puede estar vacío")
        return valor


class ValorParametroEstadoActualizar(BaseModel):
    activo: bool
    version: int = Field(ge=1)
    motivo: str = Field(min_length=5, max_length=250)

    @field_validator("motivo")
    @classmethod
    def limpiar_motivo_valor(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El motivo no puede estar vacío")
        return valor


class ColeccionCrear(BaseModel):
    nombre: str = Field(min_length=1, max_length=100)
    anio: int = Field(ge=2000, le=2200)
    fecha_inicio: date
    fecha_inicio_preventa: date
    fecha_cierre_preventa: date
    fecha_entrega: date

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre_coleccion(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre no puede estar vacío")
        return valor


class ColeccionActualizar(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=100)
    anio: int | None = Field(default=None, ge=2000, le=2200)
    fecha_inicio: date | None = None
    fecha_inicio_preventa: date | None = None
    fecha_cierre_preventa: date | None = None
    fecha_entrega: date | None = None
    estado: str | None = None
    version: int = Field(ge=1)

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre_actualizado(
        cls,
        valor: str | None,
    ) -> str | None:
        if valor is None:
            return None

        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre no puede estar vacío")
        return valor

    @field_validator("estado")
    @classmethod
    def validar_estado_coleccion(
        cls,
        valor: str | None,
    ) -> str | None:
        if valor is None:
            return None

        valor = valor.strip().upper()
        if valor not in {"EN_CURSO", "COMPLETADA"}:
            raise ValueError("El estado debe ser EN_CURSO o COMPLETADA")
        return valor


class ReferenciaCrear(BaseModel):
    codigo: str = Field(min_length=1, max_length=30)
    nombre_referencia: str = Field(min_length=1, max_length=100)
    coleccion_id: int = Field(gt=0)
    color_id: int = Field(gt=0)
    categoria_id: int = Field(gt=0)

    @field_validator("codigo")
    @classmethod
    def normalizar_codigo_referencia(cls, valor: str) -> str:
        valor = valor.strip().upper()
        if not valor:
            raise ValueError("El código no puede estar vacío")
        return valor

    @field_validator("nombre_referencia")
    @classmethod
    def limpiar_nombre_referencia(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre de referencia no puede estar vacío")
        return valor


class ReferenciaColorResumen(BaseModel):
    id: int
    codigo: str
    nombre: str

    model_config = ConfigDict(from_attributes=True)


class ReferenciaColeccionResumen(BaseModel):
    id: int
    codigo: str
    nombre: str
    anio: int

    model_config = ConfigDict(from_attributes=True)


class ReferenciaCategoriaResumen(BaseModel):
    id: int
    codigo: str
    nombre: str

    model_config = ConfigDict(from_attributes=True)


class ReferenciaRespuesta(BaseModel):
    id: int
    codigo: str
    nombre_referencia: str
    color: ReferenciaColorResumen
    coleccion: ReferenciaColeccionResumen
    anio: int
    categoria: ReferenciaCategoriaResumen
    activo: bool
    version: int

    model_config = ConfigDict(from_attributes=True)


class CantidadesTallaActualizar(BaseModel):
    cantidades_planeadas: dict[str, StrictInt] = Field(
        default_factory=dict,
        alias="cantidadesPlaneadas",
    )

    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
    )

    @field_validator("cantidades_planeadas")
    @classmethod
    def validar_cantidades(
        cls,
        valores: dict[str, int],
    ) -> dict[str, int]:
        normalizadas: dict[str, int] = {}

        for talla, cantidad in valores.items():
            codigo_talla = talla.strip().upper()

            if codigo_talla not in TALLAS_VALIDAS_PLAN:
                raise ValueError(
                    "Solo se permiten las tallas S, M, L, XL y XXL"
                )

            if codigo_talla in normalizadas:
                raise ValueError(f"La talla {codigo_talla} está repetida")

            if cantidad < 0:
                raise ValueError("Las cantidades no pueden ser negativas")

            if cantidad > MAX_CANTIDAD_PLAN:
                raise ValueError("La cantidad supera el límite permitido")

            normalizadas[codigo_talla] = cantidad

        return normalizadas
class PreciosReferenciaActualizar(BaseModel):
    costo_produccion: Decimal = Field(
        ge=Decimal("0"),
        max_digits=12,
        decimal_places=2,
        alias="costoProduccion",
    )
    precio_detal: Decimal = Field(
        ge=Decimal("0"),
        max_digits=12,
        decimal_places=2,
        alias="precioDetal",
    )
    precio_mayorista_nacional: Decimal = Field(
        ge=Decimal("0"),
        max_digits=12,
        decimal_places=2,
        alias="precioMayoristaNacional",
    )
    precio_mayorista_exportacion: Decimal = Field(
        ge=Decimal("0"),
        max_digits=12,
        decimal_places=2,
        alias="precioMayoristaExportacion",
    )
    moneda: str = Field(
        min_length=3,
        max_length=3,
    )

    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
    )

    @field_validator("moneda")
    @classmethod
    def normalizar_moneda(cls, valor: str) -> str:
        valor = valor.strip().upper()

        if not re.fullmatch(r"[A-Z]{3}", valor):
            raise ValueError(
                "La moneda debe ser un código de tres letras, como COP o USD"
            )

        return valor
class InsumoCrear(BaseModel):
    codigo: str = Field(min_length=1, max_length=30)
    nombre: str = Field(min_length=1, max_length=100)
    tipo_insumo_id: int = Field(gt=0, alias="tipoInsumoId")
    unidad_medida_id: int = Field(gt=0, alias="unidadMedidaId")
    costo_referencia: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        max_digits=12,
        decimal_places=2,
        alias="costoReferencia",
    )

    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
    )

    @field_validator("codigo")
    @classmethod
    def normalizar_codigo_insumo(cls, valor: str) -> str:
        valor = valor.strip().upper()
        if not valor:
            raise ValueError("El código no puede estar vacío")
        return valor

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre_insumo(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre no puede estar vacío")
        return valor


class RequerimientoInsumoEntrada(BaseModel):
    insumo_id: int = Field(gt=0, alias="insumoId")
    cantidad: Decimal = Field(
        gt=Decimal("0"),
        max_digits=12,
        decimal_places=3,
    )
    unidad_medida_id: int = Field(gt=0, alias="unidadMedidaId")

    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
    )

class RequerimientosInsumoActualizar(BaseModel):
    base_calculo: Literal["POR_UNIDAD", "POR_LOTE"] = Field(
        alias="baseCalculo"
    )
    insumos: list[RequerimientoInsumoEntrada] = Field(
        default_factory=list,
        max_length=100,
    )

    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
    )

    @field_validator("insumos")
    @classmethod
    def validar_insumos_sin_duplicados(
        cls,
        valores: list[RequerimientoInsumoEntrada],
    ) -> list[RequerimientoInsumoEntrada]:
        ids = [item.insumo_id for item in valores]

        if len(ids) != len(set(ids)):
            raise ValueError(
                "No se puede repetir un insumo en la misma base de cálculo"
            )

        return valores
class ProveedorCrear(BaseModel):
    identificacion: str = Field(min_length=3, max_length=30)
    nombre_razon_social: str = Field(min_length=2, max_length=120)
    telefono: str | None = Field(default=None, max_length=30)
    correo: str | None = Field(default=None, max_length=254)

    model_config = ConfigDict(extra="forbid")

    @field_validator("identificacion", "nombre_razon_social")
    @classmethod
    def limpiar_texto_proveedor(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El campo no puede estar vacío")
        return valor

    @field_validator("correo")
    @classmethod
    def normalizar_correo_proveedor(
        cls,
        valor: str | None,
    ) -> str | None:
        if valor is None:
            return None
        valor = valor.strip().lower()
        if valor and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", valor):
            raise ValueError("El correo no tiene un formato válido")
        return valor or None


class CompraInsumoLineaCrear(BaseModel):
    insumo_id: int = Field(gt=0, alias="insumoId")
    cantidad_solicitada: Decimal = Field(
        gt=Decimal("0"),
        max_digits=12,
        decimal_places=3,
        alias="cantidadSolicitada",
    )
    unidad_medida_id: int = Field(gt=0, alias="unidadMedidaId")
    costo_unitario: Decimal = Field(
        ge=Decimal("0"),
        max_digits=12,
        decimal_places=2,
        alias="costoUnitario",
    )

    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
    )


class CompraInsumoCrear(BaseModel):
    proveedor_id: int = Field(gt=0, alias="proveedorId")
    fecha_compra: date = Field(alias="fechaCompra")
    lineas: list[CompraInsumoLineaCrear] = Field(
        min_length=1,
        max_length=100,
    )

    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
    )


class RecepcionInsumoLineaEntrada(BaseModel):
    compra_detalle_id: int = Field(gt=0, alias="compraDetalleId")
    cantidad_recibida: Decimal = Field(
        ge=Decimal("0"),
        max_digits=12,
        decimal_places=3,
        alias="cantidadRecibida",
    )
    unidad_medida_id: int = Field(gt=0, alias="unidadMedidaId")
    novedad: str | None = Field(default=None, max_length=250)

    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
    )

    @field_validator("novedad")
    @classmethod
    def limpiar_novedad(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        return valor or None


class RecepcionInsumoCrear(BaseModel):
    lineas: list[RecepcionInsumoLineaEntrada] = Field(
        min_length=1,
        max_length=100,
    )

    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
    )

    @field_validator("lineas")
    @classmethod
    def evitar_lineas_repetidas(
        cls,
        valores: list[RecepcionInsumoLineaEntrada],
    ) -> list[RecepcionInsumoLineaEntrada]:
        ids = [linea.compra_detalle_id for linea in valores]
        if len(ids) != len(set(ids)):
            raise ValueError(
                "No se puede repetir una línea de compra en la recepción"
            )
        return valores


class CompraInsumoEstadoActualizar(BaseModel):
    estado: Literal["CANCELADA"]
    motivo: str = Field(min_length=5, max_length=250)

    model_config = ConfigDict(extra="forbid")

    @field_validator("motivo")
    @classmethod
    def limpiar_motivo_cancelacion(cls, valor: str) -> str:
        valor = valor.strip()
        if len(valor) < 5:
            raise ValueError("Escribe un motivo de cancelación")
        return valor
# Alias para conservar compatibilidad con los nombres anteriores.
UsuarioCreate = UsuarioCrear
UsuarioUpdate = UsuarioActualizar
RolCreate = RolCrear
RolUpdate = RolActualizar
UsuarioRolesUpdate = RolesActualizar
RolPermisosUpdate = PermisosRolActualizar

class ClienteMayoristaCrear(BaseModel):
    tipo_documento_id: int = Field(gt=0, alias="tipoDocumentoId")
    identificacion: str = Field(min_length=1, max_length=30)
    nombre_razon_social: str = Field(
        min_length=1,
        max_length=120,
        alias="nombreRazonSocial",
    )
    correo: str | None = Field(default=None, max_length=254)
    telefono: str | None = Field(default=None, max_length=30)
    tipo_mayorista_id: int = Field(gt=0, alias="tipoMayoristaId")

    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
    )

    @field_validator("identificacion")
    @classmethod
    def limpiar_identificacion(cls, valor: str) -> str:
        valor = valor.strip().upper()
        if not valor:
            raise ValueError("La identificación no puede estar vacía")
        return valor

    @field_validator("nombre_razon_social")
    @classmethod
    def limpiar_razon_social(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre o razón social no puede estar vacío")
        return valor

    @field_validator("correo")
    @classmethod
    def validar_correo_cliente(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip().lower()
        if valor and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", valor):
            raise ValueError("El correo no tiene un formato válido")
        return valor or None

    @field_validator("telefono")
    @classmethod
    def limpiar_telefono_cliente(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        return valor.strip() or None


class ClienteMayoristaActualizar(BaseModel):
    tipo_documento_id: int | None = Field(
        default=None,
        gt=0,
        alias="tipoDocumentoId",
    )
    identificacion: str | None = Field(
        default=None,
        min_length=1,
        max_length=30,
    )
    nombre_razon_social: str | None = Field(
        default=None,
        min_length=1,
        max_length=120,
        alias="nombreRazonSocial",
    )
    correo: str | None = Field(default=None, max_length=254)
    telefono: str | None = Field(default=None, max_length=30)
    tipo_mayorista_id: int | None = Field(
        default=None,
        gt=0,
        alias="tipoMayoristaId",
    )
    version: int = Field(ge=1)

    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
    )

    @field_validator("identificacion")
    @classmethod
    def limpiar_identificacion_actualizada(
        cls,
        valor: str | None,
    ) -> str | None:
        if valor is None:
            return None
        valor = valor.strip().upper()
        if not valor:
            raise ValueError("La identificación no puede estar vacía")
        return valor

    @field_validator("nombre_razon_social")
    @classmethod
    def limpiar_razon_social_actualizada(
        cls,
        valor: str | None,
    ) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre o razón social no puede estar vacío")
        return valor

    @field_validator("correo")
    @classmethod
    def validar_correo_cliente_actualizado(
        cls,
        valor: str | None,
    ) -> str | None:
        if valor is None:
            return None
        valor = valor.strip().lower()
        if valor and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", valor):
            raise ValueError("El correo no tiene un formato válido")
        return valor or None

    @field_validator("telefono")
    @classmethod
    def limpiar_telefono_cliente_actualizado(
        cls,
        valor: str | None,
    ) -> str | None:
        if valor is None:
            return None
        return valor.strip() or None


class ClienteMayoristaEstadoActualizar(BaseModel):
    estado: Literal["ACTIVO", "INACTIVO"]
    version: int = Field(ge=1)

    model_config = ConfigDict(extra="forbid")

    @field_validator("estado", mode="before")
    @classmethod
    def normalizar_estado_cliente(cls, valor: str) -> str:
        if isinstance(valor, str):
            return valor.strip().upper()
        return valor
# HU11: recepción local de pedidos pagados desde WooCommerce
class PedidoWebCompradorEntrada(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=30)
    externalCustomerId: str | None = Field(default=None, max_length=100)

    model_config = ConfigDict(extra="forbid")

    @field_validator("name")
    @classmethod
    def limpiar_nombre_comprador(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre del comprador es obligatorio")
        return valor

    @field_validator("email")
    @classmethod
    def normalizar_correo_comprador(cls, valor: str | None) -> str | None:
        if valor is None or not valor.strip():
            return None
        valor = valor.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", valor):
            raise ValueError("El correo del comprador no es válido")
        return valor


class PedidoWebDireccionEntrada(BaseModel):
    recipient: str = Field(min_length=1, max_length=160)
    addressLine1: str = Field(min_length=1, max_length=200)
    addressLine2: str | None = Field(default=None, max_length=200)
    neighborhood: str | None = Field(default=None, max_length=100)
    city: str = Field(min_length=1, max_length=100)
    department: str | None = Field(default=None, max_length=100)
    country: str = Field(min_length=1, max_length=100)
    postalCode: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(default=None, max_length=30)
    deliveryNote: str | None = Field(default=None, max_length=300)

    model_config = ConfigDict(extra="forbid")

    @field_validator("recipient", "addressLine1", "city", "country")
    @classmethod
    def limpiar_campos_direccion(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("Este dato de entrega es obligatorio")
        return valor


class PedidoWebLineaEntrada(BaseModel):
    lineId: str | None = Field(default=None, max_length=100)
    sku: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=150)
    color: str | None = Field(default=None, max_length=60)
    size: str | None = Field(default=None, max_length=10)
    quantity: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=3)
    unitPrice: Decimal = Field(ge=Decimal("0"), max_digits=18, decimal_places=2)
    discount: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), max_digits=18, decimal_places=2)
    tax: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), max_digits=18, decimal_places=2)
    lineTotal: Decimal = Field(ge=Decimal("0"), max_digits=18, decimal_places=2)

    model_config = ConfigDict(extra="forbid")

    @field_validator("sku", "name")
    @classmethod
    def limpiar_dato_linea(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El SKU y el nombre son obligatorios")
        return valor


class PedidoWebTotalesEntrada(BaseModel):
    subtotal: Decimal = Field(ge=Decimal("0"), max_digits=18, decimal_places=2)
    discount: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), max_digits=18, decimal_places=2)
    tax: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), max_digits=18, decimal_places=2)
    shipping: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), max_digits=18, decimal_places=2)
    total: Decimal = Field(ge=Decimal("0"), max_digits=18, decimal_places=2)
    paid: Decimal = Field(ge=Decimal("0"), max_digits=18, decimal_places=2)

    model_config = ConfigDict(extra="forbid")


class PedidoWebWebhookEntrada(BaseModel):
    platform: Literal["WOOCOMMERCE"]
    eventId: str | None = Field(default=None, max_length=120)
    orderId: str = Field(min_length=1, max_length=100)
    createdAt: datetime
    paymentStatus: str = Field(min_length=1, max_length=40)
    currency: str = Field(min_length=3, max_length=3)
    customer: PedidoWebCompradorEntrada
    shippingAddress: PedidoWebDireccionEntrada | None = None
    items: list[PedidoWebLineaEntrada] = Field(min_length=1, max_length=100)
    totals: PedidoWebTotalesEntrada

    model_config = ConfigDict(extra="forbid")

    @field_validator("orderId", "paymentStatus", "currency")
    @classmethod
    def normalizar_campos_pedido(cls, valor: str) -> str:
        valor = valor.strip().upper() if valor != valor.strip() else valor
        if not valor:
            raise ValueError("El dato es obligatorio")
        return valor

    @field_validator("currency")
    @classmethod
    def normalizar_moneda_pedido(cls, valor: str) -> str:
        return valor.strip().upper()

    @field_validator("eventId")
    @classmethod
    def limpiar_evento_pedido(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        return valor or None
# HU13: pedidos mayoristas con líneas disponibles y de preventa
class PedidoMayoristaLineaEntrada(BaseModel):
    referencia_id: int = Field(gt=0, alias="referenciaId")
    color_id: int = Field(gt=0, alias="colorId")
    modalidad: Literal["DISPONIBLE", "PREVENTA"]
    coleccion_id: int | None = Field(default=None, gt=0, alias="coleccionId")
    cantidades_por_talla: dict[str, StrictInt] = Field(alias="cantidadesPorTalla")

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("cantidades_por_talla")
    @classmethod
    def validar_cantidades_mayoristas(cls, valor: dict[str, int]) -> dict[str, int]:
        permitidas = {"S", "M", "L", "XL", "XXL"}
        if set(valor) - permitidas:
            raise ValueError("Solo se permiten tallas S, M, L, XL y XXL")
        if any(cantidad < 0 for cantidad in valor.values()):
            raise ValueError("Las cantidades no pueden ser negativas")
        if not any(cantidad > 0 for cantidad in valor.values()):
            raise ValueError("Al menos una talla debe tener cantidad mayor que cero")
        return valor


class PedidoMayoristaCrear(BaseModel):
    cliente_id: int = Field(gt=0, alias="clienteId")
    moneda: str = Field(min_length=3, max_length=3)
    fecha_requerida: date | None = Field(default=None, alias="fechaRequerida")
    idempotency_key: str = Field(min_length=8, max_length=100, alias="idempotencyKey")
    lineas: list[PedidoMayoristaLineaEntrada] = Field(min_length=1, max_length=100)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("moneda")
    @classmethod
    def normalizar_moneda_mayorista(cls, valor: str) -> str:
        return valor.strip().upper()

    @field_validator("idempotency_key")
    @classmethod
    def normalizar_idempotencia_mayorista(cls, valor: str) -> str:
        valor = valor.strip()
        if len(valor) < 8:
            raise ValueError("La clave de idempotencia debe tener al menos 8 caracteres")
        return valor


class PedidoMayoristaActualizar(BaseModel):
    cliente_id: int = Field(gt=0, alias="clienteId")
    moneda: str = Field(min_length=3, max_length=3)
    fecha_requerida: date | None = Field(default=None, alias="fechaRequerida")
    lineas: list[PedidoMayoristaLineaEntrada] = Field(min_length=1, max_length=100)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("moneda")
    @classmethod
    def normalizar_moneda_mayorista_actualizar(cls, valor: str) -> str:
        return valor.strip().upper()
class PedidoWhatsAppClienteEntrada(BaseModel):
    nombre: str = Field(min_length=1, max_length=160)
    telefono: str = Field(min_length=5, max_length=30)
    correo: str | None = Field(default=None, max_length=254)

    model_config = ConfigDict(extra="forbid")

    @field_validator("nombre", "telefono")
    @classmethod
    def limpiar_datos_cliente_whatsapp(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre y teléfono del cliente son obligatorios")
        return valor

    @field_validator("correo")
    @classmethod
    def normalizar_correo_whatsapp(cls, valor: str | None) -> str | None:
        if valor is None or not valor.strip():
            return None
        valor = valor.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", valor):
            raise ValueError("El correo del cliente no es válido")
        return valor


class PedidoWhatsAppDireccionEntrada(BaseModel):
    destinatario: str = Field(min_length=1, max_length=160)
    direccion: str = Field(min_length=1, max_length=200)
    barrio: str | None = Field(default=None, max_length=100)
    ciudad: str = Field(min_length=1, max_length=100)
    departamento: str | None = Field(default=None, max_length=100)
    indicaciones: str | None = Field(default=None, max_length=300)

    model_config = ConfigDict(extra="forbid")

    @field_validator("destinatario", "direccion", "ciudad")
    @classmethod
    def limpiar_direccion_whatsapp(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El dato de entrega es obligatorio")
        return valor


class PedidoWhatsAppLineaEntrada(BaseModel):
    referencia_id: int = Field(gt=0, alias="referenciaId")
    talla_id: int = Field(gt=0, alias="tallaId")
    cantidad: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=3)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class PedidoWhatsAppCrear(BaseModel):
    cliente: PedidoWhatsAppClienteEntrada
    referencia_conversacion: str | None = Field(default=None, max_length=120, alias="referenciaConversacion")
    metodo_entrega: Literal["DOMICILIO", "RETIRO"] = Field(alias="metodoEntrega")
    direccion_entrega: PedidoWhatsAppDireccionEntrada | None = Field(default=None, alias="direccionEntrega")
    lineas: list[PedidoWhatsAppLineaEntrada] = Field(min_length=1, max_length=100)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("referencia_conversacion")
    @classmethod
    def limpiar_conversacion(cls, valor: str | None) -> str | None:
        return valor.strip() or None if valor is not None else None


class PedidoWhatsAppCancelar(BaseModel):
    motivo: str = Field(min_length=5, max_length=250)

    model_config = ConfigDict(extra="forbid")

    @field_validator("motivo")
    @classmethod
    def limpiar_motivo_pedido_whatsapp(cls, valor: str) -> str:
        valor = valor.strip()
        if len(valor) < 5:
            raise ValueError("Indica el motivo de cancelación")
        return valor

# HU15: modificaciones excepcionales sobre pedidos de preventa cerrada
class CambioCantidadPreventa(BaseModel):
    linea_pedido_id: int = Field(gt=0, alias="lineaPedidoId")
    cantidades_solicitadas: dict[str, StrictInt] = Field(alias="cantidadesSolicitadas")
    retirar: bool = False

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("cantidades_solicitadas")
    @classmethod
    def validar_cantidades_solicitud(cls, valor: dict[str, int]) -> dict[str, int]:
        permitidas = {"S", "M", "L", "XL", "XXL"}
        if not valor or set(valor) - permitidas:
            raise ValueError("Solo se permiten las tallas S, M, L, XL y XXL")
        if any(cantidad < 0 for cantidad in valor.values()):
            raise ValueError("Las cantidades no pueden ser negativas")
        return valor


class SolicitudModificacionPreventaCrear(BaseModel):
    coleccion_id: int = Field(gt=0, alias="coleccionId")
    motivo: str = Field(min_length=5, max_length=500)
    evidencia_cliente: str = Field(min_length=5, max_length=300, alias="evidenciaCliente")
    clave_idempotencia: str = Field(min_length=8, max_length=100, alias="claveIdempotencia")
    cancelar_pedido: bool = Field(default=False, alias="cancelarPedido")
    cambios: list[CambioCantidadPreventa] = Field(default_factory=list, max_length=100)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def validar_tipo_solicitud(self):
        if self.cancelar_pedido and self.cambios:
            raise ValueError("Una cancelación de pedido no admite cambios por línea")
        if not self.cancelar_pedido and not self.cambios:
            raise ValueError("Incluye al menos un cambio por talla o marca cancelarPedido como true")
        ids = [c.linea_pedido_id for c in self.cambios]
        if len(ids) != len(set(ids)):
            raise ValueError("No repitas líneas en la solicitud")
        for cambio in self.cambios:
            total = sum(cambio.cantidades_solicitadas.values())
            if cambio.retirar and total != 0:
                raise ValueError("Una línea retirada debe quedar con cero unidades")
            if not cambio.retirar and total == 0:
                raise ValueError("Una línea con todas las tallas en cero debe marcarse para retiro")
        return self


class ModificacionPreventaAprobar(BaseModel):
    version_pedido_consultada: int = Field(ge=1, alias="versionPedidoConsultada")
    clave_idempotencia: str = Field(min_length=8, max_length=100, alias="claveIdempotencia")
    motivo_decision: str = Field(min_length=5, max_length=500, alias="motivoDecision")
    resolucion_impacto_produccion: str | None = Field(default=None, min_length=5, max_length=500, alias="resolucionImpactoProduccion")

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class ModificacionPreventaRechazar(BaseModel):
    motivo: str = Field(min_length=5, max_length=500)

    model_config = ConfigDict(extra="forbid")
class ProyeccionVentaLocalActualizar(BaseModel):
    referencia_id: int = Field(alias="referenciaId", gt=0)
    color_id: int = Field(alias="colorId", gt=0)
    canal: Literal["WEB", "WHATSAPP"]
    motivo: str = Field(min_length=5, max_length=300)
    cantidades_por_talla: dict[str, StrictInt] = Field(
        alias="cantidadesPorTalla",
        default_factory=dict,
    )
    clave_idempotencia: str = Field(
        alias="claveIdempotencia",
        min_length=8,
        max_length=100,
    )

    model_config = {
        "extra": "forbid",
        "populate_by_name": True,
    }

    @field_validator("cantidades_por_talla")
    @classmethod
    def validar_cantidades(cls, valores: dict[str, int]) -> dict[str, int]:
        tallas_validas = {"S", "M", "L", "XL", "XXL"}
        salida = {}

        for talla, cantidad in valores.items():
            codigo = talla.strip().upper()
            if codigo not in tallas_validas:
                raise ValueError("Solo se permiten las tallas S, M, L, XL y XXL")
            if codigo in salida:
                raise ValueError(f"La talla {codigo} está repetida")
            if cantidad < 0:
                raise ValueError("Las cantidades no pueden ser negativas")
            salida[codigo] = cantidad

        return salida


class PlanUnidadesGenerar(BaseModel):
    clave_idempotencia: str = Field(
        alias="claveIdempotencia",
        min_length=8,
        max_length=100,
    )
    motivo: str = Field(min_length=5, max_length=300)

    model_config = {
        "extra": "forbid",
        "populate_by_name": True,
    }


class OrdenTrazoCrear(BaseModel):
    coleccion_id: int = Field(alias="coleccionId", gt=0)
    version_plan_id: int = Field(alias="versionPlanId", gt=0)
    referencia_id: int = Field(alias="referenciaId", gt=0)
    color_id: int = Field(alias="colorId", gt=0)
    cantidades_por_talla: dict[str, StrictInt] = Field(
        alias="cantidadesPorTalla",
    )
    observacion: str | None = Field(default=None, max_length=300)

    model_config = {
        "extra": "forbid",
        "populate_by_name": True,
    }

    @field_validator("cantidades_por_talla")
    @classmethod
    def validar_distribucion_trazo(
        cls,
        cantidades: dict[str, int],
    ) -> dict[str, int]:
        tallas_permitidas = {"S", "M", "L", "XL", "XXL"}
        resultado = {}
        for talla, cantidad in cantidades.items():
            codigo = talla.strip().upper()
            if codigo not in tallas_permitidas:
                raise ValueError("Solo se permiten las tallas S, M, L, XL y XXL")
            if codigo in resultado:
                raise ValueError(f"La talla {codigo} está repetida")
            if cantidad < 0:
                raise ValueError("Las cantidades no pueden ser negativas")
            resultado[codigo] = cantidad
        if not any(resultado.values()):
            raise ValueError("La orden debe tener al menos una unidad")
        return resultado

    @field_validator("observacion")
    @classmethod
    def limpiar_observacion_trazo(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        return valor or None


class AsignacionCortadorEntrada(BaseModel):
    cortador_id: int = Field(alias="cortadorId", gt=0)
    cantidades_objetivo_por_talla: dict[str, Any] = Field(
        alias="cantidadesObjetivoPorTalla"
    )

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class CortadoresAsignar(BaseModel):
    asignaciones: list[AsignacionCortadorEntrada] = Field(min_length=1, max_length=50)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def validar_cortadores_unicos(self):
        ids = [asignacion.cortador_id for asignacion in self.asignaciones]
        if len(ids) != len(set(ids)):
            raise ValueError("No repitas cortadores en la misma solicitud")
        return self


class RegistroCorteCrear(BaseModel):
    asignacion_id: int = Field(alias="asignacionId", gt=0)
    cantidades_cortadas_por_talla: dict[str, Any] = Field(
        alias="cantidadesCortadasPorTalla"
    )
    clave_idempotencia: str = Field(
        alias="claveIdempotencia", min_length=8, max_length=100
    )
    observacion: str | None = Field(default=None, max_length=300)
    finalizar_asignacion: bool = Field(default=False, alias="finalizarAsignacion")
    autorizar_excedente: bool = Field(default=False, alias="autorizarExcedente")
    motivo_excedente: str | None = Field(
        default=None, alias="motivoExcedente", min_length=5, max_length=300
    )

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("observacion", "motivo_excedente")
    @classmethod
    def limpiar_textos_corte(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        return valor or None

    @model_validator(mode="after")
    def validar_motivo_excedente(self):
        if self.autorizar_excedente and not self.motivo_excedente:
            raise ValueError("Indica el motivo para autorizar el excedente")
        if self.motivo_excedente and not self.autorizar_excedente:
            raise ValueError("Activa autorizarExcedente para registrar este motivo")
        return self


class CierreCorteCrear(BaseModel):
    estado: Literal["COMPLETO", "PARCIAL", "CERRADO_CON_DIFERENCIA"]
    motivo_diferencia: str | None = Field(
        default=None, alias="motivoDiferencia", min_length=5, max_length=300
    )

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("motivo_diferencia")
    @classmethod
    def limpiar_motivo_cierre(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        return valor or None

    @model_validator(mode="after")
    def validar_cierre_con_diferencia(self):
        if self.estado == "CERRADO_CON_DIFERENCIA" and not self.motivo_diferencia:
            raise ValueError("El cierre con diferencia requiere un motivo")
        if self.estado != "CERRADO_CON_DIFERENCIA" and self.motivo_diferencia:
            raise ValueError("El motivo solo se admite para cierre con diferencia")
        return self


class OrdenTrazoComplementariaCrear(BaseModel):
    orden_origen_id: str | None = Field(default=None, alias="ordenOrigenId")
    cantidades_por_talla: dict[str, Any] = Field(alias="cantidadesPorTalla")
    motivo: str | None = Field(default=None, min_length=5, max_length=300)
    clave_idempotencia: str = Field(
        alias="claveIdempotencia", min_length=8, max_length=100
    )

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("orden_origen_id", "motivo", "clave_idempotencia")
    @classmethod
    def limpiar_datos_complementaria(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        if not valor:
            raise ValueError("El dato no puede estar vacío")
        return valor


class OrdenTrazoComplementariaCancelar(BaseModel):
    motivo: str = Field(min_length=5, max_length=300)

    model_config = ConfigDict(extra="forbid")

    @field_validator("motivo")
    @classmethod
    def limpiar_motivo_cancelacion(cls, valor: str) -> str:
        valor = valor.strip()
        if len(valor) < 5:
            raise ValueError("El motivo debe tener al menos cinco caracteres")
        return valor


class FusionadoSesionCrear(BaseModel):
    orden_trazo_id: str | None = Field(default=None, alias="ordenTrazoId", max_length=40)
    cantidades_procesadas_por_talla: dict[str, Any] = Field(
        alias="cantidadesProcesadasPorTalla"
    )
    cantidades_observadas_por_talla: dict[str, Any] = Field(
        default_factory=dict, alias="cantidadesObservadasPorTalla"
    )
    motivo_observacion: str | None = Field(
        default=None, alias="motivoObservacion", max_length=500
    )
    clave_idempotencia: str = Field(
        alias="claveIdempotencia", min_length=8, max_length=100
    )

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("orden_trazo_id", "motivo_observacion", "clave_idempotencia")
    @classmethod
    def limpiar_texto_fusionado(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        if not valor:
            return None
        return valor


class FusionadoSesionCorregir(FusionadoSesionCrear):
    motivo: str = Field(min_length=5, max_length=500)

    @field_validator("motivo")
    @classmethod
    def limpiar_motivo_correccion(cls, valor: str) -> str:
        valor = valor.strip()
        if len(valor) < 5:
            raise ValueError("Indica un motivo de corrección de al menos cinco caracteres")
        return valor


class FusionadoCerrar(BaseModel):
    estado: Literal["COMPLETO", "PARCIAL"]
    cantidades_pendientes_justificadas_por_talla: dict[str, Any] = Field(
        default_factory=dict, alias="cantidadesPendientesJustificadasPorTalla"
    )
    motivo_pendiente: str | None = Field(
        default=None, alias="motivoPendiente", max_length=500
    )

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("motivo_pendiente")
    @classmethod
    def limpiar_motivo_pendiente(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        return valor or None


class AsignacionTallerCrear(BaseModel):
    orden_id: str | None = Field(default=None, alias="ordenId", max_length=40)
    etapa: str = Field(min_length=3, max_length=30)
    taller_id: int = Field(alias="tallerId", gt=0)
    cantidades_por_talla: dict[str, Any] = Field(alias="cantidadesPorTalla")
    fecha_entrega_planeada: date = Field(alias="fechaEntregaPlaneada")
    fecha_retorno_comprometida: date = Field(alias="fechaRetornoComprometida")
    observacion: str | None = Field(default=None, max_length=500)
    clave_idempotencia: str = Field(alias="claveIdempotencia", min_length=8, max_length=100)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("orden_id", "observacion")
    @classmethod
    def limpiar_texto_opcional_asignacion(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        texto = valor.strip()
        return texto or None

    @field_validator("etapa", "clave_idempotencia")
    @classmethod
    def limpiar_texto_requerido_asignacion(cls, valor: str) -> str:
        texto = valor.strip()
        if not texto:
            raise ValueError("Este campo es obligatorio")
        return texto


class AsignacionTallerReprogramar(BaseModel):
    etapa: str | None = Field(default=None, min_length=3, max_length=30)
    taller_id: int | None = Field(default=None, alias="tallerId", gt=0)
    cantidades_por_talla: dict[str, Any] | None = Field(
        default=None, alias="cantidadesPorTalla"
    )
    fecha_entrega_planeada: date | None = Field(
        default=None, alias="fechaEntregaPlaneada"
    )
    fecha_retorno_comprometida: date | None = Field(
        default=None, alias="fechaRetornoComprometida"
    )
    observacion: str | None = Field(default=None, max_length=500)
    motivo: str = Field(min_length=5, max_length=300)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("etapa", "observacion", "motivo")
    @classmethod
    def limpiar_texto_reprogramacion(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        texto = valor.strip()
        if not texto and valor == "":
            return None
        return texto

    @model_validator(mode="after")
    def validar_cambio_reprogramacion(self):
        if not any(
            valor is not None
            for valor in (
                self.etapa,
                self.taller_id,
                self.cantidades_por_talla,
                self.fecha_entrega_planeada,
                self.fecha_retorno_comprometida,
                self.observacion,
            )
        ):
            raise ValueError("Indica al menos un dato que quieras reprogramar")
        if len(self.motivo) < 5:
            raise ValueError("El motivo debe tener al menos cinco caracteres")
        return self


class AsignacionTallerCancelar(BaseModel):
    motivo: str = Field(min_length=5, max_length=300)

    model_config = ConfigDict(extra="forbid")

    @field_validator("motivo")
    @classmethod
    def limpiar_motivo_cancelacion_taller(cls, valor: str) -> str:
        texto = valor.strip()
        if len(texto) < 5:
            raise ValueError("El motivo debe tener al menos cinco caracteres")
        return texto


class EntregaTallerCrear(BaseModel):
    fecha_entrega: datetime = Field(alias="fechaEntrega")
    cantidades_entregadas_por_talla: dict[str, Any] = Field(alias="cantidadesEntregadasPorTalla")
    observacion: str | None = Field(default=None, max_length=500)
    clave_idempotencia: str = Field(alias="claveIdempotencia", min_length=8, max_length=100)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("observacion", "clave_idempotencia")
    @classmethod
    def limpiar_textos_entrega_taller(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        texto = valor.strip()
        if not texto and valor == "":
            return None
        return texto

    @model_validator(mode="after")
    def validar_clave_entrega_taller(self):
        if not self.clave_idempotencia or not self.clave_idempotencia.strip():
            raise ValueError("La clave de idempotencia es obligatoria")
        return self


class RecepcionTallerCrear(BaseModel):
    fecha_recepcion: datetime = Field(alias="fechaRecepcion")
    cantidades_recibidas_por_talla: dict[str, Any] = Field(alias="cantidadesRecibidasPorTalla")
    cantidades_observadas_por_talla: dict[str, Any] = Field(
        default_factory=dict, alias="cantidadesObservadasPorTalla"
    )
    observaciones_por_talla: dict[str, str] = Field(
        default_factory=dict, alias="observacionesPorTalla"
    )
    observacion: str | None = Field(default=None, max_length=500)
    autorizar_excedente: bool = Field(default=False, alias="autorizarExcedente")
    motivo_excedente: str | None = Field(default=None, alias="motivoExcedente", min_length=5, max_length=300)
    clave_idempotencia: str = Field(alias="claveIdempotencia", min_length=8, max_length=100)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("observacion", "motivo_excedente", "clave_idempotencia")
    @classmethod
    def limpiar_textos_recepcion_taller(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        texto = valor.strip()
        return texto or None

    @model_validator(mode="after")
    def validar_excedente_recepcion_taller(self):
        if not self.clave_idempotencia:
            raise ValueError("La clave de idempotencia es obligatoria")
        if self.autorizar_excedente and not self.motivo_excedente:
            raise ValueError("Autorizar un excedente requiere un motivo")
        if self.motivo_excedente and not self.autorizar_excedente:
            raise ValueError("Activa autorizarExcedente para registrar el motivo")
        return self


class RecepcionTallerCorregir(RecepcionTallerCrear):
    motivo: str = Field(min_length=5, max_length=300)

    @field_validator("motivo")
    @classmethod
    def limpiar_motivo_correccion_recepcion(cls, valor: str) -> str:
        texto = valor.strip()
        if len(texto) < 5:
            raise ValueError("El motivo de corrección debe tener al menos cinco caracteres")
        return texto


class RecepcionTallerCerrar(BaseModel):
    estado_cierre: Literal["COMPLETA", "CON_DIFERENCIA"] = Field(alias="estadoCierre")
    motivo: str | None = Field(default=None, min_length=5, max_length=300)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("motivo")
    @classmethod
    def limpiar_motivo_cierre_recepcion(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        texto = valor.strip()
        return texto or None

    @model_validator(mode="after")
    def validar_motivo_cierre_recepcion(self):
        if self.estado_cierre == "CON_DIFERENCIA" and not self.motivo:
            raise ValueError("El cierre con diferencia requiere un motivo")
        if self.estado_cierre == "COMPLETA" and self.motivo:
            raise ValueError("El motivo se reserva para cierres con diferencia")
        return self


class RevisionPrendaEnviar(BaseModel):
    tipo_origen: Literal["TALLER", "PRODUCCION"] = Field(alias="tipoOrigen")
    lote_origen_id: str = Field(
        alias="loteOrigenId",
        min_length=1,
        max_length=80,
        description="Id de asignación de taller si tipoOrigen=TALLER; id del lote fusionado si es PRODUCCION.",
    )
    recepcion_origen_id: int | None = Field(
        default=None,
        alias="recepcionOrigenId",
        ge=1,
        description="Id de la recepción física de taller; obligatorio para origen TALLER.",
    )
    motivo_codigo: str = Field(alias="motivoCodigo", min_length=2, max_length=40)
    descripcion: str = Field(min_length=5, max_length=500)
    cantidades_por_talla: dict[str, StrictInt] = Field(alias="cantidadesPorTalla")
    evidencia: str | None = Field(default=None, max_length=1000)
    clave_idempotencia: str = Field(alias="claveIdempotencia", min_length=8, max_length=100)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("lote_origen_id", "motivo_codigo", "descripcion", "evidencia", "clave_idempotencia")
    @classmethod
    def limpiar_textos_revision(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        texto = valor.strip()
        return texto or None

    @model_validator(mode="after")
    def validar_origen_revision(self):
        if not self.lote_origen_id:
            raise ValueError("loteOrigenId es obligatorio")
        if not self.clave_idempotencia:
            raise ValueError("claveIdempotencia es obligatoria")
        if self.tipo_origen == "PRODUCCION" and self.recepcion_origen_id is not None:
            raise ValueError("recepcionOrigenId solo aplica para origen TALLER")
        if self.tipo_origen == "TALLER" and self.recepcion_origen_id is None:
            raise ValueError("recepcionOrigenId es obligatorio para asociar la novedad a su recepción")
        if not any(self.cantidades_por_talla.values()):
            raise ValueError("Debe enviarse al menos una unidad para revisión")
        return self


class RevisionPrendaAccion(BaseModel):
    accion: Literal[
        "ASIGNAR_ARREGLO",
        "REGISTRAR_ARREGLO",
        "VERIFICAR_ARREGLO",
        "DECLARAR_DANADAS",
    ]
    cantidades_por_talla: dict[str, StrictInt] = Field(alias="cantidadesPorTalla")
    estado_origen: Literal["EN_REVISION", "EN_ARREGLO", "PENDIENTE_VERIFICACION"] | None = Field(
        default=None, alias="estadoOrigen"
    )
    resultado: Literal["REPARADA_LIBERADA", "CONTINUA_EN_REVISION"] | None = None
    responsable_id: int | None = Field(default=None, alias="responsableId", ge=1)
    motivo: str = Field(min_length=5, max_length=500)
    evidencia: str | None = Field(default=None, max_length=1000)
    clave_idempotencia: str = Field(alias="claveIdempotencia", min_length=8, max_length=100)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("motivo", "evidencia", "clave_idempotencia")
    @classmethod
    def limpiar_textos_accion_revision(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        texto = valor.strip()
        return texto or None

    @model_validator(mode="after")
    def validar_campos_accion_revision(self):
        if not self.clave_idempotencia:
            raise ValueError("claveIdempotencia es obligatoria")
        if not any(self.cantidades_por_talla.values()):
            raise ValueError("La acción debe afectar al menos una unidad")
        if self.accion == "VERIFICAR_ARREGLO" and self.resultado is None:
            raise ValueError("La verificación requiere resultado")
        if self.accion != "VERIFICAR_ARREGLO" and self.resultado is not None:
            raise ValueError("resultado solo aplica al verificar un arreglo")
        if self.accion == "DECLARAR_DANADAS" and self.estado_origen is None:
            raise ValueError("estadoOrigen es obligatorio para declarar prendas dañadas")
        if self.accion != "DECLARAR_DANADAS" and self.estado_origen is not None:
            raise ValueError("estadoOrigen solo aplica al declarar prendas dañadas")
        if self.accion in {"ASIGNAR_ARREGLO", "REGISTRAR_ARREGLO"} and self.responsable_id is None:
            raise ValueError("La acción requiere responsableId")
        return self


class RevisionPrendaCorregir(BaseModel):
    evento_id: int = Field(alias="eventoId", ge=1)
    motivo: str = Field(min_length=5, max_length=500)
    clave_idempotencia: str = Field(alias="claveIdempotencia", min_length=8, max_length=100)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("motivo", "clave_idempotencia")
    @classmethod
    def limpiar_textos_correccion_revision(cls, valor: str) -> str:
        return valor.strip()


class EmpaquePaquete(BaseModel):
    codigo: str = Field(min_length=1, max_length=50)
    tipo_empaque: str | None = Field(default=None, alias="tipoEmpaque", max_length=40)
    cantidades_por_talla: dict[str, StrictInt] = Field(alias="cantidadesPorTalla")
    etiqueta: str | None = Field(default=None, max_length=200)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("codigo", "tipo_empaque", "etiqueta")
    @classmethod
    def limpiar_textos_paquete_empaque(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        return valor.strip() or None


class EmpaqueSesionCrear(BaseModel):
    caso_revision_id: int = Field(alias="casoRevisionId", ge=1)
    cantidades_empacadas_por_talla: dict[str, StrictInt] = Field(alias="cantidadesEmpacadasPorTalla")
    paquetes: list[EmpaquePaquete] = Field(default_factory=list, max_length=50)
    observacion: str | None = Field(default=None, max_length=300)
    clave_idempotencia: str = Field(alias="claveIdempotencia", min_length=8, max_length=100)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("observacion", "clave_idempotencia")
    @classmethod
    def limpiar_textos_sesion_empaque(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        return valor.strip() or None

    @model_validator(mode="after")
    def validar_sesion_empaque(self):
        if not self.clave_idempotencia:
            raise ValueError("claveIdempotencia es obligatoria")
        if not any(self.cantidades_empacadas_por_talla.values()):
            raise ValueError("La sesión debe empacar al menos una unidad")
        return self


class EmpaqueCerrar(BaseModel):
    estado_cierre: Literal["COMPLETO", "PARCIAL"] = Field(alias="estadoCierre")
    motivo: str | None = Field(default=None, min_length=5, max_length=300)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("motivo")
    @classmethod
    def limpiar_motivo_cierre_empaque(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        return valor.strip() or None

    @model_validator(mode="after")
    def validar_motivo_cierre_empaque(self):
        if self.estado_cierre == "PARCIAL" and not self.motivo:
            raise ValueError("El cierre parcial requiere un motivo")
        if self.estado_cierre == "COMPLETO" and self.motivo:
            raise ValueError("El motivo solo aplica para el cierre parcial")
        return self


class EmpaqueCorregir(BaseModel):
    anular: bool = False
    cantidades_empacadas_por_talla: dict[str, StrictInt] | None = Field(default=None, alias="cantidadesEmpacadasPorTalla")
    paquetes: list[EmpaquePaquete] = Field(default_factory=list, max_length=50)
    observacion: str | None = Field(default=None, max_length=300)
    motivo: str = Field(min_length=5, max_length=300)
    clave_idempotencia: str = Field(alias="claveIdempotencia", min_length=8, max_length=100)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @field_validator("observacion", "motivo", "clave_idempotencia")
    @classmethod
    def limpiar_textos_correccion_empaque(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        return valor.strip() or None

    @model_validator(mode="after")
    def validar_correccion_empaque(self):
        if not self.clave_idempotencia or not self.motivo:
            raise ValueError("motivo y claveIdempotencia son obligatorios")
        if self.anular and (self.cantidades_empacadas_por_talla is not None or self.paquetes):
            raise ValueError("Para anular no se envían cantidades ni paquetes")
        if not self.anular:
            if self.cantidades_empacadas_por_talla is None:
                raise ValueError("cantidadesEmpacadasPorTalla es obligatorio al corregir")
            if not any(self.cantidades_empacadas_por_talla.values()):
                raise ValueError("La corrección debe conservar al menos una unidad; use anular para retirar la sesión")
        return self
