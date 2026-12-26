"""Pruebas de la v4: API para el script."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_v3 import V3  # noqa: E402


class V4(V3):
    def test_version_al_pie(self):
        self.assertIn("Página de bobina v6", self.c.get("/").get_data(as_text=True))

    def test_api_extrusores(self):
        self.assertEqual(self.c.get("/api/extrusores").get_json(), {})
        self.entrar()
        self.post("/b/3/cargar", extrusor="2")
        self.post("/b/5/cargar", extrusor="1")
        self.assertEqual(self.c.get("/api/extrusores").get_json(), {"1": 5, "2": 3})

    def test_api_movimiento(self):
        r = self.c.post("/api/movimiento", json={"bobina": 3, "gramos": 14.18, "extrusor": 2,
                                                 "archivo": "refuerzo.3mf", "origen": "prueba_descuento"})
        self.assertEqual(r.status_code, 200)
        t = self.c.get("/b/3").get_data(as_text=True)
        self.assertIn("impresión · −14,18 g · E2 · refuerzo.3mf", t)
        self.assertEqual(self.sp.datos[3]["remaining_weight"], 859.46)      # no toca Spoolman
        self.assertEqual(self.c.post("/api/movimiento", json={"bobina": 999, "gramos": 1}).status_code, 404)
        self.assertEqual(self.c.post("/api/movimiento", json={"x": 1}).status_code, 400)
        self.c.post("/api/movimiento", json={"bobina": 3, "gramos": -14.18, "origen": "deshecho"})
        self.assertIn("+14,18 g devueltos", self.c.get("/b/3").get_data(as_text=True))

    def test_movimiento_no_deshacible_desde_pagina(self):
        self.entrar()
        self.c.post("/api/movimiento", json={"bobina": 3, "gramos": 1})
        self.assertNotIn(">Deshacer<", self.c.get("/b/3").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
