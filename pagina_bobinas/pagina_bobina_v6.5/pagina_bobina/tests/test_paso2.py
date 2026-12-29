"""Pruebas del paso 2 (acciones). Ejecutar: python3 -m unittest discover -s tests"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_paso1 import Paso1  # noqa: E402


class Paso2(Paso1):
    # hereda setUp/tearDown y vuelve a pasar las pruebas del paso 1

    def entrar(self):
        self.c.post("/pin", data={"pin": "1234", "siguiente": "/b/3"})
        t = self.c.get("/b/3").get_data(as_text=True)
        self.csrf = re.search(r'name="csrf" value="([0-9a-f]+)"', t).group(1)

    def post(self, ruta, **datos):
        return self.c.post(ruta, data={"csrf": self.csrf, **datos}, follow_redirects=True)

    def db(self):
        return self.app.extensions["pagina"]["db"]

    # --- seguridad
    def test_accion_sin_pin_redirige(self):
        r = self.c.post("/b/3/cargar", data={"extrusor": "1"})
        self.assertEqual(r.status_code, 302)
        self.assertIn("/pin", r.headers["Location"])
        self.assertAlmostEqual(self.sp.datos[3]["used_weight"], 140.54, places=2)

    def test_accion_sin_csrf_rechazada(self):
        self.entrar()
        r = self.c.post("/b/3/cargar", data={"extrusor": "1"})
        self.assertEqual(r.status_code, 400)

    # --- cargar / descargar
    def test_cargar_descuenta_purga(self):
        self.entrar()
        t = self.post("/b/3/cargar", extrusor="2").get_data(as_text=True)
        self.assertIn("cargada en E2", t)
        self.assertEqual(self.db().extrusor_de(3), 2)
        self.assertAlmostEqual(self.sp.datos[3]["remaining_weight"], 859.16, places=2)

    def test_doble_pulsacion_no_repite_purga(self):
        self.entrar()
        self.post("/b/3/cargar", extrusor="2")
        t = self.post("/b/3/cargar", extrusor="2").get_data(as_text=True)
        self.assertIn("no se repite la purga", t)
        self.assertAlmostEqual(self.sp.datos[3]["remaining_weight"], 859.16, places=2)

    def test_cargar_sustituye_y_mueve(self):
        self.entrar()
        self.post("/b/3/cargar", extrusor="1")
        self.post("/b/5/cargar", extrusor="1")          # sustituye a la 3 en E1
        self.assertEqual(self.db().extrusor_de(5), 1)
        self.assertIsNone(self.db().extrusor_de(3))
        self.post("/b/5/cargar", extrusor="3")          # se mueve de E1 a E3
        self.assertEqual(self.db().cargas().keys(), {3})
        t = self.c.get("/b/3").get_data(as_text=True)
        self.assertIn("sustituida en E1 por #5", t)

    def test_cargar_extrusor_no_valido(self):
        self.entrar()
        self.assertEqual(self.c.post("/b/3/cargar", data={"csrf": self.csrf, "extrusor": "7"}).status_code, 400)

    def test_cargar_spoolman_caido_no_registra(self):
        self.entrar()
        self.sp.caido = True
        r = self.c.post("/b/3/cargar", data={"csrf": self.csrf, "extrusor": "1"})
        self.assertEqual(r.status_code, 503)
        self.sp.caido = False
        self.assertIsNone(self.db().extrusor_de(3))

    def test_descargar(self):
        self.entrar()
        self.post("/b/3/cargar", extrusor="4")
        t = self.post("/b/3/descargar").get_data(as_text=True)
        self.assertIn("descargada de E4", t)
        self.assertEqual(self.db().cargas(), {})
        self.assertIn("no estaba cargada", self.post("/b/3/descargar").get_data(as_text=True))

    # --- ubicación
    def test_ubicar_libre(self):
        self.entrar()
        t = self.post("/b/25/ubicar", ubicacion="Caja F1").get_data(as_text=True)
        self.assertIn("Bolsa → Caja F1", t)
        self.assertEqual(self.sp.datos[25]["location"], "Caja F1")

    def test_ubicar_caja_ocupada_pide_confirmar(self):
        self.entrar()
        t = self.post("/b/25/ubicar", ubicacion="Caja F2").get_data(as_text=True)
        self.assertIn("Caja F2 está ocupada", t)
        self.assertEqual(self.sp.datos[25]["location"], "Bolsa")      # sin cambios todavía
        t = self.post("/b/25/ubicar", ubicacion="Caja F2", mover_otras="1").get_data(as_text=True)
        self.assertEqual(self.sp.datos[25]["location"], "Caja F2")
        self.assertEqual(self.sp.datos[5]["location"], "Bolsa")
        self.assertIn("#5 pasa a Bolsa", t)

    def test_ubicar_bolsa_sin_limite(self):
        self.entrar()
        self.post("/b/3/ubicar", ubicacion="Bolsa")
        self.assertEqual(self.sp.datos[3]["location"], "Bolsa")

    def test_ubicar_no_valida(self):
        self.entrar()
        self.assertEqual(self.c.post("/b/3/ubicar", data={"csrf": self.csrf, "ubicacion": "Secador"}).status_code, 400)

    # --- báscula
    def test_bascula_previa_no_escribe(self):
        self.entrar()
        t = self.post("/b/3/bascula", bruto="1027,9").get_data(as_text=True)
        self.assertIn("857,9 g", t)            # 1027,9 − 170
        self.assertIn("−1,56 g", t.replace("-1,56", "−1,56"))
        self.assertEqual(self.sp.datos[3]["remaining_weight"], 859.46)

    def test_bascula_confirmada(self):
        self.entrar()
        t = self.post("/b/3/bascula", bruto="1027.9", confirmar="1").get_data(as_text=True)
        self.assertEqual(self.sp.datos[3]["remaining_weight"], 857.9)
        self.assertIn("diferencia", t)
        self.assertIn("báscula", t)

    def test_bascula_mas_que_inicial(self):
        self.entrar()
        self.post("/b/25/bascula", bruto="1200", confirmar="1")      # 1030 g netos > 1000 iniciales
        self.assertEqual(self.sp.datos[25]["initial_weight"], 1030.0)
        self.assertEqual(self.sp.datos[25]["remaining_weight"], 1030.0)

    def test_bascula_negativo_y_texto(self):
        self.entrar()
        self.assertIn("menor que la tara", self.post("/b/3/bascula", bruto="100").get_data(as_text=True))
        self.post("/b/3/bascula", bruto="100", confirmar="1")
        self.assertEqual(self.sp.datos[3]["remaining_weight"], 859.46)
        self.assertIn("Escribe el peso", self.post("/b/3/bascula", bruto="abc").get_data(as_text=True))

    def test_bascula_aviso_diferencia_grande(self):
        self.entrar()
        self.assertIn("supera 50 g", self.post("/b/3/bascula", bruto="900").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
