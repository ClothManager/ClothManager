import json
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError

from app.core.permisos import validar_permiso
from app.domain.cliente_mayorista import (
    ClienteMayorista,
    HistorialClasificacionCliente,
)
from app.repositories.cliente_mayorista_repository import (
    ClienteMayoristaRepository,
)


class ClienteMayoristaService:
    MODULO = "MOD-06"
    RECURSO = "CLIENTES_MAYORISTAS"
    RECURSO_CLASIFICACION = "CLASIFICACION_CLIENTE_MAYORISTA"

    def __init__(self, repositorio: ClienteMayoristaRepository):
        self.repositorio = repositorio

    def _error(
        self,
        codigo: str,
        message: str,
        codigo_http: int,
    ) -> HTTPException:
        return HTTPException(
            status_code=codigo_http,
            detail={
                "codigo": codigo,
                "message": message,
                "detalle": [],
            },
        )

    def _validar_permiso(
        self,
        usuario_id: int,
        recurso: str,
        accion: str,
    ) -> None:
        if self.repositorio.es_administrador(usuario_id):
            return

        validar_permiso(
            db=self.repositorio.db,
            usuario_id=usuario_id,
            modulo=self.MODULO,
            recurso=recurso,
            accion=accion,
        )

    def _validar_documento(self, tipo_documento_id: int):
        valor = self.repositorio.obtener_valor_catalogo_activo(
            "TIPO_DOCUMENTO",
            tipo_documento_id,
        )
        if valor is None:
            raise self._error(
                "INVALID_DOCUMENT_TYPE",
                "El tipo de documento no existe o está inactivo.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        return valor

    def _validar_clasificacion(self, tipo_mayorista_id: int):
        valor = self.repositorio.obtener_valor_catalogo_activo(
            "TIPO_CLIENTE_MAYORISTA",
            tipo_mayorista_id,
        )
        if valor is None or valor.codigo not in {"NACIONAL", "EXPORTACION"}:
            raise self._error(
                "INVALID_CUSTOMER_TYPE",
                "La clasificación debe ser un valor activo NACIONAL o EXPORTACION.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        return valor

    def _representar(
        self,
        detalle: tuple,
        incluir_contacto: bool,
    ) -> dict:
        cliente, documento, tipo_mayorista = detalle

        resultado = {
            "id": cliente.id,
            "tipoDocumentoId": cliente.tipo_documento_id,
            "tipoDocumento": documento.codigo,
            "identificacion": cliente.identificacion,
            "nombreRazonSocial": cliente.nombre_razon_social,
            "tipoMayoristaId": cliente.tipo_mayorista_id,
            "tipoMayorista": tipo_mayorista.codigo,
            "estado": cliente.estado,
            "version": cliente.version,
            "creadoEn": cliente.creado_en.isoformat(),
            "creadoPor": cliente.creado_por,
            "actualizadoEn": (
                cliente.actualizado_en.isoformat()
                if cliente.actualizado_en
                else None
            ),
            "actualizadoPor": cliente.actualizado_por,
        }

        if incluir_contacto:
            resultado["correo"] = cliente.correo
            resultado["telefono"] = cliente.telefono

        return resultado

    def crear(self, datos: dict, responsable_id: int) -> dict:
        self._validar_permiso(
            responsable_id,
            self.RECURSO,
            "CREAR",
        )

        documento_id = datos["tipo_documento_id"]
        tipo_id = datos["tipo_mayorista_id"]
        identificacion = datos["identificacion"].strip().upper()

        self._validar_documento(documento_id)
        self._validar_clasificacion(tipo_id)

        if self.repositorio.obtener_por_identificacion(
            documento_id,
            identificacion,
        ):
            raise self._error(
                "DUPLICATE_IDENTIFICATION",
                "Ya existe un cliente con ese tipo y número de identificación.",
                status.HTTP_409_CONFLICT,
            )

        cliente = ClienteMayorista(
            tipo_documento_id=documento_id,
            identificacion=identificacion,
            nombre_razon_social=datos["nombre_razon_social"].strip(),
            correo=datos.get("correo"),
            telefono=datos.get("telefono"),
            tipo_mayorista_id=tipo_id,
            estado="ACTIVO",
            version=1,
            creado_por=responsable_id,
        )

        try:
            self.repositorio.agregar(cliente)
            self.repositorio.guardar()
        except IntegrityError:
            self.repositorio.deshacer()
            raise self._error(
                "DUPLICATE_IDENTIFICATION",
                "Ya existe un cliente con ese tipo y número de identificación.",
                status.HTTP_409_CONFLICT,
            )

        detalle = self.repositorio.obtener_detalle(cliente.id)
        return {
            "success": True,
            "message": "Cliente mayorista registrado correctamente.",
            "data": self._representar(detalle, incluir_contacto=True),
            "trace_id": str(uuid4()),
        }

    def listar(
        self,
        usuario_id: int,
        buscar: str | None,
        tipo_mayorista_id: int | None,
        estado: str | None,
        page: int,
        page_size: int,
    ) -> dict:
        self._validar_permiso(
            usuario_id,
            self.RECURSO,
            "CONSULTAR",
        )

        clientes, total = self.repositorio.listar(
            buscar,
            tipo_mayorista_id,
            estado,
            page,
            page_size,
        )

        data = []
        for cliente in clientes:
            detalle = self.repositorio.obtener_detalle(cliente.id)
            if detalle:
                data.append(
                    self._representar(
                        detalle,
                        incluir_contacto=False,
                    )
                )

        return {
            "success": True,
            "message": "Clientes mayoristas consultados correctamente.",
            "data": data,
            "meta": {
                "page": page,
                "page_size": page_size,
                "total": total,
            },
            "trace_id": str(uuid4()),
        }

    def consultar(self, cliente_id: int, usuario_id: int) -> dict:
        self._validar_permiso(
            usuario_id,
            self.RECURSO,
            "CONSULTAR",
        )

        detalle = self.repositorio.obtener_detalle(cliente_id)
        if detalle is None:
            raise self._error(
                "CUSTOMER_NOT_FOUND",
                "El cliente mayorista indicado no existe.",
                status.HTTP_404_NOT_FOUND,
            )

        return {
            "success": True,
            "message": "Cliente mayorista consultado correctamente.",
            "data": self._representar(detalle, incluir_contacto=True),
            "trace_id": str(uuid4()),
        }

    def actualizar(
        self,
        cliente_id: int,
        datos: dict,
        responsable_id: int,
    ) -> dict:
        self._validar_permiso(
            responsable_id,
            self.RECURSO,
            "MODIFICAR",
        )

        detalle_actual = self.repositorio.obtener_detalle(cliente_id)
        if detalle_actual is None:
            raise self._error(
                "CUSTOMER_NOT_FOUND",
                "El cliente mayorista indicado no existe.",
                status.HTTP_404_NOT_FOUND,
            )

        cliente_actual, _, clasificacion_actual = detalle_actual
        version = datos.pop("version")
        if cliente_actual.version != version:
            raise self._error(
                "VERSION_CONFLICT",
                "El cliente fue actualizado por otra operación. Consulta su versión actual.",
                status.HTTP_409_CONFLICT,
            )

        cambios = {
            clave: valor
            for clave, valor in datos.items()
            if valor is not None
        }

        if "tipo_documento_id" in cambios:
            self._validar_documento(cambios["tipo_documento_id"])

        nueva_identificacion = cambios.get(
            "identificacion",
            cliente_actual.identificacion,
        ).strip().upper()
        nuevo_documento_id = cambios.get(
            "tipo_documento_id",
            cliente_actual.tipo_documento_id,
        )

        if self.repositorio.obtener_por_identificacion(
            nuevo_documento_id,
            nueva_identificacion,
            excluir_id=cliente_id,
        ):
            raise self._error(
                "DUPLICATE_IDENTIFICATION",
                "Ya existe un cliente con ese tipo y número de identificación.",
                status.HTTP_409_CONFLICT,
            )

        if "identificacion" in cambios:
            cambios["identificacion"] = nueva_identificacion

        if "nombre_razon_social" in cambios:
            cambios["nombre_razon_social"] = cambios[
                "nombre_razon_social"
            ].strip()

        if "tipo_mayorista_id" in cambios:
            nueva_clasificacion = self._validar_clasificacion(
                cambios["tipo_mayorista_id"]
            )
            if nueva_clasificacion.id != clasificacion_actual.id:
                self._validar_permiso(
                    responsable_id,
                    self.RECURSO_CLASIFICACION,
                    "MODIFICAR",
                )
                historial = HistorialClasificacionCliente(
                    cliente_id=cliente_id,
                    tipo_anterior=clasificacion_actual.codigo,
                    tipo_nuevo=nueva_clasificacion.codigo,
                    cambiado_por=responsable_id,
                )
                self.repositorio.agregar_historial(historial)

        cambios.update(
            {
                "actualizado_en": datetime.now(timezone.utc),
                "actualizado_por": responsable_id,
                "version": version + 1,
            }
        )

        actualizado = self.repositorio.actualizar_si_version_coincide(
            cliente_id,
            version,
            cambios,
        )
        if not actualizado:
            self.repositorio.deshacer()
            raise self._error(
                "VERSION_CONFLICT",
                "El cliente fue actualizado por otra operación. Consulta su versión actual.",
                status.HTTP_409_CONFLICT,
            )

        try:
            self.repositorio.guardar()
        except IntegrityError:
            self.repositorio.deshacer()
            raise self._error(
                "DUPLICATE_IDENTIFICATION",
                "Ya existe un cliente con ese tipo y número de identificación.",
                status.HTTP_409_CONFLICT,
            )

        detalle = self.repositorio.obtener_detalle(cliente_id)
        return {
            "success": True,
            "message": "Cliente mayorista actualizado correctamente.",
            "data": self._representar(detalle, incluir_contacto=True),
            "trace_id": str(uuid4()),
        }

    def cambiar_estado(
        self,
        cliente_id: int,
        estado: str,
        version: int,
        responsable_id: int,
    ) -> dict:
        self._validar_permiso(
            responsable_id,
            self.RECURSO,
            "MODIFICAR",
        )

        cliente = self.repositorio.obtener_por_id(cliente_id)
        if cliente is None:
            raise self._error(
                "CUSTOMER_NOT_FOUND",
                "El cliente mayorista indicado no existe.",
                status.HTTP_404_NOT_FOUND,
            )

        if cliente.version != version:
            raise self._error(
                "VERSION_CONFLICT",
                "El cliente fue actualizado por otra operación. Consulta su versión actual.",
                status.HTTP_409_CONFLICT,
            )

        actualizado = self.repositorio.actualizar_si_version_coincide(
            cliente_id,
            version,
            {
                "estado": estado,
                "actualizado_en": datetime.now(timezone.utc),
                "actualizado_por": responsable_id,
                "version": version + 1,
            },
        )
        if not actualizado:
            raise self._error(
                "VERSION_CONFLICT",
                "El cliente fue actualizado por otra operación. Consulta su versión actual.",
                status.HTTP_409_CONFLICT,
            )

        self.repositorio.guardar()
        detalle = self.repositorio.obtener_detalle(cliente_id)
        return {
            "success": True,
            "message": "Estado del cliente mayorista actualizado correctamente.",
            "data": self._representar(detalle, incluir_contacto=True),
            "trace_id": str(uuid4()),
        }