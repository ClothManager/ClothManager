import os
from sqlalchemy import inspect, text
from app.domain.coleccion import Coleccion, SecuenciaColeccion
from app.api.coleccion_api import router as coleccion_router
from app.domain.coleccion import Coleccion
from dotenv import load_dotenv
from fastapi import FastAPI
from app.api.precio_cliente_api import router as precio_cliente_router
from app.api.pedido_web_api import router as pedido_web_router
from app.api.pedido_mayorista_api import router as pedido_mayorista_router
from app.api.plan_unidades_local_api import router as plan_unidades_local_router
from app.api.orden_trazo_api import router as orden_trazo_router
from app.api.ejecucion_corte_api import router as ejecucion_corte_router
from app.api.orden_trazo_complementaria_api import (
    router as orden_trazo_complementaria_router,
)
from app.api.fusionado_api import router as fusionado_router
from app.api.asignacion_taller_api import router as asignacion_taller_router
from app.api.recepcion_taller_api import router as recepcion_taller_router
from app.api.revision_prenda_api import router as revision_prenda_router
from app.api.empaque_api import router as empaque_router
from app.api.pedido_whatsapp_api import router as pedido_whatsapp_router
from app.api.cliente_mayorista_api import router as cliente_mayorista_router
from app.domain.cliente_mayorista import (
    ClienteMayorista,
    HistorialClasificacionCliente,
)
from app.api.precio_referencia_api import router as precio_referencia_router
from app.domain.precio_referencia import PrecioReferencia
from app.domain.pedido_mayorista import HistorialPedidoMayorista, PedidoMayorista, PedidoMayoristaLinea
from app.domain.pedido_whatsapp import HistorialPedidoWhatsApp, PedidoWhatsApp, PedidoWhatsAppLinea
from app.domain.pedido_web import (
    EventoIntegracionWeb,
    PedidoWeb,
    PedidoWebCompradorSnapshot,
    PedidoWebDireccionSnapshot,
    PedidoWebLinea,

)
from app.domain.referencia import Referencia
from app.domain.catalogo import (
    AuditoriaCatalogo,
    CatalogoParametro,
    ReferenciaValorParametro,
    ValorParametro,
)
from app.api.autenticacion_api import router as autenticacion_router
from app.api.referencia_api import (
    coleccion_router as coleccion_referencias_router,
)
from app.api.referencia_api import router as referencia_router
from app.api.compra_insumo_api import router as compra_insumo_router
from app.domain.compra_insumo import (
    CompraInsumo,
    CompraInsumoDetalle,
    ExistenciaInsumo,
    MovimientoBodega,
    Proveedor,
    RecepcionInsumo,
    RecepcionInsumoDetalle,
)
from app.domain.referencia import Referencia
from app.api.catalogo_api import router as catalogo_router
from app.api.parametro_api import router as parametro_router
from app.api.rol_api import router as rol_router
from app.api.usuario_api import router as usuario_router
from app.core.database import Base, SessionLocal, engine
from app.core.errores import registrar_manejadores
from app.core.migraciones import (
    migrar_estados_cierre_orden_trazo,
    migrar_esquema_lotes_fusionado,
)
from app.domain.plan_talla_referencia import PlanTallaReferencia
from app.domain.plan_unidades_local import PlanProduccionColeccionSnapshot
from app.domain.orden_trazo import OrdenTrazo, OrdenTrazoTalla
from app.domain.ejecucion_corte import (
    AsignacionCortador,
    CierreCorte,
    RegistroCorte,
)
from app.domain.orden_trazo_complementaria import (
    HistorialOrdenTrazoComplementaria,
    OrdenTrazoComplementaria,
)
from app.domain.fusionado import HistorialFusionado, LoteFusionado, RegistroFusionado
from app.domain.asignacion_taller import AsignacionTaller, HistorialAsignacionTaller
from app.domain.recepcion_taller import (
    CierreRecepcionTaller,
    EntregaTaller,
    HistorialRecepcionTaller,
    RecepcionTaller,
)
from app.domain.revision_prenda import (
    CasoRevisionDetalleTalla,
    CasoRevisionPrenda,
    EventoRevisionPrenda,
)
from app.domain.empaque import (
    HistorialEmpaque,
    LoteEmpaque,
    PaqueteProduccion,
    SesionEmpaque,
)
from app.api.plan_talla_api import router as plan_talla_router
from app.core.seed_catalogos import sembrar_catalogos_base
from app.domain.autenticacion import (
    CredencialUsuario,
    EventoSeguridad,
    SesionUsuario,
    TokenCuenta,
)
from app.domain.catalogo import (
    AuditoriaCatalogo,
    CatalogoParametro,
    ValorParametro,
)
from app.domain.parametro import Color, Talla
from app.domain.usuario import (
    Auditoria,
    Permiso,
    Rol,
    RolPermiso,
    Usuario,
    UsuarioRol,
)
from app.api.insumo_api import (
    insumos_router,
    referencias_router as referencia_insumos_router,
)
from app.domain.insumo import Insumo, RequerimientoInsumoReferencia
from app.api.pedido_consolidado_api import (
    router as pedido_consolidado_router,
)

