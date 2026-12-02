"""Capa de Aplicación (casos de uso): rutas de la API de SafeApp.

Reglas de negocio -> dominio.py | Datos -> database.py | Seguridad -> seguridad.py
"""
import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")  # debe ir antes de importar los módulos que leen el entorno

import joblib  # noqa: E402
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

import database as db  # noqa: E402
import dominio  # noqa: E402
import seguridad  # noqa: E402

UPLOADS_DIR = BASE_DIR / "uploads"
UPLOADS_DIR.mkdir(exist_ok=True)

SESION_SEG = int(float(os.getenv("SAFESCHOOL_SESION_HORAS", "8")) * 3600)
NIVEL_ALERTA_PANICO = "Alto"  # quien pulsa el botón rojo necesita ayuda: siempre prioridad alta
MAX_TEXTO_DENUNCIA = 5000

# --- CARGAR IA ---
try:
    modelo_ia = joblib.load(BASE_DIR / "modelo_riesgo.pkl")
    print("✅ Modelo de IA cargado correctamente")
except Exception as e:  # noqa: BLE001
    modelo_ia = None
    print(f"⚠️ No se pudo cargar el modelo de IA ({e}). Todo se clasificará como riesgo Alto.")

# --- LIMITADORES (anti-abuso) ---
lim_login = seguridad.LimitadorTasa(maximo=5, ventana=300)      # 5 fallos / 5 min por usuario+IP
lim_denuncias = seguridad.LimitadorTasa(maximo=30, ventana=600)  # por IP (un colegio comparte IP)
lim_consultas = seguridad.LimitadorTasa(maximo=60, ventana=60)


