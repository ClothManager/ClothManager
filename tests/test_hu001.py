
import pytest

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.domain.usuario import (
    Auditoria,
    Permiso,
    Rol,
    RolPermiso,
    Usuario,
    UsuarioRol,
)
from app.repositories.usuario_repository import UsuarioRepository
from app.repositories.rol_repository import RolRepository
from app.services.usuario_service import UsuarioService
from app.services.rol_service import RolService
from app.core.permisos import validar_permiso


# ==========================================================
# CONFIGURACIÓN DE BASE DE DATOS PARA PRUEBAS
# ==========================================================

@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
    )

    session = TestingSessionLocal()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


# ==========================================================
# FIXTURES
# ==========================================================

@pytest.fixture
def responsable(db):
    usuario = Usuario(
        nombres="Administrador",
        apellidos="Pruebas",
        correo="admin@test.com",
        nombre_usuario="admin_test",
        area="ADMINISTRACION",
        estado="ACTIVO",
    )

    db.add(usuario)
    db.commit()
    db.refresh(usuario)

    return usuario


@pytest.fixture
def usuario_service(db):
    return UsuarioService(UsuarioRepository(db))


@pytest.fixture
def rol_service(db):
    return RolService(RolRepository(db))


# ==========================================================
# FUNCIONES AUXILIARES
# ==========================================================

def crear_usuario_prueba(
    db,
    responsable_id,
    correo="usuario@test.com",
    nombre_usuario="usuario_test",
    estado="ACTIVO",
):
    usuario = Usuario(
        nombres="Usuario",
        apellidos="Prueba",
        correo=correo,
        nombre_usuario=nombre_usuario,
        area="PRODUCCION",
        estado=estado,
        creado_por=responsable_id,
    )

    db.add(usuario)
    db.commit()
    db.refresh(usuario)

    return usuario


def crear_rol_prueba(
    db,
    codigo="GESTOR",
    activo=True,
):
    rol = Rol(
        codigo=codigo,
        nombre="Gestor de pruebas",
        descripcion="Rol utilizado en pruebas",
        activo=activo,
    )

    db.add(rol)
    db.commit()
    db.refresh(rol)

    return rol


# ==========================================================
# PRUEBAS DE USUARIOS
# ==========================================================

def test_crear_usuario_correctamente(
    db,
    usuario_service,
    responsable,
):
    usuario = usuario_service.crear_usuario(
        {
            "nombres": "Carlos",
            "apellidos": "Prueba",
            "correo": "CARLOS@TEST.COM",
            "nombre_usuario": "CARLOS_TEST",
            "area": "produccion",
            "roles": [],
        },
        responsable.id,
    )

    assert usuario.id is not None
    assert usuario.correo == "carlos@test.com"
    assert usuario.nombre_usuario == "carlos_test"
    assert usuario.area == "PRODUCCION"
    assert usuario.estado == "ACTIVO"

    auditoria = (
        db.query(Auditoria)
        .filter(Auditoria.usuario_objetivo_id == usuario.id)
        .first()
    )

    assert auditoria is not None
    assert auditoria.accion == "CREAR_USUARIO"


def test_rechazar_correo_duplicado(
    usuario_service,
    responsable,
):
    datos = {
        "nombres": "Carlos",
        "apellidos": "Prueba",
        "correo": "duplicado@test.com",
        "nombre_usuario": "carlos1",
        "area": "PRODUCCION",
        "roles": [],
    }

    usuario_service.crear_usuario(datos, responsable.id)

    datos["nombre_usuario"] = "carlos2"

    with pytest.raises(HTTPException) as error:
        usuario_service.crear_usuario(datos, responsable.id)

    assert error.value.status_code == 409


def test_rechazar_nombre_usuario_duplicado(
    usuario_service,
    responsable,
):
    datos = {
        "nombres": "Carlos",
        "apellidos": "Prueba",
        "correo": "primero@test.com",
        "nombre_usuario": "usuario_repetido",
        "area": "PRODUCCION",
        "roles": [],
    }

    usuario_service.crear_usuario(datos, responsable.id)

    datos["correo"] = "segundo@test.com"

    with pytest.raises(HTTPException) as error:
        usuario_service.crear_usuario(datos, responsable.id)

    assert error.value.status_code == 409


