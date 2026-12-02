
import json
from datetime import datetime, timezone

from fastapi import HTTPException

from app.domain.usuario import Usuario
from app.repositories.usuario_repository import UsuarioRepository


AREAS_VALIDAS = {
    "ADMINISTRACION",
    "PRODUCCION",
    "BODEGA",
    "VENTAS",
    "CONTABILIDAD",
}

ESTADOS_VALIDOS = {"ACTIVO", "INACTIVO"}


class UsuarioService:
    def __init__(self, repositorio: UsuarioRepository):
        self.repositorio = repositorio

    def _normalizar_roles(self, codigos_roles: list[str]) -> list[str]:
        if not isinstance(codigos_roles, list):
            raise HTTPException(
                status_code=422,
                detail="La lista de roles no tiene un formato válido",
            )

        roles_normalizados = []

        for codigo in codigos_roles:
            if not isinstance(codigo, str) or not codigo.strip():
                raise HTTPException(
                    status_code=422,
                    detail="Los códigos de roles deben ser válidos",
                )

            roles_normalizados.append(codigo.strip().upper())

        if len(roles_normalizados) != len(set(roles_normalizados)):
            raise HTTPException(
                status_code=422,
                detail="No se permiten roles duplicados",
            )

        return roles_normalizados

    def _validar_area(self, area: str) -> str:
        if not isinstance(area, str):
            raise HTTPException(
                status_code=422,
                detail="El área debe ser un texto válido",
            )

        area = area.strip().upper()

        if area not in AREAS_VALIDAS:
            raise HTTPException(
                status_code=422,
                detail="Área no válida",
            )

        return area

    def _validar_estado(self, estado: str) -> str:
        if not isinstance(estado, str):
            raise HTTPException(
                status_code=422,
                detail="El estado debe ser un texto válido",
            )

        estado = estado.strip().upper()

        if estado not in ESTADOS_VALIDOS:
            raise HTTPException(
                status_code=422,
                detail="Estado no válido",
            )

        return estado

    def _obtener_roles_validados(
        self,
        codigos_roles: list[str],
    ):
        codigos_roles = self._normalizar_roles(codigos_roles)

        roles = self.repositorio.obtener_roles_activos(codigos_roles)

        if len(roles) != len(codigos_roles):
            raise HTTPException(
                status_code=422,
                detail="Uno o más roles no existen o están inactivos",
            )

        return roles, codigos_roles

    def crear_usuario(
        self,
        datos: dict,
        responsable_id: int,
    ) -> Usuario:
        correo = datos["correo"].strip().lower()
        nombre_usuario = datos["nombre_usuario"].strip().lower()

        codigos_roles = datos.get("roles", [])

        if self.repositorio.obtener_por_correo(correo):
            raise HTTPException(
                status_code=409,
                detail="Ya existe un usuario con ese correo",
            )

        if self.repositorio.obtener_por_nombre_usuario(nombre_usuario):
            raise HTTPException(
                status_code=409,
                detail="Ya existe ese nombre de usuario",
            )

        area = self._validar_area(datos["area"])
        estado = self._validar_estado(
            datos.get("estado", "ACTIVO")
        )

        roles, codigos_roles = self._obtener_roles_validados(
            codigos_roles
        )

        usuario = Usuario(
            nombres=datos["nombres"].strip(),
            apellidos=datos["apellidos"].strip(),
            correo=correo,
            nombre_usuario=nombre_usuario,
            area=area,
            estado=estado,
            creado_por=responsable_id,
        )

        try:
            self.repositorio.agregar(usuario)

            self.repositorio.asignar_roles(
                usuario.id,
                roles,
                responsable_id,
            )

            self.repositorio.registrar_auditoria(
                usuario_objetivo_id=usuario.id,
                responsable_id=responsable_id,
                accion="CREAR_USUARIO",
                despues=json.dumps(
                    {
                        "correo": correo,
                        "nombre_usuario": nombre_usuario,
                        "area": area,
                        "roles": codigos_roles,
                        "estado": estado,
                    },
                    ensure_ascii=False,
                ),
            )

            self.repositorio.guardar_cambios()

            return usuario

        except Exception:
            self.repositorio.deshacer_cambios()
            raise

    def listar_usuarios(
        self,
        buscar: str | None = None,
        area: str | None = None,
        estado: str | None = None,
        rol: str | None = None,
    ) -> list[Usuario]:

        if area is not None:
            area = self._validar_area(area)

        if estado is not None:
            estado = self._validar_estado(estado)

        return self.repositorio.listar(
            buscar=buscar,
            area=area,
            estado=estado,
            rol=rol,
        )

    def obtener_usuario(self, usuario_id: int) -> Usuario:
        usuario = self.repositorio.obtener_por_id(usuario_id)

        if usuario is None:
            raise HTTPException(
                status_code=404,
                detail="Usuario no encontrado",
            )

        return usuario

    def actualizar_usuario(
        self,
        usuario_id: int,
        datos: dict,
        responsable_id: int,
    ) -> Usuario:

        usuario = self.repositorio.obtener_por_id(usuario_id)

        if usuario is None:
            raise HTTPException(
                status_code=404,
                detail="Usuario no encontrado",
            )

        cambios = {
            campo: valor
            for campo, valor in datos.items()
            if valor is not None
        }

        # El estado solamente puede cambiarse mediante
        # el procedimiento específico de inactivación.
        if "estado" in cambios:
            raise HTTPException(
                status_code=422,
                detail=(
                    "El estado del usuario no puede modificarse "
                    "mediante la actualización general. "
                    "Utilice el proceso de inactivación."
                ),
            )

        campos_permitidos = {
            "nombres",
            "apellidos",
            "correo",
            "nombre_usuario",
            "area",
        }

        campos_invalidos = set(cambios) - campos_permitidos

        if campos_invalidos:
            raise HTTPException(
                status_code=422,
                detail="Se enviaron campos que no se pueden actualizar",
            )

        if "correo" in cambios:
            if not isinstance(cambios["correo"], str):
                raise HTTPException(
                    status_code=422,
                    detail="El correo debe ser un texto válido",
                )

            cambios["correo"] = cambios["correo"].strip().lower()

            existente = self.repositorio.obtener_por_correo(
                cambios["correo"]
            )

            if existente is not None and existente.id != usuario.id:
                raise HTTPException(
                    status_code=409,
                    detail="Ya existe un usuario con ese correo",
                )

        if "nombre_usuario" in cambios:
            if not isinstance(cambios["nombre_usuario"], str):
                raise HTTPException(
                    status_code=422,
                    detail="El nombre de usuario debe ser un texto válido",
                )

            cambios["nombre_usuario"] = (
                cambios["nombre_usuario"].strip().lower()
            )

            existente = self.repositorio.obtener_por_nombre_usuario(
                cambios["nombre_usuario"]
            )

            if existente is not None and existente.id != usuario.id:
                raise HTTPException(
                    status_code=409,
                    detail="Ya existe ese nombre de usuario",
                )

        if "area" in cambios:
            cambios["area"] = self._validar_area(cambios["area"])

        for campo in ("nombres", "apellidos"):
            if campo in cambios:
                if not isinstance(cambios[campo], str):
                    raise HTTPException(
                        status_code=422,
                        detail=f"{campo} debe ser un texto válido",
                    )

                cambios[campo] = cambios[campo].strip()

                if not cambios[campo]:
                    raise HTTPException(
                        status_code=422,
                        detail=f"{campo} no puede estar vacío",
                    )

        if not cambios:
            return usuario

        antes = {
            campo: getattr(usuario, campo)
            for campo in cambios
        }

        for campo, valor in cambios.items():
            setattr(usuario, campo, valor)

        usuario.actualizado_en = datetime.now(timezone.utc)
        usuario.actualizado_por = responsable_id

        try:
            self.repositorio.registrar_auditoria(
                usuario_objetivo_id=usuario.id,
                responsable_id=responsable_id,
                accion="ACTUALIZAR_USUARIO",
                antes=json.dumps(
                    antes,
                    ensure_ascii=False,
                    default=str,
                ),
                despues=json.dumps(
                    cambios,
                    ensure_ascii=False,
                    default=str,
                ),
            )

            self.repositorio.guardar_cambios()

            return usuario

        except Exception:
            self.repositorio.deshacer_cambios()
            raise

    def inactivar_usuario(
        self,
        usuario_id: int,
        responsable_id: int,
    ) -> Usuario:

        usuario = self.repositorio.obtener_por_id(usuario_id)

        if usuario is None:
            raise HTTPException(
                status_code=404,
                detail="Usuario no encontrado",
            )

        if usuario.estado == "INACTIVO":
            return usuario

        estado_anterior = usuario.estado

        usuario.estado = "INACTIVO"
        usuario.actualizado_en = datetime.now(timezone.utc)
        usuario.actualizado_por = responsable_id

        try:
            self.repositorio.registrar_auditoria(
                usuario_objetivo_id=usuario.id,
                responsable_id=responsable_id,
                accion="INACTIVAR_USUARIO",
                antes=json.dumps(
                    {"estado": estado_anterior},
                    ensure_ascii=False,
                ),
                despues=json.dumps(
                    {"estado": "INACTIVO"},
                    ensure_ascii=False,
                ),
            )

            self.repositorio.guardar_cambios()

            return usuario

        except Exception:
            self.repositorio.deshacer_cambios()
            raise

    def actualizar_roles(
        self,
        usuario_id: int,
        codigos_roles: list[str],
        responsable_id: int,
    ) -> Usuario:

        usuario = self.repositorio.obtener_por_id(usuario_id)

        if usuario is None:
            raise HTTPException(
                status_code=404,
                detail="Usuario no encontrado",
            )

        # No permitir asignar, quitar o modificar roles
        # cuando el usuario se encuentra inactivo.
        if usuario.estado != "ACTIVO":
            raise HTTPException(
                status_code=409,
                detail=(
                    "No se pueden modificar los roles "
                    "de un usuario inactivo."
                ),
            )

        roles, codigos_roles = self._obtener_roles_validados(
            codigos_roles
        )

        roles_anteriores = self.repositorio.listar_codigos_roles(
            usuario_id
        )

        try:
            self.repositorio.quitar_roles(usuario_id)

            self.repositorio.asignar_roles(
                usuario_id,
                roles,
                responsable_id,
            )

            self.repositorio.registrar_auditoria(
                usuario_objetivo_id=usuario_id,
                responsable_id=responsable_id,
                accion="ACTUALIZAR_ROLES",
                antes=json.dumps(
                    roles_anteriores,
                    ensure_ascii=False,
                ),
                despues=json.dumps(
                    codigos_roles,
                    ensure_ascii=False,
                ),
            )

            self.repositorio.guardar_cambios()

            return usuario

        except Exception:
            self.repositorio.deshacer_cambios()
            raise
