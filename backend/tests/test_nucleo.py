"""Pruebas del núcleo (dominio, seguridad y base de datos). No necesitan FastAPI.

Ejecutar desde la carpeta backend:   python -m unittest discover -s tests -v
"""
import io
import os
import sqlite3
import sys
import tempfile
import time
import unittest
import warnings
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
_TMP = tempfile.mkdtemp()
os.environ["SAFESCHOOL_DB"] = os.path.join(_TMP, "test.db")

from PIL import Image  # noqa: E402

import database as db  # noqa: E402
import dominio  # noqa: E402
import seguridad  # noqa: E402


def _cargar_modelo():
    try:
        import joblib
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return joblib.load(BACKEND / "modelo_riesgo.pkl")
    except Exception:
        return None


class TestZonas(unittest.TestCase):
    def test_resolver_zona(self):
        self.assertEqual(dominio.resolver_zona("clase-3"), ("clase-3", "Clase 3"))
        self.assertEqual(dominio.resolver_zona("  GIMNASIO "), ("gimnasio", "Gimnasio"))
        for invalida in ["", None, "clase-99", "../etc", "<script>", "x" * 500]:
            self.assertEqual(dominio.resolver_zona(invalida), ("", None), invalida)

    def test_zonas_del_frontend_coinciden_con_el_backend(self):
        js = (BACKEND.parent / "frontend" / "src" / "zonas.js").read_text(encoding="utf-8")
        import re
        pares = re.findall(r"id: '([a-z0-9-]+)', nombre: '([^']+)'", js)
        pares += re.findall(r"id: '([a-z0-9-]+)',\s*nombre: '([^']+)'", js)
        del_front = dict(pares)
        self.assertEqual(del_front, dominio.ZONAS)


class TestEstadosYCodigos(unittest.TestCase):
    def test_normalizar_estado(self):
        self.assertEqual(dominio.normalizar_estado("en atencion", dominio.ESTADOS_DENUNCIA), "EN ATENCIÓN")
        self.assertEqual(dominio.normalizar_estado(" cumplido ", dominio.ESTADOS_ALERTA), "CUMPLIDO")
        self.assertIsNone(dominio.normalizar_estado("HACKEADO", dominio.ESTADOS_ALERTA))
        self.assertIsNone(dominio.normalizar_estado(None, dominio.ESTADOS_ALERTA))
        # RECIBIDA solo existe para denuncias; PENDIENTE solo para alertas
        self.assertIsNone(dominio.normalizar_estado("RECIBIDA", dominio.ESTADOS_ALERTA))
        self.assertIsNone(dominio.normalizar_estado("PENDIENTE", dominio.ESTADOS_DENUNCIA))

    def test_codigo(self):
        for _ in range(200):
            c = dominio.generar_codigo()
            self.assertRegex(c, r"^SCH-[A-HJ-NP-Z2-9]{5}$")
        self.assertEqual(dominio.normalizar_codigo("  sch-ab2cd "), "SCH-AB2CD")

    def test_sala(self):
        self.assertTrue(dominio.sala_valida("ALU-K3J9Q"))
        self.assertTrue(dominio.sala_valida("ALU-K3J9Q7XZ"))
        for mala in ["", "alu-k3j9q", "ALU-", "ALU-../../x", "ADMIN-12345", "ALU-12", None]:
            self.assertFalse(dominio.sala_valida(mala), mala)