def test_listar_usuarios_por_area(
    usuario_service,
    responsable,
):
    usuario_service.crear_usuario(
        {
            "nombres": "Carlos",
            "apellidos": "Produccion",
            "correo": "carlos@test.com",
            "nombre_usuario": "carlos_prod",
            "area": "PRODUCCION",
        },
        responsable.id,
    )

    usuarios = usuario_service.listar_usuarios(
        area="produccion"
    )

    assert len(usuarios) == 1
    assert usuarios[0].area == "PRODUCCION"


def test_actualizar_datos_usuario(
    db,
    usuario_service,
    responsable,
):
    usuario = crear_usuario_prueba(
        db,
        responsable.id,
    )

    actualizado = usuario_service.actualizar_usuario(
        usuario.id,
        {"nombres": "Nombre Actualizado"},
        responsable.id,
    )

    assert actualizado.nombres == "Nombre Actualizado"
    assert actualizado.actualizado_por == responsable.id

    auditoria = (
        db.query(Auditoria)
        .filter(
            Auditoria.usuario_objetivo_id == usuario.id,
            Auditoria.accion == "ACTUALIZAR_USUARIO",
        )
        .first()
    )

    assert auditoria is not None


def test_actualizacion_general_no_puede_cambiar_estado(
    db,
    usuario_service,
    responsable,
):
    usuario = crear_usuario_prueba(
        db,
        responsable.id,
    )

    with pytest.raises(HTTPException) as error:
        usuario_service.actualizar_usuario(
            usuario.id,
            {"estado": "INACTIVO"},
            responsable.id,
        )

    assert error.value.status_code == 422
    assert usuario.estado == "ACTIVO"


def test_inactivar_usuario_y_registrar_auditoria(
    db,
    usuario_service,
    responsable,
):
    usuario = crear_usuario_prueba(
        db,
        responsable.id,
    )

    resultado = usuario_service.inactivar_usuario(
        usuario.id,
        responsable.id,
    )

    assert resultado.estado == "INACTIVO"

    auditoria = (
        db.query(Auditoria)
        .filter(
            Auditoria.usuario_objetivo_id == usuario.id,
            Auditoria.accion == "INACTIVAR_USUARIO",
        )
        .first()
    )

    assert auditoria is not None


def test_usuario_inactivo_no_puede_modificar_roles(
    db,
    usuario_service,
    responsable,
):
    usuario = crear_usuario_prueba(
        db,
        responsable.id,
        estado="INACTIVO",
    )

    crear_rol_prueba(db)

    with pytest.raises(HTTPException) as error:
        usuario_service.actualizar_roles(
            usuario.id,
            ["GESTOR"],
            responsable.id,
        )

    assert error.value.status_code == 409

    asignaciones = (
        db.query(UsuarioRol)
        .filter(UsuarioRol.usuario_id == usuario.id)
        .all()
    )

    assert asignaciones == []


def test_rechazar_asignacion_de_rol_inactivo(
    db,
    usuario_service,
    responsable,
):
    usuario = crear_usuario_prueba(
        db,
        responsable.id,
    )

    crear_rol_prueba(
        db,
        codigo="ROL_INACTIVO",
        activo=False,
    )

    with pytest.raises(HTTPException) as error:
        usuario_service.actualizar_roles(
            usuario.id,
            ["ROL_INACTIVO"],
            responsable.id,
        )

    assert error.value.status_code == 422


# ==========================================================
# PRUEBAS DE ROLES Y PERMISOS
# ==========================================================

def test_crear_rol_correctamente(
    db,
    rol_service,
    responsable,
):
    rol = rol_service.crear_rol(
        {
            "codigo": "SUPERVISOR",
            "nombre": "Supervisor",
            "descripcion": "Rol de supervisión",
        },
        responsable.id,
    )

    assert rol.id is not None
    assert rol.codigo == "SUPERVISOR"
    assert rol.activo is True

    auditoria = (
        db.query(Auditoria)
        .filter(Auditoria.accion == "CREAR_ROL")
        .first()
    )

    assert auditoria is not None


