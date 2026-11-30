import re

from datetime import datetime
from decimal import Decimal



from pydantic import (

    BaseModel,

    ConfigDict,

    Field,

    field_validator,

    model_validator,

)





# ==========================================

# CONSTANTES DE USUARIOS Y ROLES

# ==========================================



AREAS_VALIDAS = {

    "ADMINISTRACION",

    "PRODUCCION",

    "BODEGA",

    "VENTAS",

    "CONTABILIDAD",

}



ESTADOS_VALIDOS = {"ACTIVO", "INACTIVO"}





# ==========================================

# USUARIOS

# ==========================================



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

    def normalizar_nombre_usuario(cls, valor: str | None) -> str | None:

        if valor is None:

            return None

        valor = valor.strip().lower()

        if not valor:

            raise ValueError("El nombre de usuario no puede estar vacío")

        return valor



    @field_validator("nombres", "apellidos")

    @classmethod

    def limpiar_nombres_actualizados(cls, valor: str | None) -> str | None:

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

    def validar_estado_actualizado(cls, valor: str | None) -> str | None:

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





# ==========================================

# ROLES Y PERMISOS

# ==========================================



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





# ==========================================

# AUTENTICACIÓN

# ==========================================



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





# ==========================================

# PRODUCCIÓN - HU-027

# ==========================================



TIPOS_ORDEN_VALIDOS = {"PROPIA", "MAQUILA"}



PRIORIDADES_VALIDAS = {

    "BAJA",

    "NORMAL",

    "ALTA",

    "URGENTE",

}





class OrdenProduccionLineaCrear(BaseModel):

    producto_id: int = Field(gt=0)

    variante_id: int = Field(gt=0)

    sku_snapshot: str = Field(min_length=1, max_length=80)

    cantidad_objetivo: float = Field(gt=0)

    unidad_id: int | None = Field(default=None, gt=0)



    @field_validator("sku_snapshot")

    @classmethod

    def limpiar_sku(cls, valor: str) -> str:

        valor = valor.strip()

        if not valor:

            raise ValueError("El SKU no puede estar vacío")

        return valor





class OrdenProduccionCrear(BaseModel):

    tipo: str

    coleccion_id: int | None = Field(default=None, gt=0)

    cliente_maquila_id: int | None = Field(default=None, gt=0)

    pedido_origen_id: int | None = Field(default=None, gt=0)



    prioridad: str = "NORMAL"



    fecha_inicio_programada: datetime | None = None

    fecha_fin_programada: datetime | None = None



    responsable_id: int | None = Field(default=None, gt=0)



    lineas: list[OrdenProduccionLineaCrear] = Field(min_length=1)



    @field_validator("tipo")

    @classmethod

    def validar_tipo(cls, valor: str) -> str:

        valor = valor.strip().upper()

        if valor not in TIPOS_ORDEN_VALIDOS:

            raise ValueError("El tipo debe ser PROPIA o MAQUILA")

        return valor



    @field_validator("prioridad")

    @classmethod

    def validar_prioridad(cls, valor: str) -> str:

        valor = valor.strip().upper()

        if valor not in PRIORIDADES_VALIDAS:

            raise ValueError(

                "La prioridad debe ser BAJA, NORMAL, ALTA o URGENTE"

            )

        return valor



    @model_validator(mode="after")

    def validar_datos_orden(self):

        if self.tipo == "MAQUILA" and self.cliente_maquila_id is None:

            raise ValueError(

                "El cliente es obligatorio para órdenes de MAQUILA"

            )



        if self.tipo == "PROPIA" and self.cliente_maquila_id is not None:

            raise ValueError(

                "Una orden PROPIA no debe tener cliente de maquila"

            )



        if (

            self.fecha_inicio_programada is not None

            and self.fecha_fin_programada is not None

            and self.fecha_fin_programada <= self.fecha_inicio_programada

        ):

            raise ValueError(

                "La fecha final debe ser posterior a la fecha inicial"

            )



        return self





