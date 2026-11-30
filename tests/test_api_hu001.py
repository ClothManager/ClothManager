
import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.auth_dependencies import obtener_usuario_actual

from app.api.usuario_api import router as usuario_router
from app.api.rol_api import router as rol_router

from app.domain.usuario import (
    Usuario,
    Rol,
    UsuarioRol,
    Permiso,
    RolPermiso,
    Auditoria,
)


@pytest.fixture()
def entorno():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    SessionTest = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
    )

    db = SessionTest()

    administrador = Usuario(
        nombres="Administrador",
        apellidos="Pruebas",
        correo="admin@test.com",
        nombre_usuario="admin_test",
        area="ADMINISTRACION",
        estado="ACTIVO",
    )

    rol_admin = Rol(
        codigo="ADMINISTRADOR",
        nombre="Administrador",
        descripcion="Rol para pruebas",
        activo=True,
    )

    db.add_all([administrador, rol_admin])
    db.commit()
    db.refresh(administrador)
    db.refresh(rol_admin)

    db.add(
        UsuarioRol(
            usuario_id=administrador.id,
            rol_id=rol_admin.id,
        )
    )
    db.commit()

    app = FastAPI()

    app.include_router(usuario_router)
    app.include_router(rol_router)

    def obtener_db_prueba():
        yield db

    def obtener_admin_prueba():
        return administrador

    app.dependency_overrides[get_db] = obtener_db_prueba
    app.dependency_overrides[obtener_usuario_actual] = (
        obtener_admin_prueba
    )

    client = TestClient(app)

    yield {
        "client": client,
        "db": db,
        "administrador": administrador,
    }

    client.close()
    db.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture()
def client(entorno):
    return entorno["client"]


def datos_usuario():
    return {
        "nombres": "Usuario",
        "apellidos": "Prueba",
        "correo": "usuario@test.com",
        "nombre_usuario": "usuario_prueba",
        "area": "PRODUCCION",
        "roles": [],
    }


def test_api_usuarios_requiere_autenticacion(entorno):
    client = entorno["client"]
    app = client.app

    app.dependency_overrides.pop(obtener_usuario_actual)

    respuesta = client.get("/api/v1/usuarios")

    assert respuesta.status_code == 401


def test_api_crear_usuario(client):
    respuesta = client.post(
        "/api/v1/usuarios",
        json=datos_usuario(),
    )

    assert respuesta.status_code == 201

    resultado = respuesta.json()

    assert resultado["success"] is True
    assert resultado["data"]["correo"] == "usuario@test.com"
    assert resultado["data"]["area"] == "PRODUCCION"


def test_api_listar_usuarios(client):
    client.post(
        "/api/v1/usuarios",
        json=datos_usuario(),
    )

    respuesta = client.get("/api/v1/usuarios")

    assert respuesta.status_code == 200
    assert respuesta.json()["success"] is True
    assert len(respuesta.json()["data"]) >= 1


def test_api_rechazar_usuario_sin_datos_obligatorios(client):
    respuesta = client.post(
        "/api/v1/usuarios",
        json={
            "nombres": "Usuario",
            "apellidos": "Prueba",
        },
    )

    assert respuesta.status_code == 422


def test_api_crear_rol(client):
    respuesta = client.post(
        "/api/v1/roles",
        json={
            "codigo": "GESTOR_PRUEBAS",
            "nombre": "Gestor de pruebas",
            "descripcion": "Rol de integración",
        },
    )

    assert respuesta.status_code == 201
    assert respuesta.json()["data"]["codigo"] == "GESTOR_PRUEBAS"


def test_api_listar_roles(client):
    respuesta = client.get("/api/v1/roles")

    assert respuesta.status_code == 200
    assert respuesta.json()["success"] is True


def test_api_rechazar_rol_sin_nombre(client):
    respuesta = client.post(
        "/api/v1/roles",
        json={
            "codigo": "ROL_INVALIDO",
            "nombre": "",
        },
    )

    assert respuesta.status_code == 422