from app.api.pedido_consulta_api import router as pedido_consulta_router
from app.api.modificacion_preventa_api import router as modificacion_preventa_router
from app.domain.modificacion_preventa import (CancelacionExcepcionalPedidoMayorista, DetalleSolicitudModificacionPreventa, HistorialModificacionPreventa, SolicitudModificacionPreventa, VersionDemandaPreventa)

load_dotenv()

app = FastAPI(
    title=os.getenv("APP_NAME", "ClothManager API"),
    description="API desarrollada con arquitectura de cuatro capas",
    version="1.0.0",
)

Base.metadata.create_all(bind=engine)
@app.on_event("startup")
def crear_tablas():
    Base.metadata.create_all(bind=engine)
    migrar_estados_cierre_orden_trazo()
    migrar_esquema_lotes_fusionado()
    columnas_revision_prenda = {
        columna["name"]
        for columna in inspect(engine).get_columns("casos_revision_prenda")
    }
    with engine.begin() as conexion:
        if "referencia_snapshot" not in columnas_revision_prenda:
            conexion.execute(text(
                "ALTER TABLE casos_revision_prenda "
                "ADD COLUMN referencia_snapshot JSON NOT NULL DEFAULT '{}'"
            ))
        if "color_snapshot" not in columnas_revision_prenda:
            conexion.execute(text(
                "ALTER TABLE casos_revision_prenda "
                "ADD COLUMN color_snapshot JSON NOT NULL DEFAULT '{}'"
            ))
        conexion.execute(text(
            "UPDATE casos_revision_prenda "
            "SET referencia_snapshot = json_object("
            "'id', referencia_id, "
            "'codigo', (SELECT codigo FROM referencias "
            "WHERE referencias.id = casos_revision_prenda.referencia_id), "
            "'nombre', (SELECT nombre_referencia FROM referencias "
            "WHERE referencias.id = casos_revision_prenda.referencia_id)) "
            "WHERE referencia_snapshot = '{}'"
        ))
        conexion.execute(text(
            "UPDATE casos_revision_prenda "
            "SET color_snapshot = json_object("
            "'id', color_id, "
            "'codigo', (SELECT codigo FROM colores "
            "WHERE colores.id = casos_revision_prenda.color_id), "
            "'nombre', (SELECT nombre FROM colores "
            "WHERE colores.id = casos_revision_prenda.color_id)) "
            "WHERE color_snapshot = '{}'"
        ))
    columnas_solicitudes = {
        columna["name"]
        for columna in inspect(engine).get_columns("solicitudes_modificacion_preventa")
    }
    if "cancelar_pedido" not in columnas_solicitudes:
        with engine.begin() as conexion:
            conexion.execute(text(
                "ALTER TABLE solicitudes_modificacion_preventa "
                "ADD COLUMN cancelar_pedido BOOLEAN NOT NULL DEFAULT 0"
            ))

    columnas_plan_snapshot = {
        columna["name"]
        for columna in inspect(engine).get_columns(
            "planes_produccion_coleccion_snapshot"
        )
    }
    if "hash_proyecciones" not in columnas_plan_snapshot:
        with engine.begin() as conexion:
            conexion.execute(text(
                "ALTER TABLE planes_produccion_coleccion_snapshot "
                "ADD COLUMN hash_proyecciones VARCHAR(64) NOT NULL DEFAULT ''"
            ))

    tallas_iniciales = [
        ("S", "S", 1),
        ("M", "M", 2),
        ("L", "L", 3),
        ("XL", "XL", 4),
        ("XXL", "XXL", 5),
    ]

    db = SessionLocal()

    try:
        for codigo, nombre, orden in tallas_iniciales:
            talla_existente = (
                db.query(Talla)
                .filter_by(codigo=codigo)
                .first()
            )

            if talla_existente is None:
                db.add(
                    Talla(
                        codigo=codigo,
                        nombre=nombre,
                        orden=orden,
                        activo=True,
                    )
                )

        sembrar_catalogos_base(db)
        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


app.include_router(autenticacion_router)
app.include_router(usuario_router)
app.include_router(rol_router)
app.include_router(parametro_router)
app.include_router(catalogo_router)
app.include_router(coleccion_router)
app.include_router(referencia_router)
app.include_router(coleccion_referencias_router)
app.include_router(cliente_mayorista_router)
app.include_router(plan_talla_router)
app.include_router(precio_referencia_router)
app.include_router(insumos_router)
app.include_router(referencia_insumos_router)
app.include_router(compra_insumo_router)
app.include_router(precio_cliente_router)
app.include_router(pedido_web_router)
app.include_router(pedido_mayorista_router)
app.include_router(pedido_whatsapp_router)
app.include_router(pedido_consulta_router)
app.include_router(modificacion_preventa_router)
app.include_router(pedido_consolidado_router)
app.include_router(plan_unidades_local_router)
app.include_router(orden_trazo_router)
app.include_router(ejecucion_corte_router)
app.include_router(orden_trazo_complementaria_router)
app.include_router(fusionado_router)
app.include_router(asignacion_taller_router)
app.include_router(recepcion_taller_router)
app.include_router(revision_prenda_router)
app.include_router(empaque_router)
registrar_manejadores(app)


@app.get("/")
def inicio():
    return {
        "mensaje": "ClothManager API funcionando correctamente",
        "estado": "OK",
    }


@app.get("/health")
def health():
    return {
        "status": "ok",
        "version": "1.0.0",
        "environment": os.getenv("APP_ENV", "development"),
    }
