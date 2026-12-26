"""v6.2: elegir la bobina desde Extrusores, lista de acabadas y lectura de pesos."""
import re
import unittest

from test_puente import Base, crear_app, hash_pin
from app import leer_peso


def acabadas(h):
    return re.findall(r'href="/b/(\d+)"', h.split('id="acabadas"')[1])


class PruebasV62(Base):
    def setUp(self):
        super().setUp()
        cfg = {"spoolman_url": "x", "spoolman_web": "http://s", "pin_hash": hash_pin("1234"), "clave": "k",
               "dias_sesion": 90, "db": self.dbp, "purga_carga_g": 0.3, "token": "secreto",
               "carpeta_datos": self.tmp.name}
        self.c = crear_app(cfg, self.sp).test_client()

    def html(self, ruta):
        return self.c.get(ruta).get_data(as_text=True)

    def entrar(self):
        self.c.post("/pin", data={"pin": "1234"})
        return re.search(r'name="csrf" value="([0-9a-f]+)"', self.html("/extrusores/1")).group(1)

    def test_elegir_pide_pin_y_extrusor_valido(self):
        self.assertIn("/pin", self.c.get("/extrusores/1").headers["Location"])
        self.entrar()
        self.assertEqual(self.c.get("/extrusores/5").status_code, 404)

    def test_elegir_cambiar_mover_y_vaciar(self):
        self.cargar(E1=3, E2=8)
        csrf = self.entrar()
        h = self.html("/extrusores/1")
        self.assertIn("Ahora: <strong>#3", h)
        self.assertNotIn("/b/3/cargar", h)                 # la que ya está no se ofrece
        self.assertIn("En E2", h)
        self.assertIn("Bolsa", h)
        r = self.c.post("/b/8/cargar", data={"csrf": csrf, "extrusor": 1, "volver": "extrusores"})
        self.assertTrue(r.headers["Location"].endswith("/extrusores"))
        self.assertEqual({e: c["bobina_id"] for e, c in self.db.cargas().items()}, {1: 8})
        self.assertAlmostEqual(self.sp.d[8]["remaining_weight"], 932.15, places=2)
        self.assertIn("#8 cargada en E1", self.html("/extrusores"))
        r = self.c.post("/b/8/descargar", data={"csrf": csrf, "volver": "extrusores"})
        self.assertTrue(r.headers["Location"].endswith("/extrusores"))
        self.assertEqual(self.db.cargas(), {})
        r = self.c.post("/b/8/cargar", data={"csrf": csrf, "extrusor": 1, "volver": "http://otro"})
        self.assertTrue(r.headers["Location"].endswith("/b/8"))

    def test_buscar_al_elegir(self):
        self.entrar()
        h = self.html("/extrusores/1?q=matte+black")
        self.assertIn("/b/5/cargar", h)
        self.assertNotIn("/b/3/cargar", h)

    def test_acabadas(self):
        self.assertIn("Todavía no hay", self.html("/avisos"))
        csrf = self.entrar()
        self.sp.d[8]["archived"] = True                    # archivada fuera de la página
        self.c.post("/b/3/archivar", data={"csrf": csrf, "confirmar": "1"})
        self.c.post("/b/27/acabada", data={"csrf": csrf, "vacia": "165,3,", "confirmar": "1"})
        h = self.html("/avisos")
        self.assertEqual(acabadas(h), ["27", "3", "8"])
        self.assertIn("sin fecha", h)
        self.assertEqual(h.count("tara medida"), 1)
        self.assertIn("165,3 g", h)
        self.assertEqual(acabadas(self.html("/avisos?q=petg")), ["27"])
        self.assertNotIn('href="/b/27"', self.html("/"))
        a = self.db.ultima_accion(27)["id"]
        self.c.post("/b/27/deshacer", data={"csrf": csrf, "accion": a})
        self.assertNotIn("27", acabadas(self.html("/avisos")))

    def test_pesos(self):
        for t, v in (("1181,4,", 1181.4), ("1181.4", 1181.4), (" 1.181,4 g", 1181.4), ("1181", 1181.0), ("165,3 G", 165.3)):
            self.assertEqual(leer_peso(t), v, t)
        for t in ("", "abc", "1,2,3", "nan", "-5", "1e3"):
            self.assertRaises(ValueError, leer_peso, t)
        csrf = self.entrar()
        r = self.c.post("/b/3/bascula", data={"csrf": csrf, "bruto": "12a"}, follow_redirects=True)
        self.assertIn("«12a» no es un peso válido", r.get_data(as_text=True))
        r = self.c.post("/b/3/bascula", data={"csrf": csrf, "bruto": "1000,4,"}, follow_redirects=True)
        self.assertIn("Guardar en Spoolman", r.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
