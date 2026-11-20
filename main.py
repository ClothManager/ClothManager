
from dotenv import load_dotenv

# Cargar variables de entorno antes de importar los módulos
load_dotenv()

import os
from fastapi import FastAPI

# API
from app.api.rol_api import router as rol_router
from app.api.autenticacion_api import router as autenticacion_router
from app.api.usuario_api import router as usuario_router
from app.api.produccion_api import router as produccion_router

# Base de datos
from app.core.database import Base, engine

# Modelos de usuarios y roles
from app.domain.usuario import (
    Auditoria,
    Permiso,
    Rol,
    RolPermiso,
    Usuario,
    UsuarioRol,
)

# Modelos de autenticación
from app.domain.autenticacion import (
    CredencialUsuario,
    EventoSeguridad,
    SesionUsuario,
    TokenCuenta,
)

# Modelos de producción - HU-027
from app.domain.produccion import (
    OrdenProduccion,
    OrdenProduccionLinea,
    OrdenEtapaProgramacion,
    OrdenHistorial,
    OrdenInsumoReserva,
)

# Manejo de errores
from app.core.errores import registrar_manejadores


# Configuración de FastAPI
app = FastAPI(
    title=os.getenv("APP_NAME", "ClothManager API"),
    description="API desarrollada con arquitectura de cuatro capas",
    version="1.0.0",
)


# Crear tablas al iniciar la aplicación
@app.on_event("startup")
def crear_tablas():
    Base.metadata.create_all(bind=engine)


# Registrar rutas
app.include_router(autenticacion_router)
app.include_router(usuario_router)
app.include_router(rol_router)
app.include_router(produccion_router)

# Registrar manejadores de errores
registrar_manejadores(app)


# Ruta principal
@app.get("/")
def inicio():
    return {
        "mensaje": "ClothManager API funcionando correctamente",
        "estado": "OK",
    }


# Verificar estado de la API
@app.get("/health")
def health():
    return {
        "status": "ok",
        "version": "1.0.0",
        "environment": os.getenv("APP_ENV", "development"),
    }