class TestRiesgo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modelo = _cargar_modelo()

    def test_sin_texto_o_sin_modelo_es_alto(self):
        self.assertEqual(dominio.evaluar_riesgo("", self.modelo), "Alto")
        self.assertEqual(dominio.evaluar_riesgo("   ", self.modelo), "Alto")
        self.assertEqual(dominio.evaluar_riesgo("hola", None), "Alto")

    def test_modelo_que_falla_es_alto(self):
        class Roto:
            def predict(self, _):
                raise RuntimeError("boom")
        self.assertEqual(dominio.evaluar_riesgo("algo", Roto()), "Alto")

    def test_senales_criticas_suben_a_alto(self):
        class SiempreBajo:
            def predict(self, _):
                return ["Bajo"]
        for frase in ["Alguien me amenaza en el patio", "Tiene un cuchillo", "Me están pegando en el baño",
                      "me quiero morir", "lo van a matar", "Hubo un abuso", "me dieron una patada",
                      "me dio un puñetazo", "me quiere hacer daño"]:
            self.assertTrue(dominio.tiene_senal_critica(frase), frase)
            self.assertEqual(dominio.evaluar_riesgo(frase, SiempreBajo()), "Alto", frase)

    def test_no_hay_falsos_positivos_obvios(self):
        for frase in ["Voy a la farmacia", "Se me rompió el armario", "Hoy hay examen de matemáticas",
                      "El profesor pega los carteles", "Me gusta la pegatina nueva"]:
            self.assertFalse(dominio.tiene_senal_critica(frase), frase)

    def test_texto_normal_respeta_al_modelo(self):
        class SiempreBajo:
            def predict(self, _):
                return ["Bajo"]
        self.assertEqual(dominio.evaluar_riesgo("me quitaron mi lápiz", SiempreBajo()), "Bajo")

    @unittest.skipIf(_cargar_modelo() is None, "modelo_riesgo.pkl no se pudo cargar")
    def test_modelo_real_devuelve_nivel_valido(self):
        self.assertIn(dominio.evaluar_riesgo("me insultan por redes", self.modelo), dominio.ORDEN_RIESGO)
        self.assertEqual(dominio.evaluar_riesgo("me están pegando en el baño", self.modelo), "Alto")


def _imagen_con_exif(formato="JPEG", rotada=False):
    img = Image.new("RGB", (40, 20), (200, 10, 10))
    exif = Image.Exif()
    exif[0x010F] = "CamaraSecreta"          # Make
    exif[0x013B] = "NombreDelAutor"         # Artist
    if rotada:
        exif[0x0112] = 6                    # Orientation: rotar 90°
    gps = exif.get_ifd(0x8825)
    gps[1] = "S"; gps[2] = (12.0, 3.0, 0.0)
    salida = io.BytesIO()
    img.save(salida, format=formato, exif=exif)
    return salida.getvalue()


