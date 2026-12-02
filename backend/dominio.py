"""Capa de Dominio: reglas de negocio de SafeApp (sin FastAPI ni base de datos)."""
import io
import re
import secrets
import unicodedata
import uuid
import warnings
from pathlib import Path

from PIL import Image, ImageOps

BASE_DIR = Path(__file__).resolve().parent

# ------------------------------------------------------------------ ESTADOS
ESTADOS_ALERTA = ("PENDIENTE", "EN ATENCIÓN", "CUMPLIDO")
ESTADOS_DENUNCIA = ("RECIBIDA", "EN ATENCIÓN", "CUMPLIDO")


def _sin_tildes(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )


def normalizar_estado(valor, validos):
    """'en atencion' -> 'EN ATENCIÓN'. Devuelve None si no es un estado válido."""
    if not isinstance(valor, str):
        return None
    buscado = _sin_tildes(valor.strip()).upper()
    for estado in validos:
        if _sin_tildes(estado) == buscado:
            return estado
    return None


# -------------------------------------------------------------------- ZONAS
# Zonas del croquis del colegio. Deben coincidir con frontend/src/zonas.js
# (una prueba automática lo verifica).
ZONAS = {
    "campo-futbol": "Campo de fútbol",
    "gimnasio": "Gimnasio",
    "baloncesto": "Cancha de baloncesto",
    "patio": "Patio",
    "entrada": "Entrada principal",
    "porteria": "Portería",
    "aseos-norte": "Aseos (junto a portería)",
    "pasillo": "Pasillo principal",
    "clase-1": "Clase 1",
    "clase-2": "Clase 2",
    "clase-3": "Clase 3",
    "clase-4": "Clase 4",
    "clase-5": "Clase 5",
    "comedor": "Comedor",
    "direccion": "Dirección",
    "aseos-sur": "Aseos (junto a dirección)",
}


def resolver_zona(zona_id):
    """('clase-3') -> ('clase-3', 'Clase 3'). Si no es una zona válida -> ('', None).

    Una zona inválida NO se rechaza: en una emergencia la alerta se envía igual.
    """
    zona_id = (zona_id or "").strip().lower()
    if zona_id in ZONAS:
        return zona_id, ZONAS[zona_id]
    return "", None


# ------------------------------------------------------------------- RIESGO
ORDEN_RIESGO = {"Bajo": 0, "Medio": 1, "Alto": 2}

# Señales de peligro grave. Si aparecen, el riesgo es Alto aunque el modelo
# diga otra cosa (el modelo es pequeño y puede equivocarse hacia abajo).
_PATRONES_CRITICOS = [
    r"\bcuchill\w*", r"\bnavaj\w*", r"\bpistol\w*", r"\brevolver\w*",
    r"\barma(s|do|da|dos|das)?\b", r"\bsangr\w*", r"\bgolpe\w*",
    r"\bpeg(an|ando|aron|ar|arme|arle|arles|ue|uen)\b", r"\bme peg(a|o)\b", r"\bpatad\w*",
    r"\bpunet\w*", r"\bamenaz\w*",
    r"\bmat(ar|aron|are|ara|an|en|arme|arlo|arla|arnos)\b",
    r"\bsuicid\w*", r"\bquitarme la vida\b", r"\bquiero morir\w*", r"\bhacer(me|le|les|te|nos)? dano\b",
    r"\bme (hace|hacen|hizo|hicieron) dano\b",
    r"\babus(o|a|an|aron|ar|ado|ada)\b", r"\bviol(ar|aron|acion|an|o)\b",
    r"\bsecuestr\w*", r"\bahorc\w*",
]
_REGEX_CRITICO = re.compile("|".join(_PATRONES_CRITICOS))


def tiene_senal_critica(texto: str) -> bool:
    return bool(_REGEX_CRITICO.search(_sin_tildes(texto or "").lower()))


def evaluar_riesgo(texto, modelo):
    """Clasifica un texto como 'Alto', 'Medio' o 'Bajo'.

    - Sin texto o sin modelo disponible -> 'Alto' (ante la duda, se prioriza).
    - Palabras de peligro grave -> 'Alto', aunque el modelo diga otra cosa.
    """
    if not texto or not texto.strip() or modelo is None:
        return "Alto"
    try:
        nivel = str(modelo.predict([texto])[0])
    except Exception:
        return "Alto"
    if nivel not in ORDEN_RIESGO:
        return "Alto"
    if tiene_senal_critica(texto):
        return "Alto"
    return nivel