class OrdenProduccionRespuesta(BaseModel):

    id: int

    codigo: str

    tipo: str

    prioridad: str

    estado: str

    cantidad_planificada: float

    cantidad_producida: float

    responsable_id: int | None = None

    creado_en: datetime



    model_config = ConfigDict(from_attributes=True)





# ==========================================

# CAMBIAR PRIORIDAD - HU-027

# ==========================================



class CambiarPrioridadRequest(BaseModel):

    prioridad: str

    motivo: str = Field(min_length=3, max_length=500)



    @field_validator("prioridad")

    @classmethod

    def validar_prioridad_request(cls, valor: str) -> str:

        valor = valor.strip().upper()



        if valor not in PRIORIDADES_VALIDAS:

            raise ValueError("Prioridad no válida")



        return valor



    @field_validator("motivo")

    @classmethod

    def limpiar_motivo_prioridad(cls, valor: str) -> str:

        valor = valor.strip()

        if not valor:

            raise ValueError("Debe indicar el motivo")

        return valor





# ==========================================

# PROGRAMACIÓN - HU-027

# ==========================================



class ProgramarOrdenRequest(BaseModel):

    fecha_inicio: datetime

    fecha_fin: datetime

    motivo: str | None = Field(default=None, max_length=500)



    @model_validator(mode="after")

    def validar_fechas(self):

        if self.fecha_fin <= self.fecha_inicio:

            raise ValueError(

                "La fecha final debe ser posterior a la inicial"

            )

        return self





# ==========================================

# CANCELACIÓN - HU-027

# ==========================================



class CancelarOrdenRequest(BaseModel):

    motivo: str = Field(min_length=3, max_length=500)



    @field_validator("motivo")

    @classmethod

    def limpiar_motivo_cancelacion(cls, valor: str) -> str:

        valor = valor.strip()

        if not valor:

            raise ValueError("Debe indicar el motivo de cancelación")

        return valor





# ==========================================

# ALIAS DE COMPATIBILIDAD

# ==========================================



UsuarioCreate = UsuarioCrear

UsuarioUpdate = UsuarioActualizar

RolCreate = RolCrear

RolUpdate = RolActualizar

UsuarioRolesUpdate = RolesActualizar

RolPermisosUpdate = PermisosRolActualizar

# ==========================================
# HU-026 - PROVEEDORES, COMPRAS Y RECEPCIONES
# ==========================================

ESTADOS_PROVEEDOR_VALIDOS = {"ACTIVO", "INACTIVO"}

DIFERENCIAS_RECEPCION_VALIDAS = {
    "FALTANTE",
    "SOBRANTE",
    "CALIDAD",
}


# ==========================================
# PROVEEDORES DE INSUMOS
# ==========================================

