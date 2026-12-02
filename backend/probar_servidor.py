"""Prueba de punta a punta del backend YA ENCENDIDO (no requiere instalar nada extra).

1) En una terminal:  python -m uvicorn main:app --reload
2) En otra terminal: python probar_servidor.py [usuario] [contraseña] [url]
   (por defecto: profesor / profesor123 / http://127.0.0.1:8000)

Deja todo marcado como [PRUEBA] y resuelto (CUMPLIDO) al terminar.
"""
import io
import json
import sys
import urllib.error
import urllib.request
import uuid

USUARIO = sys.argv[1] if len(sys.argv) > 1 else "profesor"
PASSWORD = sys.argv[2] if len(sys.argv) > 2 else "profesor123"
URL = (sys.argv[3] if len(sys.argv) > 3 else "http://127.0.0.1:8000").rstrip("/")

correctas, fallidas = 0, 0


def multipart(campos, archivos=()):
    borde = "----safeschool" + uuid.uuid4().hex
    partes = []
    for k, v in campos.items():
        partes.append(f'--{borde}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8"))
    for campo, nombre, tipo, datos in archivos:
        cab = (f'--{borde}\r\nContent-Disposition: form-data; name="{campo}"; filename="{nombre}"\r\n'
               f"Content-Type: {tipo}\r\n\r\n")
        partes.append(cab.encode("utf-8") + datos + b"\r\n")
    partes.append(f"--{borde}--\r\n".encode())
    return b"".join(partes), f"multipart/form-data; boundary={borde}"


def pedir(metodo, ruta, cuerpo=None, token=None, crudo=None):
    """Devuelve (status, json). status 0 = no hay conexión."""
    cabeceras = {}
    datos = None
    if crudo is not None:
        datos, cabeceras["Content-Type"] = crudo
    elif cuerpo is not None:
        datos = json.dumps(cuerpo).encode("utf-8")
        cabeceras["Content-Type"] = "application/json"
    if token:
        cabeceras["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(URL + ruta, data=datos, headers=cabeceras, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            texto = r.read().decode("utf-8")
            return r.status, (json.loads(texto) if texto else None)
    except urllib.error.HTTPError as e:
        texto = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(texto)
        except ValueError:
            return e.code, {"detail": texto[:200]}
    except (urllib.error.URLError, OSError) as e:
        return 0, {"detail": str(e)}


def comprobar(nombre, condicion, detalle=""):
    global correctas, fallidas
    if condicion:
        correctas += 1
        print(f"  ✅ {nombre}")
    else:
        fallidas += 1
        print(f"  ❌ {nombre}  {detalle}")
    return condicion


def png_minimo():
    try:
        from PIL import Image
        b = io.BytesIO()
        Image.new("RGB", (8, 8), (255, 0, 0)).save(b, "PNG")
        return b.getvalue()
    except ImportError:
        return None


def main():
    print(f"Probando {URL}\n")
    st, d = pedir("GET", "/api/salud")
    if not comprobar("El servidor responde", st == 200, f"(estado {st}: {d})"):
        print("\n⛔ El backend no está encendido o la URL es incorrecta. Arráncalo con:\n"
              "   cd backend && python -m uvicorn main:app --reload")
        sys.exit(1)
    comprobar("Modelo de IA cargado", bool(d.get("modelo_ia")), "(se clasificará todo como riesgo Alto)")

    print("\nLogin de profesor")
    st, _ = pedir("POST", "/api/auth/login", {"usuario": USUARIO, "password": PASSWORD + "-incorrecta"})
    comprobar("Contraseña incorrecta es rechazada (401)", st == 401, f"(estado {st})")
    st, d = pedir("POST", "/api/auth/login", {"usuario": USUARIO, "password": PASSWORD})
    if not comprobar("Login correcto entrega token", st == 200 and d and d.get("token"),
                     f"(estado {st}: {d}) — ¿usuario/contraseña distintos? Pásalos como argumentos"):
        sys.exit(1)
    token = d["token"]
    st, _ = pedir("GET", "/api/alertas")
    comprobar("Sin sesión NO se ven las alertas (401)", st == 401, f"(estado {st})")

    print("\nBotón rojo (alerta) y mapa")
    st, d = pedir("POST", "/api/alertas", {"zona": "clase-3", "descripcion": "[PRUEBA] humo en el aula"})
    alerta_ok = comprobar("El alumno envía una alerta desde «Clase 3»", st == 201 and bool(d) and bool(d["data"]["id"]), f"(estado {st}: {d})")
    id_alerta = d["data"]["id"] if alerta_ok else None
    clave = d.get("clave") if alerta_ok else None
    if alerta_ok:
        comprobar("El servidor guarda la zona y su nombre oficial", d["data"]["zona"] == "clase-3" and d["data"]["ubicacion"] == "Clase 3", f"({d['data']})")
        comprobar("La alerta devuelve una clave secreta (no se muestra a los profesores)", bool(clave) and "clave" not in d["data"])
    st, d = pedir("POST", "/api/alertas", {"zona": "zona-inventada"})
    comprobar("Una zona inválida NO bloquea la emergencia", st == 201 and d["data"]["zona"] == "", f"(estado {st}: {d})")
    id_sin_zona = d["data"]["id"] if st == 201 else None
    clave_sin_zona = d.get("clave") if st == 201 else None
    st, d = pedir("GET", "/api/alertas", token=token)
    comprobar("El profesor la ve con su zona para ubicarla en el mapa",
              st == 200 and any(a["id"] == id_alerta and a["zona"] == "clase-3" for a in d), f"(estado {st})")
    if id_sin_zona:
        st, _ = pedir("PUT", f"/api/alertas/{id_sin_zona}/ubicacion", {"clave": "clave-equivocada", "zona": "patio"})
        comprobar("Nadie puede mover una alerta ajena (clave incorrecta -> 404)", st == 404, f"(estado {st})")
        st, d = pedir("PUT", f"/api/alertas/{id_sin_zona}/ubicacion", {"clave": clave_sin_zona, "zona": "patio"})
        comprobar("El alumno puede indicar su zona DESPUÉS de pulsar el botón", st == 200 and d["zona"] == "patio", f"(estado {st}: {d})")
    for ident in (id_alerta, id_sin_zona):
        if ident:
            st, _ = pedir("PUT", f"/api/alertas/{ident}/estado", {"nuevo_estado": "CUMPLIDO"}, token)
    comprobar("El profesor puede resolver las alertas de prueba", st == 200, f"(estado {st})")

    print("\nDenuncia y seguimiento")
    cuerpo = multipart({"descripcion": "[PRUEBA] Me amenazan en el patio"})
    st, d = pedir("POST", "/api/denuncias", crudo=cuerpo)
    ok = comprobar("Denuncia sin archivos", st == 201 and d and d.get("codigo", "").startswith("SCH-"),
                   f"(estado {st}: {d})  ← si dice 'python-multipart', instala: pip install -r requirements.txt")
    codigo = d.get("codigo") if ok else None
    png = png_minimo()
    if png:
        cuerpo = multipart({"descripcion": "[PRUEBA] con foto"}, [("archivos", "foto.png", "image/png", png)])
        st, d2 = pedir("POST", "/api/denuncias", crudo=cuerpo)
        comprobar("Denuncia con foto", st == 201, f"(estado {st}: {d2})")
        if st == 201:
            pedir("PUT", f"/api/denuncias/{d2['codigo']}/estado", {"nuevo_estado": "CUMPLIDO"}, token)
    cuerpo = multipart({"descripcion": "[PRUEBA] archivo malo"}, [("archivos", "virus.exe", "application/octet-stream", b"MZ....")])
    st, _ = pedir("POST", "/api/denuncias", crudo=cuerpo)
    comprobar("Un .exe es bloqueado (400)", st == 400, f"(estado {st})")
    st, _ = pedir("POST", "/api/denuncias", crudo=multipart({"descripcion": "   "}))
    comprobar("Texto vacío es bloqueado (400)", st == 400, f"(estado {st})")
    if codigo:
        st, d = pedir("GET", f"/api/denuncias/{codigo}")
        comprobar("El alumno consulta su código", st == 200 and d["estado"] == "RECIBIDA", f"(estado {st}: {d})")
        comprobar("El seguimiento NO muestra el contenido", st == 200 and "descripcion" not in d)
        st, _ = pedir("PUT", f"/api/denuncias/{codigo}/estado", {"nuevo_estado": "EN ATENCIÓN"}, token)
        comprobar("El profesor la pasa a EN ATENCIÓN", st == 200, f"(estado {st})")
        st, d = pedir("GET", f"/api/denuncias/{codigo}")
        comprobar("El alumno ve el nuevo estado", st == 200 and d["estado"] == "EN ATENCIÓN", f"({d})")
        pedir("PUT", f"/api/denuncias/{codigo}/estado", {"nuevo_estado": "CUMPLIDO"}, token)
    st, _ = pedir("GET", "/api/denuncias/SCH-XXXXX")
    comprobar("Código inexistente da 404", st == 404, f"(estado {st})")

    print("\nChat")
    sala = "ALU-PRUEBA" + uuid.uuid4().hex[:2].upper()
    st, _ = pedir("POST", "/api/chat", {"sala_id": sala, "remitente": "alumno", "texto": "[PRUEBA] hola"})
    comprobar("El alumno envía un mensaje", st == 201, f"(estado {st})")
    st, _ = pedir("POST", "/api/chat", {"sala_id": sala, "remitente": "profesor", "texto": "intruso"})
    comprobar("Nadie puede hacerse pasar por profesor (401)", st == 401, f"(estado {st})")
    st, _ = pedir("POST", "/api/chat", {"sala_id": sala, "remitente": "profesor", "texto": "[PRUEBA] te escucho"}, token)
    comprobar("El profesor responde", st == 201, f"(estado {st})")
    st, d = pedir("GET", f"/api/chat/{sala}")
    comprobar("El alumno ve ambos mensajes en orden",
              st == 200 and [m["remitente"] for m in d] == ["alumno", "profesor"], f"(estado {st}: {d})")
    st, d = pedir("GET", "/api/chat/salas/activas", token=token)
    comprobar("El profesor ve la sala en su bandeja", st == 200 and any(s["sala_id"] == sala for s in d), f"(estado {st})")

    print(f"\n{'🎉' if not fallidas else '⚠️'} {correctas} correctas, {fallidas} fallidas")
    sys.exit(1 if fallidas else 0)


if __name__ == "__main__":
    main()
