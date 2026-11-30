
from dotenv import load_dotenv

# Cargar variables de entorno antes de importar los módulos
load_dotenv()

import os

from fastapi import FastAPI

# ============================================================
# API - ROUTERS
# ============================================================

from app.api.rol_api import router as rol_router
from app.api.autenticacion_api import router as autenticacion_router
from app.api.usuario_api import router as usuario_router
from app.api.produccion_api import router as produccion_router

# ============================================================
# BASE DE DATOS
# ============================================================

from app.core.database import Base, engine

# ============================================================
# MODELOS DE USUARIOS Y ROLES
# ============================================================

from app.domain.usuario import (
    Auditoria,
    Permiso,
    Rol,
    RolPermiso,
    Usuario,
    UsuarioRol,
)

# ============================================================
# MODELOS DE AUTENTICACIÓN
# ============================================================

from app.domain.autenticacion import (
    CredencialUsuario,
    EventoSeguridad,
    SesionUsuario,
    TokenCuenta,
)

# ============================================================
# MODELOS DE PRODUCCIÓN - HU-027 Y HU-028
# ============================================================

from app.domain.produccion import (
    OrdenProduccion,
    OrdenProduccionLinea,
    OrdenEtapaProgramacion,
    OrdenHistorial,
    OrdenInsumoReserva,
    EtapaRegistro,
    EtapaConsumoInsumo,
    EtapaHistorial,
)

# ============================================================
# MODELOS DE COMPRAS - HU-026
# ============================================================

from app.domain.compras import (
    Insumo,
    ProveedorInsumo,
    OrdenCompraInsumo,
    OrdenCompraLinea,
    RecepcionInsumo,
    RecepcionInsumoLinea,
    CompraHistorial,
    CompraOutbox,
    ExistenciaInsumo,
    MovimientoBodegaCompra,
)

# ============================================================
# MANEJADORES DE ERRORES
# ============================================================

from app.core.errores import registrar_manejadores

# ============================================================
# CONFIGURACIÓN DE FASTAPI
# ============================================================

app = FastAPI(
    title=os.getenv("APP_NAME", "ClothManager API"),
    description=(
        "API de ClothManager desarrollada con arquitectura "
        "de cuatro capas."
    ),
    version="1.0.0",
)

# ============================================================
# INICIALIZACIÓN DE BASE DE DATOS
# ============================================================

@app.on_event("startup")
def crear_tablas():
    """
    Registra y crea las tablas de los modelos importados.

    create_all crea las tablas que no existen, pero no modifica
    automáticamente las estructuras de las tablas existentes.
    """
    Base.metadata.create_all(bind=engine)


# ============================================================
# REGISTRO DE RUTAS
# ============================================================

app.include_router(autenticacion_router)
app.include_router(usuario_router)
app.include_router(rol_router)

# Producción HU-027 y HU-028; compras HU-026
app.include_router(produccion_router)

# ============================================================
# MANEJADORES DE ERRORES
# ============================================================

registrar_manejadores(app)


# ============================================================
# RUTA PRINCIPAL
# ============================================================

@app.get("/", tags=["General"])
def inicio():
    return {
        "mensaje": "ClothManager API funcionando correctamente",
        "estado": "OK",
        "version": "1.0.0",
    }


# ============================================================
# VERIFICACIÓN DE ESTADO
# ============================================================

@app.get("/health", tags=["General"])
def health():
    return {
        "status": "ok",
        "version": "1.0.0",
        "environment": os.getenv(
            "APP_ENV",
            "development",
        ),
    }