# ------------------------------------------------------------------ CÓDIGOS
# Sin 0/O ni 1/I para que el alumno no se confunda al copiarlo.
_ALFABETO_CODIGO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generar_codigo() -> str:
    return "SCH-" + "".join(secrets.choice(_ALFABETO_CODIGO) for _ in range(5))


def normalizar_codigo(codigo: str) -> str:
    return (codigo or "").strip().upper()


# --------------------------------------------------------------------- CHAT
REGEX_SALA = re.compile(r"^ALU-[A-Z0-9]{5,12}$")
REMITENTES = ("alumno", "profesor")
MAX_TEXTO_CHAT = 1000


def sala_valida(sala_id: str) -> bool:
    return bool(REGEX_SALA.match(sala_id or ""))


# ------------------------------------------------------------------ ARCHIVOS
MAX_ARCHIVOS = 5
MAX_BYTES_ARCHIVO = 25 * 1024 * 1024  # 25 MB
EXT_VIDEO = (".mp4", ".webm", ".mov")
_EXT_POR_FORMATO = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "GIF": ".gif"}


class ArchivoInvalido(ValueError):
    """El archivo no está permitido; el mensaje se muestra al usuario."""


def _es_video_valido(datos: bytes, ext: str) -> bool:
    if ext in (".mp4", ".mov"):
        return datos[4:8] == b"ftyp"
    if ext == ".webm":
        return datos[:4] == b"\x1a\x45\xdf\xa3"
    return False


def _procesar_imagen(datos: bytes):
    """Valida que sea una imagen real y la re-guarda SIN metadatos (EXIF/GPS)."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(io.BytesIO(datos))
            formato = img.format
            if formato not in _EXT_POR_FORMATO:
                raise ArchivoInvalido("Formato de imagen no permitido. Usa JPG, PNG, WEBP o GIF.")
            # GIF y WEBP animados se conservan tal cual (no tienen EXIF útil).
            if formato == "GIF" or getattr(img, "is_animated", False):
                img.verify()
                return datos, _EXT_POR_FORMATO[formato]
            img = ImageOps.exif_transpose(img)  # respeta la rotación antes de borrar EXIF
            if formato == "JPEG" and img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            salida = io.BytesIO()
            opciones = {"quality": 90} if formato in ("JPEG", "WEBP") else {}
            img.save(salida, format=formato, **opciones)  # sin exif= => no se copian metadatos
            return salida.getvalue(), _EXT_POR_FORMATO[formato]
    except ArchivoInvalido:
        raise
    except Exception:
        raise ArchivoInvalido("Una de las imágenes está dañada o no es una imagen válida.")


def validar_y_preparar_archivo(nombre_original: str, datos: bytes):
    """Devuelve (nombre_guardado, bytes_a_guardar) o lanza ArchivoInvalido.

    El nombre guardado es aleatorio: no revela el nombre original del alumno
    y no se puede adivinar la URL de la evidencia.
    """
    ext = Path(nombre_original or "").suffix.lower()
    if len(datos) == 0:
        raise ArchivoInvalido(f"El archivo «{nombre_original}» está vacío.")
    if len(datos) > MAX_BYTES_ARCHIVO:
        raise ArchivoInvalido(
            f"El archivo «{nombre_original}» supera el máximo de {MAX_BYTES_ARCHIVO // (1024 * 1024)} MB."
        )
    if ext in EXT_VIDEO:
        if not _es_video_valido(datos, ext):
            raise ArchivoInvalido(f"El archivo «{nombre_original}» no es un video válido.")
        return f"{uuid.uuid4().hex}{ext}", datos
    if ext in (".jpg", ".jpeg", ".png", ".gif", ".webp"):
        limpios, ext_real = _procesar_imagen(datos)
        return f"{uuid.uuid4().hex}{ext_real}", limpios
    raise ArchivoInvalido(
        f"Tipo de archivo no permitido («{nombre_original}»). Solo fotos (JPG, PNG, WEBP, GIF) o videos (MP4, WEBM, MOV)."
    )