class ProveedorInsumoCrear(BaseModel):
    codigo: str = Field(min_length=2, max_length=30)
    tipo_documento: str = Field(min_length=2, max_length=20)
    numero_documento: str = Field(min_length=3, max_length=40)
    nombre: str = Field(min_length=2, max_length=160)
    contacto: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    telefono: str | None = Field(default=None, max_length=30)
    pais: str = Field(min_length=2, max_length=80)
    direccion: str | None = Field(default=None, max_length=300)
    condiciones_pago: str | None = Field(default=None, max_length=250)

    @field_validator(
        "codigo",
        "tipo_documento",
        "numero_documento",
        "nombre",
        "pais",
    )
    @classmethod
    def limpiar_campos_obligatorios(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("Este campo es obligatorio")
        return valor

    @field_validator("codigo")
    @classmethod
    def normalizar_codigo_proveedor(cls, valor: str) -> str:
        return valor.upper()

    @field_validator("email")
    @classmethod
    def validar_email_proveedor(cls, valor: str | None) -> str | None:
        if valor is None or not valor.strip():
            return None
        valor = valor.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", valor):
            raise ValueError("El correo electrónico no tiene un formato válido")
        return valor


class ProveedorInsumoActualizar(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=160)
    contacto: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    telefono: str | None = Field(default=None, max_length=30)
    pais: str | None = Field(default=None, min_length=2, max_length=80)
    direccion: str | None = Field(default=None, max_length=300)
    condiciones_pago: str | None = Field(default=None, max_length=250)
    estado: str | None = None

    @field_validator("estado")
    @classmethod
    def validar_estado_proveedor(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip().upper()
        if valor not in ESTADOS_PROVEEDOR_VALIDOS:
            raise ValueError("El estado debe ser ACTIVO o INACTIVO")
        return valor

    @field_validator("email")
    @classmethod
    def validar_email_actualizacion(cls, valor: str | None) -> str | None:
        if valor is None or not valor.strip():
            return None
        valor = valor.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", valor):
            raise ValueError("El correo electrónico no tiene un formato válido")
        return valor

    @model_validator(mode="after")
    def validar_campos_actualizacion(self):
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo para actualizar")
        return self


class ProveedorInsumoRespuesta(BaseModel):
    id: int
    codigo: str
    tipo_documento: str
    numero_documento: str
    nombre: str
    contacto: str | None = None
    email: str | None = None
    telefono: str | None = None
    pais: str
    direccion: str | None = None
    condiciones_pago: str | None = None
    estado: str
    version: int

    model_config = ConfigDict(from_attributes=True)


# ==========================================
# LÍNEAS DE ÓRDENES DE COMPRA
# ==========================================

class OrdenCompraLineaCrear(BaseModel):
    insumo_id: int = Field(gt=0)
    codigo_snapshot: str = Field(min_length=1, max_length=80)
    nombre_snapshot: str = Field(min_length=1, max_length=160)
    unidad_id: int = Field(gt=0)
    cantidad_ordenada: Decimal = Field(
        gt=0, max_digits=18, decimal_places=4
    )
    costo_unitario: Decimal = Field(
        ge=0, max_digits=18, decimal_places=4
    )

    @field_validator("codigo_snapshot", "nombre_snapshot")
    @classmethod
    def limpiar_snapshots(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("Este campo es obligatorio")
        return valor


# ==========================================
# CREACIÓN DE ORDEN DE COMPRA
# ==========================================

class OrdenCompraInsumoCrear(BaseModel):
    proveedor_id: int = Field(gt=0)
    moneda: str = Field(min_length=3, max_length=3)
    fecha_requerida: datetime
    lineas: list[OrdenCompraLineaCrear] = Field(min_length=1)

    @field_validator("moneda")
    @classmethod
    def validar_moneda(cls, valor: str) -> str:
        valor = valor.strip().upper()
        if not valor.isalpha() or len(valor) != 3:
            raise ValueError("La moneda debe tener tres letras")
        return valor


class OrdenCompraInsumoRespuesta(BaseModel):
    id: int
    codigo: str
    proveedor_id: int
    estado: str
    moneda: str
    fecha_solicitud: datetime
    fecha_requerida: datetime
    subtotal: Decimal
    total: Decimal
    solicitada_por: int
    aprobada_por: int | None = None
    version: int

    model_config = ConfigDict(from_attributes=True)


# ==========================================
# APROBACIÓN, ENVÍO Y CANCELACIÓN
# ==========================================

class AprobarOrdenCompraRequest(BaseModel):
    motivo: str | None = Field(default=None, max_length=500)


class EnviarOrdenCompraRequest(BaseModel):
    motivo: str | None = Field(default=None, max_length=500)


class CancelarOrdenCompraRequest(BaseModel):
    motivo: str = Field(min_length=3, max_length=300)

    @field_validator("motivo")
    @classmethod
    def validar_motivo_cancelacion_compra(cls, valor: str) -> str:
        valor = valor.strip()
        if len(valor) < 3:
            raise ValueError("Debe indicar el motivo de cancelación")
        return valor


# ==========================================
# LÍNEAS DE RECEPCIÓN DE INSUMOS
# ==========================================

class RecepcionInsumoLineaCrear(BaseModel):
    orden_linea_id: int = Field(gt=0)
    cantidad_recibida: Decimal = Field(
        gt=0, max_digits=18, decimal_places=4
    )
    cantidad_aceptada: Decimal = Field(
        ge=0, max_digits=18, decimal_places=4
    )
    cantidad_cuarentena: Decimal = Field(
        ge=0, max_digits=18, decimal_places=4
    )
    diferencia: str | None = None
    motivo: str | None = Field(default=None, max_length=300)
    lote: str | None = Field(default=None, max_length=80)

    @field_validator("diferencia")
    @classmethod
    def validar_tipo_diferencia(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip().upper()
        if valor not in DIFERENCIAS_RECEPCION_VALIDAS:
            raise ValueError(
                "La diferencia debe ser FALTANTE, SOBRANTE o CALIDAD"
            )
        return valor

    @model_validator(mode="after")
    def validar_cantidades_recepcion(self):
        if (
            self.cantidad_aceptada + self.cantidad_cuarentena
            > self.cantidad_recibida
        ):
            raise ValueError(
                "La cantidad aceptada y en cuarentena no puede superar "
                "la cantidad recibida"
            )
        if self.diferencia and not self.motivo:
            raise ValueError(
                "Debe indicar el motivo cuando existe una diferencia"
            )
        return self


# ==========================================
# REGISTRO DE RECEPCIÓN
# ==========================================

class RecepcionInsumoCrear(BaseModel):
    orden_id: int = Field(gt=0)
    bodega_id: int = Field(gt=0)
    event_id: str = Field(min_length=8, max_length=80)
    proveedor_documento: str | None = Field(default=None, max_length=100)
    fecha_recepcion: datetime
    observacion: str | None = Field(default=None, max_length=500)
    lineas: list[RecepcionInsumoLineaCrear] = Field(min_length=1)

    @field_validator("event_id")
    @classmethod
    def limpiar_event_id(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El identificador del evento es obligatorio")
        return valor

    @model_validator(mode="after")
    def validar_lineas_unicas(self):
        ids = [linea.orden_linea_id for linea in self.lineas]
        if len(ids) != len(set(ids)):
            raise ValueError(
                "No se puede repetir una línea de orden en la recepción"
            )
        return self


# ==========================================
# FILTROS Y PAGINACIÓN
# ==========================================

class ComprasPaginacionRequest(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1, le=100)


class RecepcionesFiltroRequest(ComprasPaginacionRequest):
    proveedor_id: int | None = Field(default=None, gt=0)
    estado: str | None = Field(default=None, max_length=20)
    desde: datetime | None = None
    hasta: datetime | None = None

    @model_validator(mode="after")
    def validar_rango_fechas(self):
        if (
            self.desde is not None
            and self.hasta is not None
            and self.hasta < self.desde
        ):
            raise ValueError(
                "La fecha final no puede ser anterior a la fecha inicial"
            )
        return self

# ==========================================
# HU-028 - EJECUCIÓN Y CONTROL DE ETAPAS
# ==========================================

ETAPAS_PRODUCCION_VALIDAS = {
    "TRAZO",
    "CORTE",
    "FUSIONADO",
    "ENSAMBLE",
    "CALIDAD",
    "EMPAQUE",
    "BODEGA",
}

TIPOS_REGISTRO_ETAPA_VALIDOS = {"NORMAL", "AJUSTE", "REVERSO"}
ESTADOS_INTEGRACION_CONSUMO_VALIDOS = {"PENDIENTE", "CONFIRMADO", "ERROR"}


# ==========================================
# INCIDENCIAS DE PRODUCCIÓN
# ==========================================

class IncidenciaEtapaCrear(BaseModel):
    tipo: str = Field(min_length=2, max_length=40)
    cantidad: Decimal = Field(gt=0, max_digits=14, decimal_places=4)
    resolucion: str | None = Field(default=None, max_length=500)
    observacion: str | None = Field(default=None, max_length=500)

    @field_validator("tipo")
    @classmethod
    def normalizar_tipo_incidencia(cls, valor: str) -> str:
        valor = valor.strip().upper()
        if not valor:
            raise ValueError("El tipo de incidencia es obligatorio")
        return valor


# ==========================================
# CONSUMO DE INSUMOS POR ETAPA
# ==========================================

class EtapaConsumoInsumoCrear(BaseModel):
    insumo_id: int = Field(gt=0)
    lote_insumo: str | None = Field(default=None, max_length=80)
    cantidad: Decimal = Field(gt=0, max_digits=14, decimal_places=4)
    unidad_id: int = Field(gt=0)
    bodega_id: int | None = Field(default=None, gt=0)
    costo_unitario_snapshot: Decimal | None = None

    @field_validator("lote_insumo")
    @classmethod
    def limpiar_lote_insumo(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        return valor or None

    @field_validator("costo_unitario_snapshot")
    @classmethod
    def validar_costo_unitario(
        cls, valor: Decimal | None
    ) -> Decimal | None:
        if valor is None:
            return None
        if valor < 0:
            raise ValueError("El costo unitario no puede ser negativo")
        if valor.as_tuple().exponent < -4:
            raise ValueError("El costo unitario admite máximo cuatro decimales")
        if len(valor.as_tuple().digits) > 14:
            raise ValueError("El costo unitario supera los 14 dígitos permitidos")
        return valor


# ==========================================
# REGISTRO DE EJECUCIÓN DE ETAPA
# ==========================================

class EtapaRegistroCrear(BaseModel):
    event_id: str = Field(min_length=8, max_length=80)
    lote_codigo: str | None = Field(default=None, max_length=80)
    operador_id: int = Field(gt=0)
    taller_id: int | None = Field(default=None, gt=0)
    fecha_inicio: datetime
    fecha_fin: datetime
    cantidad_recibida: Decimal = Field(ge=0, max_digits=14, decimal_places=4)
    cantidad_procesada: Decimal = Field(ge=0, max_digits=14, decimal_places=4)
    cantidad_buena: Decimal = Field(ge=0, max_digits=14, decimal_places=4)
    cantidad_rechazada: Decimal = Field(ge=0, max_digits=14, decimal_places=4)
    unidad_id: int = Field(gt=0)
    desperdicio: Decimal = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=4)
    motivo_desperdicio: str | None = Field(default=None, max_length=500)
    incidencias: list[IncidenciaEtapaCrear] = Field(default_factory=list)
    observacion: str | None = Field(default=None, max_length=1000)
    tipo_registro: str = "NORMAL"
    registro_origen_id: int | None = Field(default=None, gt=0)
    consumos: list[EtapaConsumoInsumoCrear] = Field(default_factory=list)

    @field_validator("event_id")
    @classmethod
    def validar_event_id_etapa(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El identificador del evento es obligatorio")
        return valor

    @field_validator("lote_codigo")
    @classmethod
    def limpiar_lote_etapa(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        return valor or None

    @field_validator("tipo_registro")
    @classmethod
    def validar_tipo_registro_etapa(cls, valor: str) -> str:
        valor = valor.strip().upper()
        if valor not in TIPOS_REGISTRO_ETAPA_VALIDOS:
            raise ValueError("El tipo debe ser NORMAL, AJUSTE o REVERSO")
        return valor

    @model_validator(mode="after")
    def validar_cantidades_etapa(self):
        if self.cantidad_procesada > self.cantidad_recibida:
            raise ValueError(
                "La cantidad procesada no puede superar la cantidad recibida"
            )
        if self.cantidad_buena + self.cantidad_rechazada > self.cantidad_procesada:
            raise ValueError(
                "La cantidad buena y rechazada no puede superar la procesada"
            )
        if self.fecha_fin < self.fecha_inicio:
            raise ValueError("La fecha final no puede ser anterior a la inicial")
        if self.desperdicio > 0 and not self.motivo_desperdicio:
            raise ValueError("Debe indicar el motivo del desperdicio")
        if self.tipo_registro in {"AJUSTE", "REVERSO"}:
            if self.registro_origen_id is None:
                raise ValueError(
                    "Los ajustes y reversiones deben indicar el registro de origen"
                )
        elif self.registro_origen_id is not None:
            raise ValueError(
                "Un registro normal no debe indicar un registro de origen"
            )
        return self


# ==========================================
# CIERRE Y REAPERTURA DE ETAPAS
# ==========================================

class CerrarEtapaRequest(BaseModel):
    motivo: str | None = Field(default=None, max_length=500)

    @field_validator("motivo")
    @classmethod
    def limpiar_motivo_cierre(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        return valor or None


class ReabrirEtapaRequest(BaseModel):
    motivo: str = Field(min_length=3, max_length=500)

    @field_validator("motivo")
    @classmethod
    def validar_motivo_reapertura(cls, valor: str) -> str:
        valor = valor.strip()
        if len(valor) < 3:
            raise ValueError("Debe indicar un motivo para reabrir la etapa")
        return valor


# ==========================================
# RESPUESTAS DE REGISTROS DE ETAPA
# ==========================================

class EtapaRegistroRespuesta(BaseModel):
    id: int
    etapa_programacion_id: int
    event_id: str
    lote_codigo: str | None = None
    operador_id: int
    taller_id: int | None = None
    fecha_inicio: datetime
    fecha_fin: datetime
    cantidad_recibida: Decimal
    cantidad_procesada: Decimal
    cantidad_buena: Decimal
    cantidad_rechazada: Decimal
    unidad_id: int
    desperdicio: Decimal
    motivo_desperdicio: str | None = None
    incidencias: list = Field(default_factory=list)
    observacion: str | None = None
    tipo_registro: str
    registro_origen_id: int | None = None
    creado_por: int
    creado_en: datetime
    trace_id: str | None = None

    model_config = ConfigDict(from_attributes=True)


# ==========================================
# FILTROS DE ETAPAS
# ==========================================

class EtapasFiltroRequest(BaseModel):
    estado: str | None = Field(default=None, max_length=30)
    etapa: str | None = Field(default=None, max_length=30)

    @field_validator("estado")
    @classmethod
    def normalizar_estado_etapa(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip().upper()
        return valor or None

    @field_validator("etapa")
    @classmethod
    def validar_etapa_filtro(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip().upper()
        if valor not in ETAPAS_PRODUCCION_VALIDAS:
            raise ValueError("La etapa indicada no es válida")
        return valor


# ==========================================
# AVANCE CONSOLIDADO DE PRODUCCIÓN
# ==========================================

class AvanceVarianteRespuesta(BaseModel):
    variante_id: int
    sku: str
    cantidad_planificada: Decimal
    cantidad_recibida: Decimal
    cantidad_procesada: Decimal
    cantidad_buena: Decimal
    cantidad_rechazada: Decimal
    cantidad_pendiente: Decimal
    desperdicio: Decimal
    porcentaje_avance: Decimal

    model_config = ConfigDict(from_attributes=True)

# ==========================================
# HU-026 - BODEGAS Y EXISTENCIAS DE INSUMOS
# ==========================================

ESTADOS_BODEGA_VALIDOS = {"ACTIVO", "INACTIVO"}


class BodegaCrear(BaseModel):
    codigo: str = Field(min_length=2, max_length=30)
    nombre: str = Field(min_length=2, max_length=120)
    ubicacion: str | None = Field(default=None, max_length=250)
    estado: str = "ACTIVO"

    @field_validator("codigo")
    @classmethod
    def normalizar_codigo_bodega(cls, valor: str) -> str:
        valor = valor.strip().upper()
        if not valor:
            raise ValueError("El código de la bodega es obligatorio")
        return valor

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre_bodega(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre de la bodega es obligatorio")
        return valor

    @field_validator("ubicacion")
    @classmethod
    def limpiar_ubicacion_bodega(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        return valor or None

    @field_validator("estado")
    @classmethod
    def validar_estado_bodega(cls, valor: str) -> str:
        valor = valor.strip().upper()
        if valor not in ESTADOS_BODEGA_VALIDOS:
            raise ValueError("El estado debe ser ACTIVO o INACTIVO")
        return valor


class BodegaActualizar(BaseModel):
    codigo: str | None = Field(default=None, min_length=2, max_length=30)
    nombre: str | None = Field(default=None, min_length=2, max_length=120)
    ubicacion: str | None = Field(default=None, max_length=250)
    estado: str | None = None

    @field_validator("codigo")
    @classmethod
    def normalizar_codigo_bodega_actualizado(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip().upper()
        if not valor:
            raise ValueError("El código de la bodega no puede estar vacío")
        return valor

    @field_validator("nombre")
    @classmethod
    def limpiar_nombre_bodega_actualizado(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        if not valor:
            raise ValueError("El nombre de la bodega no puede estar vacío")
        return valor

    @field_validator("ubicacion")
    @classmethod
    def limpiar_ubicacion_bodega_actualizada(
        cls, valor: str | None
    ) -> str | None:
        if valor is None:
            return None
        valor = valor.strip()
        return valor or None

    @field_validator("estado")
    @classmethod
    def validar_estado_bodega_actualizado(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip().upper()
        if valor not in ESTADOS_BODEGA_VALIDOS:
            raise ValueError("El estado debe ser ACTIVO o INACTIVO")
        return valor

    @model_validator(mode="after")
    def validar_campos_bodega_actualizacion(self):
        if not self.model_fields_set:
            raise ValueError("Debe enviar al menos un campo para actualizar")
        return self


class BodegaRespuesta(BaseModel):
    id: int
    codigo: str
    nombre: str
    ubicacion: str | None = None
    estado: str
    creado_por: int | None = None
    creado_en: datetime | None = None
    actualizado_en: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class BodegasFiltroRequest(ComprasPaginacionRequest):
    estado: str | None = Field(default=None, max_length=20)

    @field_validator("estado")
    @classmethod
    def validar_estado_filtro_bodega(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        valor = valor.strip().upper()
        if not valor:
            return None
        if valor not in ESTADOS_BODEGA_VALIDOS:
            raise ValueError("El estado debe ser ACTIVO o INACTIVO")
        return valor


class ExistenciasFiltroRequest(ComprasPaginacionRequest):
    bodega_id: int | None = Field(default=None, gt=0)
    insumo_id: int | None = Field(default=None, gt=0)


class ExistenciaInsumoRespuesta(BaseModel):
    id: int
    bodega_id: int
    insumo_id: int
    unidad_medida_id: int
    cantidad_disponible: Decimal
    cantidad_reservada: Decimal = Decimal("0")
    cantidad_cuarentena: Decimal = Decimal("0")
    actualizado_en: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class MovimientoBodegaCompraRespuesta(BaseModel):
    id: int
    bodega_id: int
    insumo_id: int
    unidad_medida_id: int
    recepcion_linea_id: int
    tipo_movimiento: str
    cantidad: Decimal
    costo_unitario: Decimal | None = None
    fecha_hora: datetime | None = None
    creado_por: int | None = None

    model_config = ConfigDict(from_attributes=True)
