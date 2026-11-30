import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi import HTTPException

from app.core.database import Base
from app.core.permisos import validar_permiso
from app.domain.usuario import (
    Usuario,
    Rol,
    Permiso,
    UsuarioRol,
    RolPermiso,
)


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    TestingSession = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    session = TestingSession()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def escenario(db):
    usuario = Usuario(
        nombres="Usuario",
        apellidos="Prueba",
        correo="prueba@example.com",
        nombre_usuario="usuario_prueba",
        area="BODEGA",
        estado="ACTIVO",
    )

    db.add(usuario)
    db.flush()

    roles = {}
    for codigo in [
        "ADMINISTRADOR",
        "BODEGA_ALMACENISTA",
        "BODEGA_RECEPCION",
        "BODEGA_SUPERVISOR",
        "CONTABILIDAD",
        "SUPERADMINISTRADOR",
    ]:
        rol = Rol(
            codigo=codigo,
            nombre=codigo,
            activo=True,
        )
        db.add(rol)
        roles[codigo] = rol

    db.flush()

    permisos = {}
    acciones = [
        ("BODEGA", "CREAR"),
        ("BODEGA", "CONSULTAR"),
        ("BODEGA", "ACTUALIZAR"),
        ("EXISTENCIA_INSUMO", "CONSULTAR"),
        ("RECEPCION_INSUMO", "RECIBIR"),
        ("ORDEN_COMPRA_INSUMO", "CONSULTAR"),
    ]

    for recurso, accion in acciones:
        permiso = Permiso(
            modulo="MOD-03",
            recurso=recurso,
            accion=accion,
            activo=True,
        )
        db.add(permiso)
        permisos[(recurso, accion)] = permiso

    db.flush()

    return {
        "usuario": usuario,
        "roles": roles,
        "permisos": permisos,
    }


def asignar_rol(db, usuario, rol):
    db.add(
        UsuarioRol(
            usuario_id=usuario.id,
            rol_id=rol.id,
        )
    )
    db.flush()


def asignar_permiso(db, rol, permiso):
    db.add(
        RolPermiso(
            rol_id=rol.id,
            permiso_id=permiso.id,
        )
    )
    db.flush()


def test_administrador_puede_crear_bodega(db, escenario):
    usuario = escenario["usuario"]
    rol = escenario["roles"]["ADMINISTRADOR"]
    permiso = escenario["permisos"][("BODEGA", "CREAR")]

    asignar_rol(db, usuario, rol)
    asignar_permiso(db, rol, permiso)

    validar_permiso(
        db, usuario.id, "MOD-03", "BODEGA", "CREAR"
    )


def test_almacenista_puede_consultar_existencias(db, escenario):
    usuario = escenario["usuario"]
    rol = escenario["roles"]["BODEGA_ALMACENISTA"]
    permiso = escenario["permisos"][("EXISTENCIA_INSUMO", "CONSULTAR")]

    asignar_rol(db, usuario, rol)
    asignar_permiso(db, rol, permiso)

    validar_permiso(
        db, usuario.id, "MOD-03", "EXISTENCIA_INSUMO", "CONSULTAR"
    )


def test_recepcion_puede_recibir_insumos(db, escenario):
    usuario = escenario["usuario"]
    rol = escenario["roles"]["BODEGA_RECEPCION"]
    permiso = escenario["permisos"][("RECEPCION_INSUMO", "RECIBIR")]

    asignar_rol(db, usuario, rol)
    asignar_permiso(db, rol, permiso)

    validar_permiso(
        db, usuario.id, "MOD-03", "RECEPCION_INSUMO", "RECIBIR"
    )


def test_supervisor_puede_actualizar_bodega(db, escenario):
    usuario = escenario["usuario"]
    rol = escenario["roles"]["BODEGA_SUPERVISOR"]
    permiso = escenario["permisos"][("BODEGA", "ACTUALIZAR")]

    asignar_rol(db, usuario, rol)
    asignar_permiso(db, rol, permiso)

    validar_permiso(
        db, usuario.id, "MOD-03", "BODEGA", "ACTUALIZAR"
    )


def test_contabilidad_puede_consultar_ordenes(db, escenario):
    usuario = escenario["usuario"]
    rol = escenario["roles"]["CONTABILIDAD"]
    permiso = escenario["permisos"][("ORDEN_COMPRA_INSUMO", "CONSULTAR")]

    asignar_rol(db, usuario, rol)
    asignar_permiso(db, rol, permiso)

    validar_permiso(
        db, usuario.id, "MOD-03", "ORDEN_COMPRA_INSUMO", "CONSULTAR"
    )


def test_usuario_sin_permiso_recibe_403(db, escenario):
    usuario = escenario["usuario"]

    with pytest.raises(HTTPException) as error:
        validar_permiso(
            db, usuario.id, "MOD-03", "BODEGA", "DESACTIVAR"
        )

    assert error.value.status_code == 403


def test_superadministrador_tiene_acceso_global(db, escenario):
    usuario = escenario["usuario"]
    rol = escenario["roles"]["SUPERADMINISTRADOR"]

    asignar_rol(db, usuario, rol)

    validar_permiso(
        db, usuario.id, "MOD-03", "BODEGA", "DESACTIVAR"
    )


def test_usuario_inactivo_no_puede_acceder(db, escenario):
    usuario = escenario["usuario"]
    usuario.estado = "INACTIVO"
    db.flush()

    with pytest.raises(HTTPException) as error:
        validar_permiso(
            db, usuario.id, "MOD-03", "BODEGA", "CONSULTAR"
        )

    assert error.value.status_code == 401
