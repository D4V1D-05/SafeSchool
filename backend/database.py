"""Capa de Infraestructura y Datos (SQLite).

Toda la persistencia vive aquí. Se usa SQLite (módulo estándar de Python) como
única fuente de verdad: no necesita cuentas, claves ni internet, y evita el
problema de tener dos copias de los datos (nube + memoria) que se desincronizan.
"""
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("SAFESCHOOL_DB", BASE_DIR / "safeschool.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS alertas (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    ubicacion     TEXT NOT NULL,
    zona          TEXT NOT NULL DEFAULT '',
    clave_hash    TEXT NOT NULL DEFAULT '',
    descripcion   TEXT NOT NULL DEFAULT '',
    nivel_riesgo  TEXT NOT NULL,
    fecha_hora    TEXT NOT NULL,
    estado        TEXT NOT NULL DEFAULT 'PENDIENTE'
);

CREATE TABLE IF NOT EXISTS denuncias (
    codigo_reporte     TEXT PRIMARY KEY,
    descripcion        TEXT NOT NULL,
    archivos_adjuntos  TEXT NOT NULL DEFAULT '[]',
    nivel_riesgo       TEXT NOT NULL,
    fecha_hora         TEXT NOT NULL,
    estado             TEXT NOT NULL DEFAULT 'RECIBIDA'
);

