"""v5.4: coste estimado de cada impresión (filamento + luz + desgaste)."""
import tempfile
import unittest
from pathlib import Path

from test_puente import Base, UNO, crear_app, hash_pin
from configuracion import leer_coste

H = 3088 / 3600                       # horas previstas del laminado UNO
COSTE = {"precio_kwh": 0.1463, "potencia_w": 200.0, "desgaste_eur_h": 0.5}


class PruebasV54(Base):
    def enviar(self, coste=COSTE, **cambios):
        self.sp.d[27].update(remaining_weight=500.0, **cambios)
        self.cargar(E1=27, E2=28)
        cfg = {"spoolman_url": "x", "spoolman_web": "http://s", "pin_hash": hash_pin("1234"), "clave": "k",
               "dias_sesion": 90, "db": self.dbp, "purga_carga_g": 0.3, "token": "secreto",
               "carpeta_datos": self.tmp.name, "coste": coste}
        self.c = crear_app(cfg, self.sp).test_client()
        r = self.c.post("/api/laminado?nombre=x.3mf", data=UNO, headers={"X-Token": "secreto"})
        self.assertEqual(r.status_code, 200)
        return r.get_json()

    def test_precio_en_la_bobina(self):
        j = self.enviar(price=20.0, initial_weight=1000.0)
        k = j["coste"]
        self.assertAlmostEqual(k["filamento_eur"], 29.27 * 0.02, places=3)
        self.assertAlmostEqual(k["luz_eur"], H * 0.2 * 0.1463, places=3)
        self.assertAlmostEqual(k["desgaste_eur"], H * 0.5, places=3)
        self.assertAlmostEqual(k["total_eur"], k["filamento_eur"] + k["luz_eur"] + k["desgaste_eur"], places=3)
        self.assertFalse(k["incompleto"])
        self.assertAlmostEqual(j["extrusores"][0]["eur"], 29.27 * 0.02, places=3)
        html = self.c.get(f"/trabajos/{j['trabajo']}").get_data(as_text=True)
        self.assertIn("Coste estimado", html)
        self.assertIn("0,59 €", html)

    def test_sin_precio_y_luz_pendiente(self):
        j = self.enviar(coste={"precio_kwh": 0.1463, "potencia_w": None, "desgaste_eur_h": 0.0})
        k = j["coste"]
        self.assertEqual(k["sin_precio"], [1])
        self.assertTrue(k["luz_pendiente"])
        self.assertTrue(k["incompleto"])
        self.assertEqual(k["total_eur"], 0.0)
        self.assertIsNone(j["extrusores"][0]["eur"])
        html = self.c.get(f"/trabajos/{j['trabajo']}").get_data(as_text=True)
        self.assertIn("sin precio", html)
        self.assertIn("pendiente", html)

    def test_precio_del_filamento_si_la_bobina_no_tiene(self):
        self.sp.d[27]["filament"].update(price=25.0, weight=1000.0)
        k = self.enviar()["coste"]
        self.assertAlmostEqual(k["filamento_eur"], 29.27 * 0.025, places=3)

    def test_leer_coste_del_ini(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / "c.ini"
            ruta.write_text("[coste]\nenergia_eur_kwh = 0,115\nimpuesto_electrico_pct = 5.11269\niva_pct = 21\n"
                            "potencia_media_w =\ndesgaste_eur_h = 0.2  # comentario\n", encoding="utf-8")
            c = leer_coste(ruta)
            self.assertAlmostEqual(c["precio_kwh"], 0.115 * 1.0511269 * 1.21, places=6)
            self.assertIsNone(c["potencia_w"])
            self.assertEqual(c["desgaste_eur_h"], 0.2)
            ruta.write_text("[spoolman]\nurl = x\n", encoding="utf-8")       # sin sección: todo pendiente
            c = leer_coste(ruta)
            self.assertIsNone(c["precio_kwh"])
            self.assertEqual(c["desgaste_eur_h"], 0.0)


if __name__ == "__main__":
    unittest.main()
