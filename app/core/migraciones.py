import re

from app.core.database import engine


ESTADOS_CORTE_ORDEN = (
    "CORTE_COMPLETADO",
    "CORTE_COMPLETO",
    "CORTE_PARCIAL",
    "CORTE_CERRADO_DIFERENCIA",
)


def migrar_estados_cierre_orden_trazo() -> None:
    """Amplía el CHECK de estado en SQLite conservando órdenes y referencias."""
    if engine.dialect.name != "sqlite":
        return

    conexion = engine.raw_connection()
    cursor = conexion.cursor()
    foreign_keys_estaban_activos = bool(
        cursor.execute("PRAGMA foreign_keys").fetchone()[0]
    )

    try:
        fila = cursor.execute(
            "SELECT sql FROM sqlite_master "
            "WHERE type = 'table' AND name = 'ordenes_trazo'"
        ).fetchone()
        if fila is None or not fila[0]:
            return

        ddl_original = fila[0]
        ddl_normalizado = ddl_original.upper()
        estados_faltantes = [
            estado
            for estado in ESTADOS_CORTE_ORDEN
            if f"'{estado}'" not in ddl_normalizado
        ]
        if not estados_faltantes:
            return

        patron_check = re.compile(
            r"(CONSTRAINT\s+[\"`\[]?ck_orden_trazo_estado[\"`\]]?\s+)?"
            r"CHECK\s*\(\s*estado\s+IN\s*\(([^)]*)\)\s*\)",
            re.IGNORECASE,
        )
        coincidencia = patron_check.search(ddl_original)
        if coincidencia is None:
            raise RuntimeError(
                "No se encontró el CHECK ck_orden_trazo_estado para migrarlo."
            )

        estados_actuales = coincidencia.group(2).rstrip()
        if estados_actuales.endswith(","):
            estados_actuales = estados_actuales[:-1]
        estados_actualizados = estados_actuales + ", " + ", ".join(
            f"'{estado}'" for estado in estados_faltantes
        )
        check_actualizado = (
            f"{coincidencia.group(1) or ''}"
            f"CHECK (estado IN ({estados_actualizados}))"
        )
        ddl_nueva_tabla = (
            ddl_original[:coincidencia.start()]
            + check_actualizado
            + ddl_original[coincidencia.end():]
        )
        ddl_nueva_tabla = re.sub(
            r"^(CREATE\s+TABLE\s+)(?:IF\s+NOT\s+EXISTS\s+)?"
            r"([\"`\[]?)ordenes_trazo([\"`\]]?)",
            lambda match: (
                match.group(1)
                + "ordenes_trazo_migracion"
            ),
            ddl_nueva_tabla,
            count=1,
            flags=re.IGNORECASE,
        )
        if not re.search(
            r"CREATE\s+TABLE\s+ordenes_trazo_migracion",
            ddl_nueva_tabla,
            re.IGNORECASE,
        ):
            raise RuntimeError(
                "No se pudo preparar la tabla temporal de órdenes de trazo."
            )

        indices = cursor.execute(
            "SELECT sql FROM sqlite_master "
            "WHERE type IN ('index', 'trigger') "
            "AND tbl_name = 'ordenes_trazo' AND sql IS NOT NULL"
        ).fetchall()
        columnas = [
            columna[1]
            for columna in cursor.execute(
                "PRAGMA table_info('ordenes_trazo')"
            ).fetchall()
        ]
        columnas_sql = ", ".join(
            '"' + columna.replace('"', '""') + '"'
            for columna in columnas
        )

        if foreign_keys_estaban_activos:
            cursor.execute("PRAGMA foreign_keys = OFF")
        cursor.execute("BEGIN IMMEDIATE")
        cursor.execute(ddl_nueva_tabla)
        cursor.execute(
            f"INSERT INTO ordenes_trazo_migracion ({columnas_sql}) "
            f"SELECT {columnas_sql} FROM ordenes_trazo"
        )
        cursor.execute("DROP TABLE ordenes_trazo")
        cursor.execute(
            "ALTER TABLE ordenes_trazo_migracion RENAME TO ordenes_trazo"
        )
        for (sentencia,) in indices:
            cursor.execute(sentencia)

        problemas_fk = cursor.execute("PRAGMA foreign_key_check").fetchall()
        if problemas_fk:
            raise RuntimeError(
                "La migración detectó referencias inválidas en órdenes de trazo."
            )
        conexion.commit()
    except Exception:
        conexion.rollback()
        raise
    finally:
        if foreign_keys_estaban_activos:
            cursor.execute("PRAGMA foreign_keys = ON")
        cursor.close()
        conexion.close()