class TestArchivos(unittest.TestCase):
    def test_jpeg_pierde_exif_y_gps(self):
        original = _imagen_con_exif()
        self.assertIn(b"NombreDelAutor", original)  # el original SÍ trae metadatos
        nombre, limpio = dominio.validar_y_preparar_archivo("foto.JPG", original)
        self.assertTrue(nombre.endswith(".jpg"))
        self.assertNotIn(b"NombreDelAutor", limpio)
        self.assertNotIn(b"CamaraSecreta", limpio)
        exif = Image.open(io.BytesIO(limpio)).getexif()
        self.assertEqual(len(exif), 0)
        self.assertEqual(len(exif.get_ifd(0x8825)), 0)

    def test_exif_orientacion_se_aplica_antes_de_borrar(self):
        _, limpio = dominio.validar_y_preparar_archivo("foto.jpg", _imagen_con_exif(rotada=True))
        self.assertEqual(Image.open(io.BytesIO(limpio)).size, (20, 40))  # 40x20 rotada 90°

    def test_png_valido(self):
        buf = io.BytesIO(); Image.new("RGBA", (5, 5)).save(buf, "PNG")
        nombre, _ = dominio.validar_y_preparar_archivo("a.png", buf.getvalue())
        self.assertTrue(nombre.endswith(".png"))

    def test_extension_miente_se_usa_formato_real(self):
        nombre, _ = dominio.validar_y_preparar_archivo("foto.png", _imagen_con_exif("JPEG"))
        self.assertTrue(nombre.endswith(".jpg"))

    def test_nombre_guardado_es_aleatorio(self):
        a, _ = dominio.validar_y_preparar_archivo("secreto_juan.jpg", _imagen_con_exif())
        b, _ = dominio.validar_y_preparar_archivo("secreto_juan.jpg", _imagen_con_exif())
        self.assertNotEqual(a, b)
        self.assertNotIn("juan", a)

    def test_rechaza_ejecutables_y_otros(self):
        for nombre in ["virus.exe", "script.js", "doc.pdf", "x.php", "noext", "imagen.svg"]:
            with self.assertRaises(dominio.ArchivoInvalido, msg=nombre):
                dominio.validar_y_preparar_archivo(nombre, b"MZ\x90\x00contenido")

    def test_rechaza_falsos(self):
        with self.assertRaises(dominio.ArchivoInvalido):
            dominio.validar_y_preparar_archivo("falsa.jpg", b"esto no es una imagen")
        with self.assertRaises(dominio.ArchivoInvalido):
            dominio.validar_y_preparar_archivo("falso.mp4", b"MZ\x90\x00 programa disfrazado")
        with self.assertRaises(dominio.ArchivoInvalido):
            dominio.validar_y_preparar_archivo("vacio.jpg", b"")

    def test_videos_validos(self):
        mp4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 20
        webm = b"\x1a\x45\xdf\xa3" + b"\x00" * 20
        self.assertTrue(dominio.validar_y_preparar_archivo("v.mp4", mp4)[0].endswith(".mp4"))
        self.assertTrue(dominio.validar_y_preparar_archivo("v.mov", mp4)[0].endswith(".mov"))
        self.assertTrue(dominio.validar_y_preparar_archivo("v.webm", webm)[0].endswith(".webm"))

    def test_limite_de_tamano(self):
        grande = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * dominio.MAX_BYTES_ARCHIVO
        with self.assertRaises(dominio.ArchivoInvalido):
            dominio.validar_y_preparar_archivo("v.mp4", grande)


class TestSeguridad(unittest.TestCase):
    def test_password(self):
        h = seguridad.hashear_password("Secreta123")
        self.assertNotIn("Secreta123", h)
        self.assertTrue(seguridad.verificar_password("Secreta123", h))
        self.assertFalse(seguridad.verificar_password("secreta123", h))
        self.assertFalse(seguridad.verificar_password("", h))
        self.assertFalse(seguridad.verificar_password("x", "basura"))
        self.assertNotEqual(h, seguridad.hashear_password("Secreta123"))  # sal distinta

    def test_tokens(self):
        t1, t2 = seguridad.nuevo_token(), seguridad.nuevo_token()
        self.assertNotEqual(t1, t2)
        self.assertNotEqual(seguridad.hash_token(t1), t1)
        self.assertEqual(seguridad.hash_token(t1), seguridad.hash_token(t1))

    def test_limitador(self):
        lim = seguridad.LimitadorTasa(maximo=3, ventana=0.2)
        self.assertTrue(all(lim.intentar("a") for _ in range(3)))
        self.assertFalse(lim.intentar("a"))
        self.assertTrue(lim.intentar("b"))            # otra clave no se afecta
        time.sleep(0.25)
        self.assertTrue(lim.intentar("a"))            # la ventana expiró

    def test_limitador_excedido_y_reinicio(self):
        lim = seguridad.LimitadorTasa(maximo=2, ventana=60)
        self.assertFalse(lim.excedido("x"))
        lim.registrar("x"); lim.registrar("x")
        self.assertTrue(lim.excedido("x"))
        lim.reiniciar("x")
        self.assertFalse(lim.excedido("x"))


