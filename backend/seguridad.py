"""Seguridad: contraseñas, tokens de sesión y limitador de intentos.

Solo usa la librería estándar de Python (sin dependencias nuevas).
"""
import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque

ITERACIONES = 200_000


def hashear_password(password: str) -> str:
    sal = secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), sal, ITERACIONES)
    return f"pbkdf2_sha256${ITERACIONES}${sal.hex()}${h.hex()}"


def verificar_password(password: str, guardado: str) -> bool:
    try:
        algoritmo, iteraciones, sal_hex, hash_hex = guardado.split("$")
        if algoritmo != "pbkdf2_sha256":
            return False
        h = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(sal_hex), int(iteraciones)
        )
        return hmac.compare_digest(h.hex(), hash_hex)
    except (ValueError, AttributeError):
        return False


# Hash de relleno: se verifica contra él cuando el usuario no existe, para que
# "usuario inexistente" y "contraseña incorrecta" tarden lo mismo.
HASH_RELLENO = hashear_password(secrets.token_hex(8))


def nuevo_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """En la base de datos solo se guarda el hash del token, nunca el token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class LimitadorTasa:
    """Permite como máximo `maximo` eventos por clave dentro de `ventana` segundos."""

    def __init__(self, maximo: int, ventana: float):
        self.maximo = maximo
        self.ventana = ventana
        self._eventos = defaultdict(deque)
        self._lock = threading.Lock()

    def _purgar(self, clave, ahora):
        cola = self._eventos[clave]
        while cola and ahora - cola[0] > self.ventana:
            cola.popleft()
        if not cola:
            self._eventos.pop(clave, None)

    def excedido(self, clave) -> bool:
        with self._lock:
            self._purgar(clave, time.monotonic())
            return len(self._eventos.get(clave, ())) >= self.maximo

    def registrar(self, clave):
        with self._lock:
            self._eventos[clave].append(time.monotonic())

    def intentar(self, clave) -> bool:
        """Registra el evento y devuelve True; devuelve False si ya se alcanzó el límite."""
        with self._lock:
            ahora = time.monotonic()
            self._purgar(clave, ahora)
            if len(self._eventos.get(clave, ())) >= self.maximo:
                return False
            self._eventos[clave].append(ahora)
            return True

    def reiniciar(self, clave):
        with self._lock:
            self._eventos.pop(clave, None)
