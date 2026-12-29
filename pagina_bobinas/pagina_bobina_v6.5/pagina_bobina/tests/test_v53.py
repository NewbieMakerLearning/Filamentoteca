"""v5.3: /api/laminado devuelve los datos por extrusor para el aviso del vigilante v2."""
import unittest

from test_puente import Base, UNO, crear_app, hash_pin


class PruebasV53(Base):
    def app_con(self, **extra):
        cfg = {"spoolman_url": "x", "spoolman_web": "http://s", "pin_hash": hash_pin("1234"), "clave": "k",
               "dias_sesion": 90, "db": self.dbp, "purga_carga_g": 0.3, "token": "secreto",
               "carpeta_datos": self.tmp.name}
        cfg.update(extra)
        return crear_app(cfg, self.sp).test_client()

    def enviar(self, resto_e1, color="1C1C1C", **extra):
        self.sp.d[27].update(remaining_weight=resto_e1, used_weight=round(463.5 - resto_e1, 2))
        self.sp.d[27]["filament"]["color_hex"] = color
        self.cargar(E1=27, E2=28)
        r = self.app_con(**extra).post("/api/laminado?nombre=x.3mf", data=UNO, headers={"X-Token": "secreto"})
        self.assertEqual(r.status_code, 200)
        return r.get_json()

    def test_suficiente(self):
        j = self.enviar(500.0)
        self.assertEqual(len(j["extrusores"]), 1)          # E2 es reserva: no consume, no sale
        x = j["extrusores"][0]
        self.assertEqual((x["extrusor"], x["bobina"]), (1, 27))
        self.assertTrue(x["suficiente"])
        self.assertEqual(x["reserva"], 2)
        self.assertAlmostEqual(x["quedara_g"], round(500.0 - x["usado_g"], 1), places=1)
        self.assertEqual(x["color_hex"], "1C1C1C")
        self.assertEqual(x["margen_g"], 10.0)

    def test_no_suficiente_con_reserva(self):
        x = self.enviar(35.0)["extrusores"][0]             # 35 − 29,27 = 5,7 g < 10 g
        self.assertFalse(x["suficiente"])
        self.assertTrue(x["suficiente_con_reserva"])

    def test_margen_de_config(self):
        x = self.enviar(60.0, reserva_g=40.0)["extrusores"][0]   # 60 − 29,27 = 30,7 g < 40 g
        self.assertFalse(x["suficiente"])
        self.assertEqual(x["margen_g"], 40.0)

    def test_color_no_valido(self):
        x = self.enviar(500.0, color="<script>")["extrusores"][0]
        self.assertEqual(x["color_hex"], "")

    def test_info_sigue_igual(self):
        j = self.enviar(500.0)
        self.assertTrue(any(s.startswith("E1: #27 ") and "quedan" in s for s in j["info"]), j["info"])


if __name__ == "__main__":
    unittest.main()
