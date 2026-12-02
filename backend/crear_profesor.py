"""Crea un profesor nuevo o cambia la contraseña de uno existente.

Uso:   python crear_profesor.py <usuario> ["Nombre para mostrar"]
"""
import getpass
import sys

import database as db
import seguridad


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    usuario = sys.argv[1].strip()
    nombre = sys.argv[2].strip() if len(sys.argv) > 2 else usuario

    password = getpass.getpass("Contraseña (mínimo 8 caracteres): ")
    if len(password) < 8:
        print("❌ La contraseña debe tener al menos 8 caracteres.")
        sys.exit(1)
    if password != getpass.getpass("Repite la contraseña: "):
        print("❌ Las contraseñas no coinciden.")
        sys.exit(1)

    db.inicializar()
    hash_pw = seguridad.hashear_password(password)
    if db.obtener_profesor(usuario):
        db.cambiar_password_profesor(usuario, hash_pw)
        print(f"✅ Contraseña de «{usuario}» actualizada (sus sesiones abiertas se cerraron).")
    else:
        db.crear_profesor(usuario, nombre, hash_pw)
        print(f"✅ Profesor «{usuario}» creado.")


if __name__ == "__main__":
    main()
