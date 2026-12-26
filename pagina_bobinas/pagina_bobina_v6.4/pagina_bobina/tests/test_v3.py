"""Pruebas de la v3: buscador, secado, bobina acabada, archivar, deshacer."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_paso2 import Paso2  # noqa: E402


class V3(Paso2):
    def ult(self, i):
        return self.db().ultima_accion(i)

    def deshacer(self, i):
        return self.post(f"/b/{i}/deshacer", accion=str(self.ult(i)["id"])).get_data(as_text=True)

    # --- versión y buscador
    def test_version_al_pie(self):
        self.assertIn("Página de bobina v", self.c.get("/").get_data(as_text=True))

    def test_buscador_servidor(self):
        t = self.c.get("/?q=matte black").get_data(as_text=True)
        self.assertIn('href="/b/5"', t)
        self.assertIn("SUNLU PLA Matte Black", t)
        self.assertNotIn('href="/b/3"', t)
        t = self.c.get("/?q=bolsa").get_data(as_text=True)
        self.assertIn("#25", t)
        self.assertNotIn('href="/b/5"', t)
        self.assertIn("Ninguna bobina coincide", self.c.get("/?q=zzz").get_data(as_text=True))
        self.assertIn("#5", self.c.get("/?q=sunlu caja").get_data(as_text=True))   # marca + ubicación
        self.assertIn("#25", self.c.get("/?q=%2325").get_data(as_text=True))       # por id

    # --- secado / vacío
    def test_secada_hoy_crea_campo_y_conserva_extra(self):
        self.entrar()
        self.assertNotIn("fecha_bolsa", self.sp.campos_spoolman)
        self.post("/b/4/fecha", cual="vacio")
        self.assertIn("fecha_bolsa", self.sp.campos_spoolman)          # creado al primer uso
        t = self.post("/b/4/fecha", cual="secado").get_data(as_text=True)
        self.assertIn("secada hoy", t)
        ex = self.sp.datos[4]["extra"]
        self.assertEqual(ex["n_pesaje"], "4")                 # no se pierde
        self.assertEqual(ex["tara_provisional"], "true")
        self.assertRegex(json.loads(ex["fecha_secado"]), r"\d{4}-\d\d-\d\d")
        self.assertIn("hace 0 días", self.c.get("/b/4").get_data(as_text=True))

    def test_deshacer_secado(self):
        self.entrar()
        self.post("/b/3/fecha", cual="secado")
        self.deshacer(3)
        self.assertEqual(json.loads(self.sp.datos[3]["extra"]["fecha_secado"]), "2026-12-08")

    # --- bobina acabada
    def test_acabada_previa_y_grupo(self):
        self.entrar()
        t = self.post("/b/3/acabada", vacia="180").get_data(as_text=True)
        self.assertIn("#4 SUNLU PLA Matte White", t)          # hermana con tara provisional
        self.assertIn("990,0 g", t)                           # 1000 − (180 − 170)
        self.assertFalse(self.sp.datos[3]["archived"])        # previa: nada escrito

    def test_acabada_confirmada_con_grupo(self):
        self.entrar()
        self.post("/b/3/cargar", extrusor="1")
        self.post("/b/3/acabada", vacia="180", confirmar="1", aplicar_grupo="1")
        b3, b4 = self.sp.datos[3], self.sp.datos[4]
        self.assertTrue(b3["archived"])
        self.assertEqual(b3["remaining_weight"], 0)
        self.assertEqual(b3["spool_weight"], 180)
        self.assertEqual(b3["extra"]["tara_provisional"], "false")
        self.assertIsNone(self.db().extrusor_de(3))
        self.assertEqual(b4["spool_weight"], 180)
        self.assertEqual(b4["initial_weight"], 990.0)
        self.assertEqual(b4["remaining_weight"], 990.0)
        self.assertEqual(b4["extra"]["tara_provisional"], "false")
        self.assertEqual(b4["extra"]["n_pesaje"], "4")
        # deshacer en la hermana y en la acabada
        self.deshacer(4)
        self.assertEqual((b4["spool_weight"], b4["remaining_weight"], b4["extra"]["tara_provisional"]),
                         (170.0, 1000.0, "true"))
        self.deshacer(3)
        self.assertFalse(b3["archived"])
        self.assertEqual(b3["spool_weight"], 170.0)
        self.assertAlmostEqual(b3["remaining_weight"], 859.16, places=2)

    def test_acabada_sin_aplicar_grupo(self):
        self.entrar()
        self.post("/b/3/acabada", vacia="180", confirmar="1")
        self.assertEqual(self.sp.datos[4]["spool_weight"], 170.0)

    def test_acabada_peso_raro(self):
        self.entrar()
        self.assertIn("Ese peso es raro", self.post("/b/3/acabada", vacia="20").get_data(as_text=True))
        self.post("/b/3/acabada", vacia="20", confirmar="1")
        self.assertFalse(self.sp.datos[3]["archived"])

    # --- archivar
    def test_archivar_y_deshacer(self):
        self.entrar()
        self.post("/b/5/cargar", extrusor="2")
        t = self.post("/b/5/archivar").get_data(as_text=True)
        self.assertIn("Sí, archivar", t)
        self.assertFalse(self.sp.datos[5]["archived"])
        self.post("/b/5/archivar", confirmar="1")
        self.assertTrue(self.sp.datos[5]["archived"])
        self.assertIsNone(self.db().extrusor_de(5))
        self.assertNotIn("#5 SUNLU", self.c.get("/").get_data(as_text=True))
        self.assertIn("solo se puede deshacer", self.c.get("/b/5").get_data(as_text=True))
        self.deshacer(5)
        self.assertFalse(self.sp.datos[5]["archived"])

    # --- deshacer
    def test_deshacer_carga_devuelve_purga_y_restaura_anterior(self):
        self.entrar()
        self.post("/b/3/cargar", extrusor="1")
        self.post("/b/5/cargar", extrusor="1")      # sustituye a 3
        self.deshacer(5)
        self.assertEqual(self.db().extrusor_de(3), 1)
        self.assertIsNone(self.db().extrusor_de(5))
        self.assertAlmostEqual(self.sp.datos[5]["remaining_weight"], 861.07, places=2)

    def test_deshacer_carga_vuelve_al_extrusor_anterior(self):
        self.entrar()
        self.post("/b/3/cargar", extrusor="1")
        self.post("/b/3/cargar", extrusor="3")
        self.deshacer(3)
        self.assertEqual(self.db().extrusor_de(3), 1)

    def test_deshacer_descarga(self):
        self.entrar()
        self.post("/b/3/cargar", extrusor="4")
        self.post("/b/3/descargar")
        self.deshacer(3)
        self.assertEqual(self.db().extrusor_de(3), 4)

    def test_deshacer_ubicacion(self):
        self.entrar()
        self.post("/b/25/ubicar", ubicacion="Caja F1")
        self.deshacer(25)
        self.assertEqual(self.sp.datos[25]["location"], "Bolsa")

    def test_deshacer_bascula_conserva_cambios_posteriores_ajenos(self):
        self.entrar()
        self.post("/b/3/bascula", bruto="1027.9", confirmar="1")     # 859,46 → 857,9
        self.sp.usar(3, 5.0)                                         # descuento del script después
        self.deshacer(3)
        self.assertAlmostEqual(self.sp.datos[3]["remaining_weight"], 859.46 - 5.0, places=2)

    def test_solo_la_ultima_y_una_vez(self):
        self.entrar()
        self.post("/b/25/ubicar", ubicacion="Caja F1")
        primera = self.ult(25)["id"]
        self.post("/b/25/fecha", cual="vacio")
        t = self.post("/b/25/deshacer", accion=str(primera)).get_data(as_text=True)
        self.assertIn("ya no se puede deshacer", t)
        self.deshacer(25)
        t = self.post("/b/25/deshacer", accion=str(self.ult(25)["id"])).get_data(as_text=True)
        self.assertIn("ya no se puede deshacer", t)
        self.assertNotIn(">Deshacer<", self.c.get("/b/25").get_data(as_text=True))

    def test_sustituida_no_deshacible(self):
        self.entrar()
        self.post("/b/3/cargar", extrusor="1")
        self.post("/b/5/cargar", extrusor="1")
        self.assertEqual(self.ult(3)["tipo"], "sustituida")
        self.assertNotIn(">Deshacer<", self.c.get("/b/3").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