class TestBaseDeDatos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.inicializar()

    def test_alertas_flujo_y_orden(self):
        a1 = db.crear_alerta("Botón de pánico", "baño 2do piso", "Alto")
        a2 = db.crear_alerta("Botón de pánico", "", "Alto")
        self.assertEqual(a1["estado"], "PENDIENTE")
        self.assertTrue(db.actualizar_estado_alerta(a1["id"], "CUMPLIDO"))
        self.assertFalse(db.actualizar_estado_alerta(99999, "CUMPLIDO"))
        ids = [a["id"] for a in db.listar_alertas()]
        self.assertLess(ids.index(a2["id"]), ids.index(a1["id"]))  # la cumplida baja

    def test_alerta_guarda_zona(self):
        a = db.crear_alerta("Clase 3", "humo", "Alto", "clase-3")
        self.assertEqual(a["zona"], "clase-3")
        b = db.crear_alerta("Ubicación no indicada", "", "Alto")
        self.assertEqual(b["zona"], "")
        self.assertIn("clase-3", [x["zona"] for x in db.listar_alertas()])

    def test_ubicacion_posterior_con_clave(self):
        a = db.crear_alerta("Ubicación no indicada", "", "Alto", "", seguridad.hash_token("secreto"))
        self.assertNotIn("clave_hash", a)                                    # nunca se expone
        self.assertTrue(all("clave_hash" not in x for x in db.listar_alertas()))
        self.assertFalse(db.actualizar_ubicacion_alerta(a["id"], seguridad.hash_token("otra"), "Clase 1", "clase-1"))
        self.assertFalse(db.actualizar_ubicacion_alerta(a["id"], "", "Clase 1", "clase-1"))   # sin clave no se puede
        self.assertTrue(db.actualizar_ubicacion_alerta(a["id"], seguridad.hash_token("secreto"), "Clase 1", "clase-1"))
        self.assertEqual([x for x in db.listar_alertas() if x["id"] == a["id"]][0]["zona"], "clase-1")
        db.actualizar_estado_alerta(a["id"], "CUMPLIDO")
        self.assertFalse(db.actualizar_ubicacion_alerta(a["id"], seguridad.hash_token("secreto"), "Patio", "patio"))
        # alertas antiguas (sin clave) tampoco se pueden editar
        vieja = db.crear_alerta("x", "", "Alto")
        self.assertFalse(db.actualizar_ubicacion_alerta(vieja["id"], seguridad.hash_token(""), "Patio", "patio"))

    def test_migracion_de_base_antigua_sin_zona(self):
        original = db.DB_PATH
        try:
            db.DB_PATH = Path(_TMP) / "antigua.db"
            con = sqlite3.connect(db.DB_PATH)
            con.execute("CREATE TABLE alertas (id INTEGER PRIMARY KEY AUTOINCREMENT, ubicacion TEXT NOT NULL, "
                        "descripcion TEXT NOT NULL DEFAULT '', nivel_riesgo TEXT NOT NULL, "
                        "fecha_hora TEXT NOT NULL, estado TEXT NOT NULL DEFAULT 'PENDIENTE')")
            con.execute("INSERT INTO alertas (ubicacion, nivel_riesgo, fecha_hora) VALUES ('vieja', 'Alto', 'x')")
            con.commit(); con.close()
            db.inicializar()
            db.inicializar()  # repetirlo no debe fallar
            viejas = db.listar_alertas()
            self.assertEqual(viejas[0]["zona"], "")  # los datos antiguos se conservan
            self.assertEqual(db.crear_alerta("Clase 1", "", "Alto", "clase-1")["zona"], "clase-1")
            con = sqlite3.connect(db.DB_PATH)
            self.assertIn("clave_hash", {r[1] for r in con.execute("PRAGMA table_info(alertas)")})
            con.close()
        finally:
            db.DB_PATH = original

    def test_denuncias_flujo(self):
        db.crear_denuncia("SCH-TEST1", "texto bajo", [], "Bajo")
        db.crear_denuncia("SCH-TEST2", "texto alto", ["a1.jpg", "b2.mp4"], "Alto")
        db.crear_denuncia("SCH-TEST3", "texto medio", [], "Medio")
        with self.assertRaises(sqlite3.IntegrityError):
            db.crear_denuncia("SCH-TEST1", "repetida", [], "Bajo")
        d = db.obtener_denuncia("SCH-TEST2")
        self.assertEqual(d["archivos_adjuntos"], ["a1.jpg", "b2.mp4"])
        self.assertEqual(d["estado"], "RECIBIDA")
        self.assertIsNone(db.obtener_denuncia("SCH-NOEXISTE"))
        orden = [x["codigo_reporte"] for x in db.listar_denuncias() if x["codigo_reporte"].startswith("SCH-TEST")]
        self.assertEqual(orden, ["SCH-TEST2", "SCH-TEST3", "SCH-TEST1"])      # Alto, Medio, Bajo
        self.assertTrue(db.actualizar_estado_denuncia("SCH-TEST2", "CUMPLIDO"))
        orden = [x["codigo_reporte"] for x in db.listar_denuncias() if x["codigo_reporte"].startswith("SCH-TEST")]
        self.assertEqual(orden[-1], "SCH-TEST2")                              # cumplida al fondo
        self.assertFalse(db.actualizar_estado_denuncia("SCH-NOEXISTE", "CUMPLIDO"))

    def test_chat_y_salas(self):
        db.guardar_mensaje("ALU-AAAAA", "alumno", "hola")
        db.guardar_mensaje("ALU-BBBBB", "alumno", "ayuda")
        db.guardar_mensaje("ALU-AAAAA", "profesor", "te escucho")
        db.guardar_mensaje("ALU-AAAAA", "alumno", "gracias")
        msgs = db.listar_mensajes("ALU-AAAAA")
        self.assertEqual([m["texto"] for m in msgs], ["hola", "te escucho", "gracias"])
        self.assertEqual(db.listar_mensajes("ALU-ZZZZZ"), [])
        salas = {s["sala_id"]: s for s in db.listar_salas()}
        self.assertEqual(salas["ALU-AAAAA"]["ultimo_mensaje"], "gracias")
        self.assertEqual(salas["ALU-AAAAA"]["ultimo_remitente"], "alumno")
        self.assertEqual(salas["ALU-AAAAA"]["total_mensajes"], 3)
        self.assertEqual(salas["ALU-BBBBB"]["total_mensajes"], 1)
        self.assertEqual(db.listar_salas()[0]["sala_id"], "ALU-AAAAA")  # la más reciente primero

    def test_profesores_y_sesiones(self):
        self.assertIsNone(db.obtener_profesor("nadie"))
        db.crear_profesor("Maria", "Prof. María", seguridad.hashear_password("clave-larga-1"))
        p = db.obtener_profesor("maria")  # sin distinguir mayúsculas
        self.assertEqual(p["nombre"], "Prof. María")
        with self.assertRaises(sqlite3.IntegrityError):
            db.crear_profesor("MARIA", "otra", "x")

        token = seguridad.nuevo_token()
        db.crear_sesion(seguridad.hash_token(token), p["id"], 60)
        self.assertEqual(db.obtener_sesion(seguridad.hash_token(token))["usuario"], "Maria")
        self.assertIsNone(db.obtener_sesion(seguridad.hash_token("otro-token")))

        db.borrar_sesion(seguridad.hash_token(token))
        self.assertIsNone(db.obtener_sesion(seguridad.hash_token(token)))

    def test_sesion_expirada_y_cambio_de_password(self):
        db.crear_profesor("Luis", "Luis", seguridad.hashear_password("clave-larga-2"))
        luis = db.obtener_profesor("Luis")
        t_exp = seguridad.hash_token("expirado")
        db.crear_sesion(t_exp, luis["id"], -10)
        self.assertIsNone(db.obtener_sesion(t_exp))

        t_ok = seguridad.hash_token("vigente")
        db.crear_sesion(t_ok, luis["id"], 600)
        self.assertIsNotNone(db.obtener_sesion(t_ok))
        self.assertTrue(db.cambiar_password_profesor("Luis", seguridad.hashear_password("nueva-clave-3")))
        self.assertIsNone(db.obtener_sesion(t_ok))  # cambiar clave cierra sesiones abiertas
        self.assertTrue(seguridad.verificar_password("nueva-clave-3", db.obtener_profesor("Luis")["password_hash"]))


if __name__ == "__main__":
    unittest.main()
