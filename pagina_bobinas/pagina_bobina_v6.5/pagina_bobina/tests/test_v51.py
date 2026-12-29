"""v5.1: la reserva y las líneas de la comprobación se ven en la web antes y después de imprimir."""
import unittest

from test_puente import Base, UNO, det, m, crear_app, hash_pin


class PruebasV51(Base):
    def setUp(self):
        super().setUp()
        cfg = {"spoolman_url": "x", "spoolman_web": "http://s", "pin_hash": hash_pin("1234"), "clave": "k",
               "dias_sesion": 90, "db": self.dbp, "purga_carga_g": 0.3, "token": "secreto",
               "carpeta_datos": self.tmp.name}
        self.c = crear_app(cfg, self.sp).test_client()

    def preparar(self, resto_e1):
        self.sp.d[27].update(remaining_weight=resto_e1, used_weight=round(463.5 - resto_e1, 2))
        self.cargar(E1=27, E2=28)
        return self.recibir(UNO)

    def imprimir(self, fraccion_e2):
        c, k = 2646.63, m(29.27, 1.27)
        mat, sl = {1: "PETG", 2: "PETG"}, (1, 2)
        sec = [det("printing", c, 0, 0, 3088, "p.3mf", sl, mat),
               det("printing", round(c + k * 0.5, 4), 1, 0.5, 3088, "p.3mf", sl, mat)]
        if fraccion_e2:
            sec.append(det("printing", round(c + k * 0.8, 4), 2, 0.8, 3088, "p.3mf", sl, mat))
        sec.append(det("completed", round(c + k * 0.99, 4), 0, 0, 3088, "p.3mf", sl, mat))
        self.correr(sec)

    def test_reserva_visible_antes_y_despues(self):
        id_t, comp = self.preparar(35.0)          # 35 − 29,27 = 5,7 g < 10 g de margen
        self.assertIn("E2 (#28) es la reserva de E1", comp["info"])
        self.assertTrue(any("quedaría por debajo del margen de 10 g" in x and "relevo a E2" in x
                            for x in comp["info"]), comp["info"])
        self.assertFalse(any("no llega" in x for x in comp["info"]))
        html = self.c.get(f"/trabajos/{id_t}").get_data(as_text=True)
        self.assertIn("Antes de imprimir", html)
        self.assertIn("E2 (#28) es la reserva de E1", html)
        self.assertIn("E2 reserva de E1", self.c.get("/trabajos").get_data(as_text=True))
        self.imprimir(fraccion_e2=False)          # E1 llega: sin relevo
        t = self.db.trabajo(id_t)
        self.assertEqual(t["estado"], "aplicado", t["resultado"])
        html = self.c.get(f"/trabajos/{id_t}").get_data(as_text=True)
        self.assertIn("Antes de imprimir", html)
        self.assertIn("Al terminar", html)
        self.assertIn("E2 (#28) es la reserva de E1", html)
        self.assertIn("E1: descontar", html)
        self.assertIn("E2 reserva de E1", self.c.get("/trabajos").get_data(as_text=True))

    def test_relevo_real_muestra_ambos_bloques(self):
        id_t, _ = self.preparar(10.0)
        self.imprimir(fraccion_e2=True)
        html = self.c.get(f"/trabajos/{id_t}").get_data(as_text=True)
        self.assertIn("E2 (#28) es la reserva de E1", html)
        self.assertIn("RELEVO E1 → E2", html)

    def test_sin_reserva_no_hay_etiqueta(self):
        self.cargar(E1=27)
        id_t, _ = self.recibir(UNO)
        self.assertNotIn("reserva de E", self.c.get("/trabajos").get_data(as_text=True))
        self.assertNotIn("es la reserva de", self.c.get(f"/trabajos/{id_t}").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