def asegurar_profesor_inicial():
    """Si aún no hay ningún profesor, crea el inicial desde las variables de entorno."""
    if db.contar_profesores() > 0:
        return
    usuario = (os.getenv("SAFESCHOOL_ADMIN_USER") or "profesor").strip()
    password = os.getenv("SAFESCHOOL_ADMIN_PASS") or ""
    nombre = (os.getenv("SAFESCHOOL_ADMIN_NOMBRE") or "Profesor").strip()
    por_defecto = not password
    if por_defecto:
        password = "profesor123"
    db.crear_profesor(usuario, nombre, seguridad.hashear_password(password))
    print(f"👤 Profesor inicial creado: usuario «{usuario}»")
    if por_defecto:
        print("⚠️  Se usa la contraseña por defecto «profesor123». Cámbiala: copia .env.example a "
              ".env y define SAFESCHOOL_ADMIN_PASS (antes del primer arranque), o ejecuta "
              "`python crear_profesor.py <usuario>`.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.inicializar()
    asegurar_profesor_inicial()
    yield


app = FastAPI(title="SafeApp API", lifespan=lifespan)
_origenes = [o.strip() for o in os.getenv("SAFESCHOOL_CORS_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origenes,
    allow_credentials=False,  # la sesión viaja en el header Authorization, no en cookies
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")


# ==========================================
# UTILIDADES
# ==========================================
def ip_cliente(request: Request) -> str:
    return request.client.host if request.client else "desconocida"


def limitar(limitador, request: Request, mensaje: str):
    if not limitador.intentar(ip_cliente(request)):
        raise HTTPException(status_code=429, detail=mensaje)


esquema_bearer = HTTPBearer(auto_error=False)


def profesor_opcional(
    cred: Optional[HTTPAuthorizationCredentials] = Depends(esquema_bearer),
):
    """Devuelve el profesor de la sesión, o None si no hay sesión válida."""
    if cred is None or not cred.credentials:
        return None
    return db.obtener_sesion(seguridad.hash_token(cred.credentials))


def profesor_actual(profesor: Optional[dict] = Depends(profesor_opcional)):
    if profesor is None:
        raise HTTPException(
            status_code=401,
            detail="Sesión no válida o expirada. Inicia sesión de nuevo.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return profesor


# ==========================================
# MODELOS
# ==========================================
class LoginIn(BaseModel):
    usuario: str = Field(..., max_length=64)
    password: str = Field(..., max_length=200)


class Alerta(BaseModel):
    zona: str = Field("", max_length=40)          # id de zona del croquis (opcional)
    ubicacion: str = Field("", max_length=200)    # texto libre, solo si no hay zona
    descripcion: str = Field("", max_length=500)


class UbicacionUpdate(BaseModel):
    clave: str = Field(..., max_length=100)
    zona: str = Field(..., max_length=40)


class EstadoUpdate(BaseModel):
    nuevo_estado: str


class MensajeChat(BaseModel):
    sala_id: str
    remitente: str
    texto: str


@app.get("/api/salud")
def salud():
    return {"ok": True, "modelo_ia": modelo_ia is not None}


# ==========================================
# AUTENTICACIÓN (profesores)
# ==========================================
@app.post("/api/auth/login")
def login(datos: LoginIn, request: Request):
    usuario = datos.usuario.strip()
    clave = f"{ip_cliente(request)}|{usuario.lower()}"
    if lim_login.excedido(clave):
        raise HTTPException(
            status_code=429,
            detail="Demasiados intentos fallidos. Espera unos minutos e inténtalo de nuevo.",
        )

    profesor = db.obtener_profesor(usuario) if usuario else None
    guardado = profesor["password_hash"] if profesor else seguridad.HASH_RELLENO
    valido = seguridad.verificar_password(datos.password, guardado)
    if not profesor or not valido:
        lim_login.registrar(clave)
        raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos.")

    lim_login.reiniciar(clave)
    token = seguridad.nuevo_token()
    db.crear_sesion(seguridad.hash_token(token), profesor["id"], SESION_SEG)
    return {
        "token": token,
        "usuario": profesor["usuario"],
        "nombre": profesor["nombre"],
        "expira_en": SESION_SEG,
    }


@app.get("/api/auth/me")
def quien_soy(profesor: dict = Depends(profesor_actual)):
    return {"usuario": profesor["usuario"], "nombre": profesor["nombre"]}


@app.post("/api/auth/logout")
def logout(cred: Optional[HTTPAuthorizationCredentials] = Depends(esquema_bearer)):
    if cred is not None and cred.credentials:
        db.borrar_sesion(seguridad.hash_token(cred.credentials))
    return {"mensaje": "Sesión cerrada"}


# ==========================================
# RUTAS DE ALERTAS (botón de pánico)
# ==========================================
@app.post("/api/alertas", status_code=201)
def crear_alerta(alerta: Alerta):
    # La zona nunca bloquea la alerta: si falta o es inválida, se envía igual sin ubicación.
    zona_id, nombre_zona = dominio.resolver_zona(alerta.zona)
    ubicacion = nombre_zona or alerta.ubicacion.strip() or "Ubicación no indicada"
    # "clave": secreto que solo recibe quien envía la alerta; permite indicar la zona DESPUÉS
    # de pulsar el botón sin que otra persona pueda modificar alertas ajenas.
    clave = seguridad.nuevo_token()
    nueva = db.crear_alerta(
        ubicacion, alerta.descripcion.strip(), NIVEL_ALERTA_PANICO, zona_id, seguridad.hash_token(clave)
    )
    return {"mensaje": "Alerta enviada", "data": nueva, "clave": clave}


@app.put("/api/alertas/{alerta_id}/ubicacion")
def actualizar_ubicacion_alerta(alerta_id: int, datos: UbicacionUpdate):
    zona_id, nombre_zona = dominio.resolver_zona(datos.zona)
    if not zona_id:
        raise HTTPException(status_code=400, detail="Zona no válida.")
    if not db.actualizar_ubicacion_alerta(alerta_id, seguridad.hash_token(datos.clave), nombre_zona, zona_id):
        raise HTTPException(status_code=404, detail="No se pudo actualizar la ubicación de esta alerta.")
    return {"mensaje": "Ubicación actualizada", "zona": zona_id, "ubicacion": nombre_zona}


@app.get("/api/alertas", dependencies=[Depends(profesor_actual)])
def obtener_alertas():
    return db.listar_alertas()


@app.put("/api/alertas/{alerta_id}/estado", dependencies=[Depends(profesor_actual)])
def actualizar_estado_alerta(alerta_id: int, datos: EstadoUpdate):
    estado = dominio.normalizar_estado(datos.nuevo_estado, dominio.ESTADOS_ALERTA)
    if estado is None:
        raise HTTPException(status_code=400, detail="Estado no válido.")
    if not db.actualizar_estado_alerta(alerta_id, estado):
        raise HTTPException(status_code=404, detail="Alerta no encontrada.")
    return {"mensaje": "Estado actualizado", "estado": estado}


# ==========================================
# RUTAS DE DENUNCIAS
# ==========================================
def _borrar_archivos(nombres):
    for nombre in nombres:
        try:
            (UPLOADS_DIR / nombre).unlink(missing_ok=True)
        except OSError:
            pass


@app.post("/api/denuncias", status_code=201)
def crear_denuncia(
    request: Request,
    descripcion: str = Form(...),
    archivos: Optional[List[UploadFile]] = File(default=None),
):
    limitar(lim_denuncias, request, "Se enviaron muchas denuncias desde este dispositivo. Intenta más tarde.")

    texto = descripcion.strip()
    if not texto:
        raise HTTPException(status_code=400, detail="Escribe los detalles de la denuncia.")
    if len(texto) > MAX_TEXTO_DENUNCIA:
        raise HTTPException(
            status_code=400,
            detail=f"La descripción es demasiado larga (máximo {MAX_TEXTO_DENUNCIA} caracteres).",
        )

    subidos = [a for a in (archivos or []) if a.filename]
    if len(subidos) > dominio.MAX_ARCHIVOS:
        raise HTTPException(status_code=400, detail=f"Máximo {dominio.MAX_ARCHIVOS} archivos por denuncia.")

    # 1) Validar TODOS los archivos antes de guardar nada.
    preparados = []
    for archivo in subidos:
        datos = archivo.file.read(dominio.MAX_BYTES_ARCHIVO + 1)
        try:
            preparados.append(dominio.validar_y_preparar_archivo(archivo.filename, datos))
        except dominio.ArchivoInvalido as e:
            raise HTTPException(status_code=400, detail=str(e))

    nivel = dominio.evaluar_riesgo(texto, modelo_ia)

    # 2) Guardar archivos y registrar la denuncia (con código único).
    nombres = []
    codigo = None
    try:
        for nombre, contenido in preparados:
            (UPLOADS_DIR / nombre).write_bytes(contenido)
            nombres.append(nombre)
        for _ in range(10):
            candidato = dominio.generar_codigo()
            try:
                db.crear_denuncia(candidato, texto, nombres, nivel)
                codigo = candidato
                break
            except sqlite3.IntegrityError:
                continue  # código repetido: probar otro
    except Exception:
        _borrar_archivos(nombres)
        raise
    if codigo is None:
        _borrar_archivos(nombres)
        raise HTTPException(status_code=500, detail="No se pudo generar un código. Intenta de nuevo.")

    return {"mensaje": "Denuncia registrada", "codigo": codigo}


@app.get("/api/denuncias", dependencies=[Depends(profesor_actual)])
def obtener_todas_denuncias():
    return db.listar_denuncias()


@app.get("/api/denuncias/{codigo}")
def consultar_denuncia(codigo: str, request: Request):
    """Seguimiento para el alumno: solo expone código, fecha y estado (nunca el contenido)."""
    limitar(lim_consultas, request, "Demasiadas consultas seguidas. Espera un momento.")
    denuncia = db.obtener_denuncia(dominio.normalizar_codigo(codigo))
    if denuncia is None:
        raise HTTPException(status_code=404, detail="Código no encontrado. Verifica que esté bien escrito.")
    return {
        "codigo_reporte": denuncia["codigo_reporte"],
        "fecha_hora": denuncia["fecha_hora"],
        "estado": denuncia["estado"],
    }


@app.put("/api/denuncias/{codigo}/estado", dependencies=[Depends(profesor_actual)])
def actualizar_estado(codigo: str, datos: EstadoUpdate):
    estado = dominio.normalizar_estado(datos.nuevo_estado, dominio.ESTADOS_DENUNCIA)
    if estado is None:
        raise HTTPException(status_code=400, detail="Estado no válido.")
    if not db.actualizar_estado_denuncia(dominio.normalizar_codigo(codigo), estado):
        raise HTTPException(status_code=404, detail="Denuncia no encontrada.")
    return {"mensaje": "Estado actualizado", "estado": estado}


# ==========================================
# RUTAS DEL CHAT (salas por alumno)
# ==========================================
@app.post("/api/chat", status_code=201)
def enviar_mensaje(mensaje: MensajeChat, profesor: Optional[dict] = Depends(profesor_opcional)):
    remitente = mensaje.remitente.strip().lower()
    if remitente not in dominio.REMITENTES:
        raise HTTPException(status_code=400, detail="Remitente no válido.")
    if not dominio.sala_valida(mensaje.sala_id):
        raise HTTPException(status_code=400, detail="Sala de chat no válida.")
    texto = mensaje.texto.strip()
    if not texto:
        raise HTTPException(status_code=400, detail="El mensaje no puede estar vacío.")
    if len(texto) > dominio.MAX_TEXTO_CHAT:
        raise HTTPException(
            status_code=400,
            detail=f"El mensaje es demasiado largo (máximo {dominio.MAX_TEXTO_CHAT} caracteres).",
        )
    if remitente == "profesor" and profesor is None:
        raise HTTPException(
            status_code=401,
            detail="Solo un profesor con sesión iniciada puede responder.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    guardado = db.guardar_mensaje(mensaje.sala_id, remitente, texto)
    return {"mensaje": "Enviado", "data": guardado}


@app.get("/api/chat/salas/activas", dependencies=[Depends(profesor_actual)])
def obtener_salas_activas():
    return db.listar_salas()


@app.get("/api/chat/{sala_id}")
def obtener_mensajes_sala(sala_id: str):
    if not dominio.sala_valida(sala_id):
        raise HTTPException(status_code=400, detail="Sala de chat no válida.")
    return db.listar_mensajes(sala_id)
