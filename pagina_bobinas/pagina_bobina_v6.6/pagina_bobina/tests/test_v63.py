"""v6.3: página Avisos y umbral de compra."""
import re
import unittest

from test_puente import Base, bob, crear_app, hash_pin


class PruebasV63(Base):
    def setUp(self):
        super().setUp()
        self.cfg = {"spoolman_url": "x", "spoolman_web": "http://s", "pin_hash": hash_pin("1234"), "clave": "k",
                    "dias_sesion": 90, "db": self.dbp, "purga_carga_g": 0.3, "token": "secreto",
                    "carpeta_datos": self.tmp.name}
        self.sp.d[27]["extra"] = {}
        self.c = crear_app(self.cfg, self.sp).test_client()

    def html(self, ruta="/avisos"):
        return self.c.get(ruta).get_data(as_text=True)

    def parte(self, titulo, h=None):
        """Texto de una sección (de su h2 al siguiente), o None si no sale."""
        m = re.search(rf"<h2[^>]*>{titulo}.*?(?=<h2|</main>)", h or self.html(), re.S)
        return m and re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(0)))

    def test_sin_avisos(self):
        h = self.html()
        self.assertIn("Nada que hacer", h)
        self.assertIn(">Avisos</a>", h)

    def test_comprar_incluye_referencias_sin_bobinas(self):
        self.sp.d[8]["remaining_weight"] = 149.0
        self.sp.d[3]["archived"] = True                    # única de su referencia: no queda ninguna
        self.sp.d[5]["remaining_weight"] = 150.0           # justo en el umbral: no avisa
        self.sp.d[27]["remaining_weight"] = 60.0           # queda la #28 de la misma referencia
        s = self.parte("Comprar")
        self.assertIn("Comprar (2)", s)
        self.assertIn("SUNLU PLA Matte White PLA · no queda ninguna bobina", s)
        self.assertIn("149 g en 1 bobina ", s)
        self.assertNotIn("ePETG", s)
        self.assertIn("Avisos (2)", self.html("/"))

    def test_umbral_del_filamento_en_spoolman(self):
        self.sp.d[8]["remaining_weight"] = 180.0
        self.assertIsNone(self.parte("Comprar"))
        self.sp.d[8]["filament"]["extra"] = {"umbral_compra": "200"}
        self.assertIn("Ice Blue", self.parte("Comprar"))
        self.sp.d[8]["location"] = "Caja F1"
        self.assertEqual(self.c.get("/api/cajas").get_json()["cajas"][0]["a"], 1)

    def test_no_reponer(self):
        self.sp.d[8].update(remaining_weight=100.0, location="Caja F1")
        self.assertEqual(self.c.post("/avisos/reponer", data={"ref": 108}).status_code, 302)
        self.assertIsNone(self.db.ajuste("no_reponer"))    # sin PIN no
        self.c.post("/pin", data={"pin": "1234"})
        csrf = re.search(r'name="csrf" value="([0-9a-f]+)"', self.html()).group(1)
        self.assertEqual(self.c.post("/avisos/reponer", data={"ref": 108}).status_code, 400)
        self.c.post("/avisos/reponer", data={"csrf": csrf, "ref": 108})
        self.assertIsNone(self.parte("Comprar"))
        self.assertIn("Ice Blue", self.parte("No se reponen"))
        self.assertEqual(self.c.get("/api/cajas").get_json()["cajas"][0]["a"], 0)
        self.c.post("/avisos/reponer", data={"csrf": csrf, "ref": 108, "avisar": "1"})
        self.assertIn("Ice Blue", self.parte("Comprar"))

    def test_retales_por_material(self):
        self.sp.d[3]["remaining_weight"] = 13.4
        self.sp.d[5]["remaining_weight"] = 42.0
        self.sp.d[27]["remaining_weight"] = 49.0
        self.sp.d[8]["remaining_weight"] = 50.0            # no es retal
        s = self.parte("Retales")
        self.assertIn("PLA: 13 + 42 = 55 g", s)
        self.assertIn("PETG: 49 g", s)
        self.assertNotIn("Ice Blue", s)

    def test_revisar_y_taras(self):
        self.sp.d[3].update(remaining_weight=0, location="Caja F2")
        self.sp.d[5]["location"] = "Caja F2"
        self.sp.d[28]["extra"] = {"tara_provisional": "true"}
        self.cargar(E1=3)
        self.db.crear_trabajo("pendiente", "vigilante")
        h = self.html()
        s = self.parte("Revisar", h)
        self.assertIn("#3 SUNLU PLA Matte White está a 0 g y cargada en E1", s)
        self.assertIn("Caja F2 tiene 2 bobinas: #3, #5", s)
        self.assertIn("1 trabajo pendiente de aplicar", s)
        self.assertIn("#28", self.parte("Taras sin medir", h))
        self.assertIn("Avisos (4)", h)                     # 3 de revisar + comprar #3; las taras no cuentan
        self.assertIsNone(self.parte("Retales", h))        # 0 g no es un retal

    def test_numero_del_menu_cache_y_spoolman_caido(self):
        self.assertNotIn("Avisos (", self.html("/"))
        self.sp.d[60] = bob(60, 160, "Otro", "PLA", 1.24, 100.0)
        self.assertNotIn("Avisos (", self.html("/trabajos"))   # hasta 60 s puede ir atrasado
        self.c.post("/pin", data={"pin": "1234"})              # una acción lo refresca
        self.assertIn("Avisos (1)", self.html("/trabajos"))
        self.sp.caido = True
        self.c.post("/pin", data={"pin": "1234"})
        r = self.c.get("/trabajos")
        self.assertEqual(r.status_code, 200)
        self.assertIn(">Avisos</a>", r.get_data(as_text=True))
        self.assertEqual(self.c.get("/avisos").status_code, 503)


if __name__ == "__main__":
    unittest.main()
