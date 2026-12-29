"""v5.2: cajas F1–F20 y /api/cajas para la pantalla de las cajas (ESP32)."""
import tempfile
import unittest

from test_paso1 import SpoolmanFalso, bobina, crear_app, hash_pin


def con_ref(b, fil_id, cat):
    b["filament"]["id"] = fil_id
    b["filament"]["extra"] = {"id_catalogo": str(cat)}
    return b


class PruebasV52(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sp = SpoolmanFalso()
        d = self.sp.datos
        d.clear()
        d[1] = con_ref(bobina(1, "A", 845.4, "Caja F1"), 501, 7)     # sin aviso
        d[2] = con_ref(bobina(2, "B", 120.0, "Caja F2"), 502, 8)     # baja, hay otra → RECAMBIO
        d[3] = con_ref(bobina(3, "B", 1000.0, "Bolsa"), 502, 8)
        d[4] = con_ref(bobina(4, "C", 140.0, "Caja F11"), 503, 9)    # única y < 150 → COMPRAR
        d[5] = con_ref(bobina(5, "D", -3.0, "Caja F20"), 504, 10)    # negativo → 0 g, COMPRAR
        d[6] = con_ref(bobina(6, "E", 500.0, "Caja F5"), 505, 11)    # dos en la misma caja → VARIAS
        d[7] = con_ref(bobina(7, "F", 400.0, "Caja F5"), 506, 12)
        d[8] = con_ref(bobina(8, "G", 600.0, "Caja F6"), 507, 13)
        d[8]["archived"] = True                                       # archivada: no cuenta
        cfg = {"spoolman_url": "x", "spoolman_web": "http://s", "pin_hash": hash_pin("1234"), "clave": "k",
               "dias_sesion": 90, "db": self.tmp.name + "/p.db", "purga_carga_g": 0.3, "token": "t",
               "carpeta_datos": self.tmp.name}
        self.c = crear_app(cfg, self.sp).test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def cajas(self):
        r = self.c.get("/api/cajas")
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertEqual(j["v"], 1)
        self.assertEqual([x["c"] for x in j["cajas"]], list(range(1, 21)))
        return {x["c"]: x for x in j["cajas"]}

    def test_valores_y_avisos(self):
        c = self.cajas()
        self.assertEqual(c[1], {"c": 1, "b": 1, "cat": 7, "g": 845, "a": 0})
        self.assertEqual((c[2]["g"], c[2]["a"]), (120, 2))
        self.assertEqual((c[11]["b"], c[11]["cat"], c[11]["a"]), (4, 9, 1))
        self.assertEqual((c[20]["g"], c[20]["a"]), (0, 1))
        self.assertEqual((c[5]["b"], c[5]["a"]), (6, 3))
        self.assertEqual(c[6], {"c": 6, "b": 0, "cat": 0, "g": None, "a": 0})
        self.assertEqual(c[3]["b"], 0)

    def test_umbral_configurable(self):
        self.c.application.extensions["pagina"]["cfg"]["umbral_compra_g"] = 100.0
        self.assertEqual(self.cajas()[11]["a"], 0)

    def test_sin_dato_de_catalogo_ni_gramos(self):
        self.sp.datos[1]["filament"]["extra"] = {}
        self.sp.datos[1]["remaining_weight"] = None
        c = self.cajas()[1]
        self.assertEqual((c["cat"], c["g"]), (0, None))

    def test_spoolman_caido_503(self):
        self.sp.caido = True
        r = self.c.get("/api/cajas")
        self.assertEqual(r.status_code, 503)
        self.assertIn("error", r.get_json())

    def test_ubicaciones_hasta_f20(self):
        html = self.c.get("/").get_data(as_text=True)
        self.assertIn("Caja F20", html)
        self.assertIn("v6", html)   # sube con cada versión

    def test_formato_texto_para_el_esp32(self):
        r = self.c.get("/api/cajas?f=txt")
        self.assertTrue(r.content_type.startswith("text/plain"))
        lineas = r.get_data(as_text=True).splitlines()
        self.assertEqual(len(lineas), 21)
        self.assertRegex(lineas[0], r"^v1;[0-9a-f]{8}$")
        self.assertEqual(lineas[1], "1;1;7;845;0")
        self.assertEqual(lineas[6], "6;0;0;-1;0")
        self.assertEqual(lineas[11], "11;4;9;140;1")
        self.assertLess(len(r.get_data()), 400)

    def test_respuesta_compacta(self):
        self.assertLess(len(self.c.get("/api/cajas").get_data()), 1500)


if __name__ == "__main__":
    unittest.main()