def test_rechazar_codigo_de_rol_duplicado(
    rol_service,
    responsable,
):
    datos = {
        "codigo": "GESTOR",
        "nombre": "Gestor",
    }

    rol_service.crear_rol(datos, responsable.id)

    with pytest.raises(HTTPException) as error:
        rol_service.crear_rol(datos, responsable.id)

    assert error.value.status_code == 409


def test_no_modificar_permisos_de_rol_inactivo(
    db,
    rol_service,
    responsable,
):
    crear_rol_prueba(
        db,
        codigo="ROL_BLOQUEADO",
        activo=False,
    )

    with pytest.raises(HTTPException) as error:
        rol_service.actualizar_permisos(
            "ROL_BLOQUEADO",
            [],
            responsable.id,
        )

    assert error.value.status_code == 409


def test_asignar_permiso_a_rol_activo(
    db,
    rol_service,
    responsable,
):
    rol = crear_rol_prueba(db)

    permiso = Permiso(
        modulo="PRODUCCION",
        recurso="ORDENES",
        accion="CONSULTAR",
        activo=True,
    )

    db.add(permiso)
    db.commit()
    db.refresh(permiso)

    rol_service.actualizar_permisos(
        rol.codigo,
        [
            {
                "modulo": "PRODUCCION",
                "recurso": "ORDENES",
                "accion": "CONSULTAR",
            }
        ],
        responsable.id,
    )

    asignacion = (
        db.query(RolPermiso)
        .filter(
            RolPermiso.rol_id == rol.id,
            RolPermiso.permiso_id == permiso.id,
        )
        .first()
    )

    assert asignacion is not None
    assert asignacion.asignado_por == responsable.id


def test_rechazar_permiso_que_no_existe(
    db,
    rol_service,
    responsable,
):
    # Corrección: ahora se proporciona db al crear el rol.
    crear_rol_prueba(
        db,
        codigo="GESTOR",
    )

    with pytest.raises(HTTPException) as error:
        rol_service.actualizar_permisos(
            "GESTOR",
            [
                {
                    "modulo": "PRODUCCION",
                    "recurso": "INEXISTENTE",
                    "accion": "CONSULTAR",
                }
            ],
            responsable.id,
        )

    assert error.value.status_code == 422


# ==========================================================
# PRUEBAS DE AUTORIZACIÓN
# ==========================================================

def test_usuario_sin_permiso_recibe_403(
    db,
    responsable,
):
    usuario = crear_usuario_prueba(
        db,
        responsable.id,
    )

    with pytest.raises(HTTPException) as error:
        validar_permiso(
            db,
            usuario.id,
            "PRODUCCION",
            "ORDENES",
            "CONSULTAR",
        )

    assert error.value.status_code == 403


def test_usuario_inactivo_recibe_401(
    db,
    responsable,
):
    usuario = crear_usuario_prueba(
        db,
        responsable.id,
        estado="INACTIVO",
    )

    with pytest.raises(HTTPException) as error:
        validar_permiso(
            db,
            usuario.id,
            "PRODUCCION",
            "ORDENES",
            "CONSULTAR",
        )

    assert error.value.status_code == 401


def test_usuario_con_permiso_puede_acceder(
    db,
    responsable,
):
    usuario = crear_usuario_prueba(
        db,
        responsable.id,
    )

    rol = crear_rol_prueba(db)

    permiso = Permiso(
        modulo="PRODUCCION",
        recurso="ORDENES",
        accion="CONSULTAR",
        activo=True,
    )

    db.add(permiso)
    db.commit()
    db.refresh(permiso)

    db.add(
        UsuarioRol(
            usuario_id=usuario.id,
            rol_id=rol.id,
            asignado_por=responsable.id,
        )
    )

    db.add(
        RolPermiso(
            rol_id=rol.id,
            permiso_id=permiso.id,
            asignado_por=responsable.id,
        )
    )

    db.commit()

    # No debe lanzar HTTPException.
    validar_permiso(
        db,
        usuario.id,
        "PRODUCCION",
        "ORDENES",
        "CONSULTAR",
    )
