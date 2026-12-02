from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.schemas import (
    PlanUnidadesGenerar,
    ProyeccionVentaLocalActualizar,
)
from app.core.auth_dependencies import obtener_usuario_actual
from app.core.database import get_db
from app.domain.usuario import Usuario
from app.repositories.plan_unidades_local_repository import (
    PlanUnidadesLocalRepository,
)
from app.services.plan_unidades_local_service import (
    PlanUnidadesLocalService,
)


router = APIRouter(
    prefix="/api/v1/produccion/colecciones",
    tags=["Unidades adicionales para venta local"],
)


def obtener_servicio(db: Session) -> PlanUnidadesLocalService:
    return PlanUnidadesLocalService(PlanUnidadesLocalRepository(db))


@router.put("/{coleccion_id}/proyecciones-propias")
def actualizar_proyeccion_venta_local(
    coleccion_id: int,
    datos: ProyeccionVentaLocalActualizar,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    servicio = obtener_servicio(db)
    return servicio.actualizar_proyeccion(
        coleccion_id=coleccion_id,
        datos=datos.model_dump(),
        usuario_id=usuario.id,
    )


@router.post("/{coleccion_id}/planes")
def generar_plan_unidades(
    coleccion_id: int,
    datos: PlanUnidadesGenerar,
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    servicio = obtener_servicio(db)
    return servicio.generar_plan(
        coleccion_id=coleccion_id,
        clave_idempotencia=datos.clave_idempotencia,
        motivo=datos.motivo,
        usuario_id=usuario.id,
    )


@router.get("/{coleccion_id}/plan-unidades")
def consultar_plan_unidades(
    coleccion_id: int,
    version: int | None = Query(default=None, ge=1),
    usuario: Usuario = Depends(obtener_usuario_actual),
    db: Session = Depends(get_db),
):
    servicio = obtener_servicio(db)
    return servicio.consultar_plan(
        coleccion_id=coleccion_id,
        version=version,
        usuario_id=usuario.id,
    )