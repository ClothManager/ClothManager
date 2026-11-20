
import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
from dotenv import load_dotenv
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash


# ==========================================================
# CONFIGURACIÓN DEL PROYECTO
# ==========================================================

# Ubicación de la raíz del proyecto ClothManager
BASE_DIR = Path(__file__).resolve().parents[2]

# Cargar explícitamente el archivo .env de la raíz
ENV_FILE = BASE_DIR / ".env"
load_dotenv(dotenv_path=ENV_FILE, override=True)


# ==========================================================
# CONFIGURACIÓN DE SEGURIDAD
# ==========================================================

SECRET_KEY = os.getenv("SECRET_KEY", "").strip()

ALGORITHM = "HS256"

ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
)

if len(SECRET_KEY) < 32:
    raise RuntimeError(
        "SECRET_KEY inválida. Configura en el archivo .env "
        "una clave aleatoria de al menos 32 caracteres."
    )

if SECRET_KEY == "cambia-este-valor-en-produccion":
    raise RuntimeError(
        "No puedes utilizar la clave secreta predeterminada."
    )

password_hasher = PasswordHash.recommended()


# ==========================================================
# CONTRASEÑAS
# ==========================================================

def hash_contrasena(contrasena: str) -> str:
    """Genera un hash seguro de la contraseña."""
    return password_hasher.hash(contrasena)


def verificar_contrasena(
    contrasena: str,
    hash_guardado: str,
) -> bool:
    """Comprueba una contraseña frente a su hash."""
    return password_hasher.verify(contrasena, hash_guardado)


# ==========================================================
# TOKENS SECRETOS
# ==========================================================

def generar_token_secreto() -> str:
    """Genera un token aleatorio seguro."""
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    """Genera el hash SHA-256 de un token."""
    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


# ==========================================================
# JWT - CREACIÓN DE TOKEN DE ACCESO
# ==========================================================

def crear_token_acceso(usuario_id: int, sesion_id: int) -> str:
    """Crea un JWT asociado al usuario y a su sesión."""

    ahora = datetime.now(timezone.utc)

    expiracion = ahora + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    contenido = {
        "sub": str(usuario_id),
        "sid": str(sesion_id),
        "tipo": "access",
        "iat": ahora,
        "exp": expiracion,
    }

    return jwt.encode(
        contenido,
        SECRET_KEY,
        algorithm=ALGORITHM,
    )


# ==========================================================
# JWT - VALIDACIÓN DE TOKEN DE ACCESO
# ==========================================================

def leer_token_acceso(token: str) -> dict:
    """Valida y decodifica un JWT de acceso."""

    contenido = jwt.decode(
        token,
        SECRET_KEY,
        algorithms=[ALGORITHM],
    )

    if contenido.get("tipo") != "access":
        raise InvalidTokenError(
            "El token no es de acceso."
        )

    if not contenido.get("sub") or not contenido.get("sid"):
        raise InvalidTokenError(
            "Al token le faltan datos requeridos."
        )

    return contenido
