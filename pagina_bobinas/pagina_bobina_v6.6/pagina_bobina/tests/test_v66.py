"""v6.6: catálogo de la pantalla de las cajas (/api/catalogo, /pantalla)."""
import csv
import html
import json
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pantalla as pt                       # noqa: E402
from app import crear_app                   # noqa: E402
from seguridad import hash_pin              # noqa: E402
from spoolman_http import SpoolmanHTTP      # noqa: E402

BUENO = {"familia": "PETG", "linea1": "Marca PA", "linea2": "Natural", "linea3": "", "hr_ok": "15", "hr_secar": "25",
         "secado_c": "80", "secado_h": "8", "confirmado": "1"}


class PruebasV66(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = SpoolmanHTTP()
        self.s.campos_del_alta()
        for i, n in ((9, "Blue Grey"), (10, "Grass Green"), (11, "Green")):
            self.s.poner_filamento(i, f"SUNLU PLA {n}", "SUNLU", "SUNLU_PLA")
        self.s.poner_filamento(26, "Flashforge ASA Basic blanco", "Flashforge", "FF_ASA_BASIC", "ASA", 1.07)
        self.s.poner_filamento(28, "Smart Materials 3D ASA Ruby", "Smart Materials 3D", "SM3D_ASA", "ASA", 1.07)
        self.s.poner_filamento(40, "Marca PA Natural", "Marca", "MARCA_PA", "PA", 1.14)
        self.s.poner_bobina(1, 9, 1000, 180, "Caja F1")
        self.app = crear_app({"spoolman_url": self.s.url, "spoolman_web": "http://s", "pin_hash": hash_pin("1234"),
                              "clave": "k", "dias_sesion": 90, "db": str(Path(self.tmp.name) / "p.db"),
                              "purga_carga_g": 0.3, "token": "t"})
        self.c = self.app.test_client()
        self.c.post("/pin", data={"pin": "1234"})
        with self.c.session_transaction() as ses:
            ses["csrf"] = "abc"
        self.s.escrituras.clear()

    def tearDown(self):
        self.s.cerrar()
        self.tmp.cleanup()

    def cat(self):
        r = self.c.get("/api/catalogo")
        self.assertEqual(r.status_code, 200)
        cab, cuerpo = r.get_data(as_text=True).split("\n", 1)
        v, crc, n = cab.split(";")
        self.assertEqual((v, int(n)), ("v1", cuerpo.count("\n")))
        self.assertEqual(crc, f"{zlib.crc32(cuerpo.encode()):08x}")
        return crc, {int(x.split(";")[0]): x for x in cuerpo.splitlines()}

    def post(self, i=40, **d):
        r = self.c.post(f"/pantalla/{i}", data={"csrf": "abc", **BUENO, **d})
        return r, html.unescape(r.get_data(as_text=True))

    def test_sin_escribir_en_spoolman_ya_hay_catalogo(self):
        _, x = self.cat()
        self.assertEqual(x[9], "9;PLA;30;40;50;6;1;SUNLU PLA|Blue Grey;SUNLU PLA Blue Grey")
        self.assertEqual(x[26], "26;ASA;20;30;80;0;1;FF ASA Basic|blanco;Flashforge ASA Basic blanco")
        self.assertEqual(x[28], "28;ASA;20;30;80;4;0;SM3D ASA Ruby;Smart Materials 3D ASA Ruby")
        self.assertNotIn(40, x)                     # PA: sin familia no sale
        self.assertEqual(self.s.escrituras, [])

    def test_crc_en_api_cajas_y_cambia_al_editar(self):
        crc, _ = self.cat()
        self.assertEqual(self.c.get("/api/cajas?f=txt").get_data(as_text=True).splitlines()[0], f"v1;{crc}")
        r, _ = self.post()
        self.assertEqual(r.status_code, 302)
        nuevo, x = self.cat()
        self.assertNotEqual(nuevo, crc)
        self.assertEqual(x[40], "40;PETG;15;25;80;8;1;Marca PA|Natural;Marca PA Natural")

    def test_guardar_conserva_los_otros_campos(self):
        antes = dict(self.s.filament[40]["extra"])
        self.post()
        despues = self.s.filament[40]["extra"]
        self.assertEqual({k: despues[k] for k in antes}, antes)
        self.assertEqual(json.loads(despues["hr_ok"]), 15)

    def test_datos_malos_no_se_guardan(self):
        for cambio, texto in (({"familia": "PA"}, "botón"), ({"hr_ok": "30"}, "mayor que"), ({"hr_ok": "x"}, "entero"),
                              ({"secado_c": "900"}, "entre 30 y 150"), ({"linea1": "日本"}, "no puede escribir"),
                              ({"linea1": "a;b"}, "no puede escribir"), ({"linea1": "x" * 16}, "caben 15"),
                              ({"linea1": "", "linea2": ""}, "nombre corto")):
            with self.subTest(cambio):
                r, h = self.post(**cambio)
                self.assertEqual(r.status_code, 400)
                self.assertIn(texto, h)
        self.assertEqual(self.s.escrituras, [])

    def test_pin_y_csrf(self):
        otro = self.app.test_client()
        self.assertEqual(otro.post("/pantalla/40", data=BUENO).status_code, 302)
        self.assertEqual(self.c.post("/pantalla/40", data={**BUENO, "csrf": "no"}).status_code, 400)
        self.assertEqual(otro.get("/pantalla").status_code, 200)
        self.assertEqual(self.s.escrituras, [])

    def test_paginas(self):
        h = html.unescape(self.c.get("/pantalla").get_data(as_text=True))
        self.assertLess(h.index("Marca PA Natural"), h.index("SUNLU PLA Green"))    # lo que falta, primero
        self.assertIn("falta rellenarla", h)
        self.assertIn("No hay valores para PA", html.unescape(self.c.get("/pantalla/40").get_data(as_text=True)))
        self.assertIn('value="Blue Grey"', self.c.get("/pantalla/9").get_data(as_text=True))
        self.assertEqual(self.c.get("/pantalla/999").status_code, 404)

    def test_extra_basura_no_rompe(self):
        self.s.filament[9]["extra"].update(hr_ok='"x"', hr_secar="5", pantalla_familia='"NADA"', secado_c="-4",
                                           pantalla_corto='"a;b|日|c"')
        self.assertEqual(self.cat()[1][9], "9;PLA;30;40;50;6;1;a b|c;SUNLU PLA Blue Grey")
        self.s.filament[10]["extra"]["id_catalogo"] = '"diez"'
        self.assertNotIn(10, self.cat()[1])

    def test_no_pasa_del_tope(self):
        fs = [{"id": i, "name": "N" * 55 + str(i), "material": "PLA", "extra": {"id_catalogo": str(i)}} for i in range(1, 300)]
        texto, _, fuera = pt.catalogo(fs)
        self.assertLessEqual(len(texto.encode()), pt.MAX_BYTES + 32)
        self.assertGreater(fuera, 0)
        self.assertEqual(texto.count("\n") - 1 + fuera, 299)

    def test_spoolman_caido(self):
        self.s.cerrar()
        self.assertEqual(self.c.get("/api/catalogo").status_code, 503)


if __name__ == "__main__":
    unittest.main()