CREATE TABLE IF NOT EXISTS mensajes_chat (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    sala_id     TEXT NOT NULL,
    remitente   TEXT NOT NULL,
    texto       TEXT NOT NULL,
    hora        TEXT NOT NULL,
    fecha_hora  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mensajes_sala ON mensajes_chat (sala_id, id);

CREATE TABLE IF NOT EXISTS profesores (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    nombre         TEXT NOT NULL,
    password_hash  TEXT NOT NULL,
    creado         TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sesiones (
    token_hash   TEXT PRIMARY KEY,
    profesor_id  INTEGER NOT NULL REFERENCES profesores (id) ON DELETE CASCADE,
    expira       INTEGER NOT NULL
);
"""


def ahora():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@contextmanager
def conexion():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def inicializar():
    with conexion() as con:
        con.execute("PRAGMA journal_mode = WAL")
        con.executescript(SCHEMA)
        # Migración: bases creadas con versiones anteriores no tienen estas columnas.
        columnas = {fila["name"] for fila in con.execute("PRAGMA table_info(alertas)")}
        for columna in ("zona", "clave_hash"):
            if columna not in columnas:
                con.execute(f"ALTER TABLE alertas ADD COLUMN {columna} TEXT NOT NULL DEFAULT ''")


# ---------------------------------------------------------------- ALERTAS
# Columnas que se pueden mostrar. "clave_hash" NUNCA se expone.
_COLS_ALERTA = "id, ubicacion, zona, descripcion, nivel_riesgo, fecha_hora, estado"


def crear_alerta(ubicacion, descripcion, nivel_riesgo, zona="", clave_hash=""):
    with conexion() as con:
        cur = con.execute(
            "INSERT INTO alertas (ubicacion, zona, clave_hash, descripcion, nivel_riesgo, fecha_hora, estado) "
            "VALUES (?, ?, ?, ?, ?, ?, 'PENDIENTE')",
            (ubicacion, zona, clave_hash, descripcion, nivel_riesgo, ahora()),
        )
        fila = con.execute(
            f"SELECT {_COLS_ALERTA} FROM alertas WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
    return dict(fila)


def listar_alertas(limite=200):
    """Pendientes primero; dentro de cada grupo, las más recientes arriba."""
    with conexion() as con:
        filas = con.execute(
            f"SELECT {_COLS_ALERTA} FROM alertas ORDER BY (estado = 'CUMPLIDO'), id DESC LIMIT ?",
            (limite,),
        ).fetchall()
    return [dict(f) for f in filas]


def actualizar_ubicacion_alerta(alerta_id, clave_hash, ubicacion, zona):
    """Solo quien creó la alerta (conoce la clave) puede fijar su ubicación, y solo mientras siga abierta."""
    if not clave_hash:
        return False
    with conexion() as con:
        cur = con.execute(
            "UPDATE alertas SET ubicacion = ?, zona = ? "
            "WHERE id = ? AND clave_hash = ? AND estado != 'CUMPLIDO'",
            (ubicacion, zona, alerta_id, clave_hash),
        )
        return cur.rowcount > 0


def actualizar_estado_alerta(alerta_id, estado):
    with conexion() as con:
        cur = con.execute("UPDATE alertas SET estado = ? WHERE id = ?", (estado, alerta_id))
        return cur.rowcount > 0


# -------------------------------------------------------------- DENUNCIAS
def _denuncia_a_dict(fila):
    datos = dict(fila)
    try:
        datos["archivos_adjuntos"] = json.loads(datos.get("archivos_adjuntos") or "[]")
    except ValueError:
        datos["archivos_adjuntos"] = []
    return datos


def crear_denuncia(codigo, descripcion, archivos, nivel_riesgo):
    """Lanza sqlite3.IntegrityError si el código ya existe (el llamador reintenta)."""
    with conexion() as con:
        con.execute(
            "INSERT INTO denuncias "
            "(codigo_reporte, descripcion, archivos_adjuntos, nivel_riesgo, fecha_hora, estado) "
            "VALUES (?, ?, ?, ?, ?, 'RECIBIDA')",
            (codigo, descripcion, json.dumps(archivos), nivel_riesgo, ahora()),
        )


def obtener_denuncia(codigo):
    with conexion() as con:
        fila = con.execute(
            "SELECT * FROM denuncias WHERE codigo_reporte = ?", (codigo,)
        ).fetchone()
    return _denuncia_a_dict(fila) if fila else None


def listar_denuncias():
    """Casos abiertos primero; luego por riesgo (Alto > Medio > Bajo); luego recientes."""
    with conexion() as con:
        filas = con.execute(
            "SELECT * FROM denuncias ORDER BY (estado = 'CUMPLIDO'), "
            "CASE nivel_riesgo WHEN 'Alto' THEN 1 WHEN 'Medio' THEN 2 ELSE 3 END, "
            "fecha_hora DESC"
        ).fetchall()
    return [_denuncia_a_dict(f) for f in filas]


def actualizar_estado_denuncia(codigo, estado):
    with conexion() as con:
        cur = con.execute(
            "UPDATE denuncias SET estado = ? WHERE codigo_reporte = ?", (estado, codigo)
        )
        return cur.rowcount > 0


# ------------------------------------------------------------------- CHAT
def guardar_mensaje(sala_id, remitente, texto):
    ts = datetime.now()
    with conexion() as con:
        cur = con.execute(
            "INSERT INTO mensajes_chat (sala_id, remitente, texto, hora, fecha_hora) "
            "VALUES (?, ?, ?, ?, ?)",
            (sala_id, remitente, texto, ts.strftime("%H:%M"), ts.strftime("%Y-%m-%d %H:%M:%S")),
        )
        fila = con.execute("SELECT * FROM mensajes_chat WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(fila)


def listar_mensajes(sala_id):
    with conexion() as con:
        filas = con.execute(
            "SELECT id, sala_id, remitente, texto, hora FROM mensajes_chat "
            "WHERE sala_id = ? ORDER BY id",
            (sala_id,),
        ).fetchall()
    return [dict(f) for f in filas]


def listar_salas():
    """Una fila por sala, con su último mensaje; la conversación más reciente primero."""
    with conexion() as con:
        filas = con.execute(
            "SELECT m.sala_id AS sala_id, m.texto AS ultimo_mensaje, "
            "       m.remitente AS ultimo_remitente, s.total AS total_mensajes "
            "FROM mensajes_chat m "
            "JOIN (SELECT sala_id, MAX(id) AS max_id, COUNT(*) AS total "
            "      FROM mensajes_chat GROUP BY sala_id) s ON m.id = s.max_id "
            "ORDER BY m.id DESC"
        ).fetchall()
    return [dict(f) for f in filas]


# ------------------------------------------------------------- PROFESORES
def contar_profesores():
    with conexion() as con:
        return con.execute("SELECT COUNT(*) FROM profesores").fetchone()[0]


def crear_profesor(usuario, nombre, password_hash):
    with conexion() as con:
        con.execute(
            "INSERT INTO profesores (usuario, nombre, password_hash, creado) VALUES (?, ?, ?, ?)",
            (usuario, nombre, password_hash, ahora()),
        )


def obtener_profesor(usuario):
    with conexion() as con:
        fila = con.execute("SELECT * FROM profesores WHERE usuario = ?", (usuario,)).fetchone()
    return dict(fila) if fila else None


def cambiar_password_profesor(usuario, password_hash):
    with conexion() as con:
        cur = con.execute(
            "UPDATE profesores SET password_hash = ? WHERE usuario = ?", (password_hash, usuario)
        )
        if cur.rowcount:
            # Cerrar todas las sesiones abiertas de esa cuenta.
            con.execute(
                "DELETE FROM sesiones WHERE profesor_id = "
                "(SELECT id FROM profesores WHERE usuario = ?)",
                (usuario,),
            )
        return cur.rowcount > 0


# --------------------------------------------------------------- SESIONES
def crear_sesion(token_hash, profesor_id, duracion_seg):
    with conexion() as con:
        con.execute("DELETE FROM sesiones WHERE expira < ?", (int(time.time()),))
        con.execute(
            "INSERT INTO sesiones (token_hash, profesor_id, expira) VALUES (?, ?, ?)",
            (token_hash, profesor_id, int(time.time()) + duracion_seg),
        )


def obtener_sesion(token_hash):
    """Devuelve el profesor dueño de una sesión vigente, o None."""
    with conexion() as con:
        fila = con.execute(
            "SELECT p.id, p.usuario, p.nombre, s.expira FROM sesiones s "
            "JOIN profesores p ON p.id = s.profesor_id "
            "WHERE s.token_hash = ? AND s.expira > ?",
            (token_hash, int(time.time())),
        ).fetchone()
    return dict(fila) if fila else None


def borrar_sesion(token_hash):
    with conexion() as con:
        con.execute("DELETE FROM sesiones WHERE token_hash = ?", (token_hash,))
