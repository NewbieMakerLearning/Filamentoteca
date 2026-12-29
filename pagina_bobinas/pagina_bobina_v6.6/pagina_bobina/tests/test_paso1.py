"""Pruebas del paso 1 con un Spoolman falso. Ejecutar: python3 -m unittest discover tests"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import crear_app            # noqa: E402
from seguridad import hash_pin       # noqa: E402
from spoolman import ErrorSpoolman   # noqa: E402


def bobina(i, nombre, rem, loc, **extra):
    return {"id": i, "filament": {"id": 100 + i, "name": nombre, "material": "PLA"},
            "remaining_weight": rem, "initial_weight": 1000.0, "used_weight": 1000.0 - rem,
            "spool_weight": 170.0, "location": loc, "archived": False,
            "extra": {k: v for k, v in extra.items()}}


class SpoolmanFalso:
    def __init__(self):
        self.datos = {
            3: bobina(3, "SUNLU PLA Matte White", 859.46, "Caja F9", tara_provisional="true",
                      fecha_secado='"2026-12-08"'),
            5: bobina(5, "SUNLU PLA Matte Black", 861.07, "Caja F2"),
            25: bobina(25, "Smart Materials 3D PLA Matte Blue", 995.82, "Bolsa"),
        }
        self.caido = False
        self.campos_spoolman = {"n_pesaje", "tara_provisional", "fecha_secado"}
        # grupo de tara: 3 y 4 comparten grupo; 4 con tara provisional
        for i in (3,):
            self.datos[i]["filament"]["extra"] = {"grupo_tara": '"SUNLU_MATTE"'}
        self.datos[4] = bobina(4, "SUNLU PLA Matte White", 1000.0, "Bolsa", tara_provisional="true", n_pesaje="4")
        self.datos[4]["filament"]["extra"] = {"grupo_tara": '"SUNLU_MATTE"'}
        self.datos[5]["filament"]["vendor"] = {"name": "SUNLU"}

    def campos(self):
        return set(self.campos_spoolman)

    def crear_campo(self, clave, nombre, orden=0):
        self.campos_spoolman.add(clave)
        return {}

    def bobina(self, i):
        if self.caido:
            raise ErrorSpoolman("Spoolman no responde (prueba)")
        return self.datos.get(i)

    def filamentos(self):
        if self.caido:
            raise ErrorSpoolman("Spoolman no responde (prueba)")
        return list({b["filament"].get("id"): b["filament"] for b in self.datos.values()}.values())

    def bobinas(self):
        if self.caido:
            raise ErrorSpoolman("Spoolman no responde (prueba)")
        return [b for b in self.datos.values() if not b["archived"]]

    def modificar(self, i, cambios):
        if self.caido:
            raise ErrorSpoolman("Spoolman no responde (prueba)")
        b = self.datos[i]
        if "extra" in cambios:   # Spoolman sustituye 'extra' entero
            fuera = set(cambios["extra"]) - self.campos_spoolman
            if fuera:
                raise ErrorSpoolman(f"campo extra no existe: {fuera}")
        b.update(cambios)
        if "used_weight" in cambios or "initial_weight" in cambios:
            b["remaining_weight"] = round(b["initial_weight"] - b["used_weight"], 2)
        return b

    def usar(self, i, g):
        if self.caido:
            raise ErrorSpoolman("Spoolman no responde (prueba)")
        b = self.datos[i]
        b["used_weight"] = round(b["used_weight"] + g, 2)
        b["remaining_weight"] = round(b["initial_weight"] - b["used_weight"], 2)
        return b


class Paso1(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        cfg = {"spoolman_url": "http://x", "spoolman_web": "http://servidor:7912",
               "pin_hash": hash_pin("1234"), "clave": "prueba", "dias_sesion": 90,
               "db": str(Path(self.tmp.name) / "p.db"), "purga_carga_g": 0.3}
        self.sp = SpoolmanFalso()
        self.app = crear_app(cfg, self.sp)
        self.c = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def test_ficha_sin_pin(self):
        r = self.c.get("/b/3")
        t = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("SUNLU PLA Matte White", t)
        self.assertIn("859,5 g", t)
        self.assertIn("PROVISIONAL", t)
        self.assertIn("2026-12-08", t)
        self.assertIn("Introducir PIN", t)
        self.assertIn("http://servidor:7912/spool/show/3", t)

    def test_bobina_inexistente(self):
        self.assertEqual(self.c.get("/b/999").status_code, 404)

    def test_lista_agrupa(self):
        t = self.c.get("/").get_data(as_text=True)
        self.assertTrue(t.index("Caja F2") < t.index("Caja F9") < t.index("Bolsa"))

    def test_extrusores_vacios_y_con_carga(self):
        self.assertIn("sin carga confirmada", self.c.get("/extrusores").get_data(as_text=True))
        db = self.app.extensions["pagina"]["db"]
        with db._con() as con:
            con.execute("INSERT INTO cargas VALUES (2, 3, '2026-12-10T16:30:00')")
        t = self.c.get("/extrusores").get_data(as_text=True)
        e2 = t.split("<h2>E2</h2>")[1].split("<h2>")[0]
        self.assertIn('href="/b/3"', e2)
        self.assertIn("SUNLU PLA Matte White", e2)
        self.assertIn("E2", self.c.get("/b/3").get_data(as_text=True))

    def test_pin(self):
        r = self.c.post("/pin", data={"pin": "0000", "siguiente": "/b/3"})
        self.assertIn("PIN incorrecto", r.get_data(as_text=True))
        r = self.c.post("/pin", data={"pin": "1234", "siguiente": "/b/3"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/b/3"))
        self.assertIn("Cargar en la impresora", self.c.get("/b/3").get_data(as_text=True))

    def test_pin_redireccion_externa_ignorada(self):
        r = self.c.post("/pin", data={"pin": "1234", "siguiente": "//malo.com/x"})
        self.assertTrue(r.headers["Location"].endswith("/"))

    def test_bloqueo_tras_5_fallos(self):
        for _ in range(5):
            self.c.post("/pin", data={"pin": "0000"})
        r = self.c.post("/pin", data={"pin": "1234"})
        self.assertIn("Demasiados intentos", r.get_data(as_text=True))

    def test_spoolman_caido(self):
        self.sp.caido = True
        r = self.c.get("/b/3")
        self.assertEqual(r.status_code, 503)
        self.assertIn("Spoolman no responde", r.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
