"""v6.5: alta de bobinas y de referencias desde la página, con Spoolman simulado por HTTP."""
import html
import json
import re
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import altas as al                          # noqa: E402
from app import crear_app                   # noqa: E402
from db import BaseDatos                    # noqa: E402
from seguridad import hash_pin              # noqa: E402
from spoolman_http import SpoolmanHTTP      # noqa: E402

NUEVA = {"marca": "Sunlu", "gama": "PLA Silk", "color": "Gold", "material": "pla", "nominal": "1000", "densidad": "",
         "hex": "#d4af37", "nombre": "", "grupo": "", "bruto": "1.185,2", "sin_abrir": "1", "ubicacion": "Bolsa"}


class PruebasV65(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = SpoolmanHTTP()
        self.s.campos_del_alta()
        self.s.poner_filamento(4, "Flashforge HS PLA Chocolate Brown", "Flashforge", "FF_HS_PLA")
        self.s.poner_filamento(24, "eSUN ePETG-Lite negro", "eSUN", "ESUN_EPETG_LITE", "PETG", 1.27)
        self.s.poner_filamento(28, "Smart Materials 3D ASA Ruby", "Smart Materials 3D", "SM3D_ASA", "ASA", 1.07)
        self.s.poner_filamento(16, "SUNLU PLA Matte White", "SUNLU", "SUNLU_PLA_MATTE")
        self.s.poner_bobina(2, 4, 1000, 162.8, archivada=True, usado=1000)
        self.s.poner_bobina(3, 16, 900, 182.9, "Caja F9", usado=100)
        self.s.poner_bobina(27, 24, 463.5, 170, "Caja F2", provisional=True)
        self.s.poner_bobina(31, 4, 1018, 163.4)
        self.dbp = str(Path(self.tmp.name) / "p.db")
        self.db = BaseDatos(self.dbp)
        self.app = crear_app({"spoolman_url": self.s.url, "spoolman_web": "http://s", "pin_hash": hash_pin("1234"),
                              "clave": "k", "dias_sesion": 90, "db": self.dbp, "purga_carga_g": 0.3, "token": "t"})
        self.c = self.app.test_client()
        self.c.post("/pin", data={"pin": "1234"})
        with self.c.session_transaction() as ses:
            ses["csrf"] = "abc"
        self.s.escrituras.clear()

    def tearDown(self):
        self.s.cerrar()
        self.tmp.cleanup()

    def post(self, cliente=None, **d):
        r = (cliente or self.c).post("/nueva/guardar", data={"csrf": "abc", **d})
        return r, html.unescape(r.get_data(as_text=True))

    def resumen(self, **d):
        """Primer envío; devuelve los campos ocultos del resumen, listos para confirmar."""
        r, h = self.post(**d)
        self.assertEqual(r.status_code, 200, h)
        self.assertIn("Revisa antes de guardar", h)
        return {**dict(re.findall(r'type="hidden" name="(\w+)" value="([^"]*)"', h)), "confirmar": "1"}, h

    def error(self, texto, **d):
        r, h = self.post(**d)
        self.assertEqual(r.status_code, 400)
        self.assertIn(texto, re.search(r'class="error"[^>]*>(.*?)</p>', h).group(1))
        self.assertEqual(self.s.escrituras, [])

    # -------------------------------------------------------- referencia existente
    def test_referencia_existente(self):
        campos, h = self.resumen(ref="4", bruto="1181,4,", ubicacion="Caja F5")
        self.assertEqual(self.s.escrituras, [])                     # el resumen no escribe
        self.assertIn("1 018,0 g", h)
        self.assertIn("#31", h)
        r, _ = self.post(**campos)
        self.assertEqual(r.location, "/nueva/hecha/32")
        b = self.s.spool[32]
        self.assertEqual((b["filament_id"], b["initial_weight"], b["used_weight"], b["spool_weight"], b["location"]),
                         (4, 1018.0, 0, 163.4, "Caja F5"))
        self.assertEqual(b["extra"], {"tara_provisional": "false"})  # sin n_pesaje: no choca con pesaje.csv
        self.assertEqual(self.s.escrituras, [("POST", "/spool")])
        self.assertIn("báscula 1 181,4 g − tara 163,4 g = 1 018,0 g → Caja F5", self.db.acciones(32)[0]["detalle"])
        h = self.c.get(r.location).get_data(as_text=True)
        self.assertNotIn("catalogo.csv", h)
        self.assertEqual(self.c.get("/api/cajas").get_json()["cajas"][4], {"c": 5, "b": 32, "cat": 4, "g": 1018, "a": 0})

    def test_lista_con_referencias_sin_bobinas(self):
        h = self.c.get("/nueva").get_data(as_text=True)
        self.assertIn("ASA Ruby", h)
        self.assertIn("ninguna", h)
        self.assertNotIn("Ruby", self.c.get("/nueva?q=petg").get_data(as_text=True))
        self.assertIn('href="/nueva"', self.c.get("/").get_data(as_text=True))
        self.assertEqual(self.c.get("/nueva/999").status_code, 404)

    def test_solo_cajas_libres(self):
        h = self.c.get("/nueva/4").get_data(as_text=True)
        self.assertNotIn(">Caja F9<", h)
        self.assertIn(">Caja F1<", h)
        self.error("Caja F9 ya está ocupada", ref="4", bruto="1181", ubicacion="Caja F9")
        self.error("Elige dónde", ref="4", bruto="1181", ubicacion="Caja F99")

    def test_caja_ocupada_entre_resumen_y_confirmar(self):
        campos, _ = self.resumen(ref="4", bruto="1181,4", ubicacion="Caja F5")
        self.s.poner_bobina(40, 4, 1000, 163.4, "Caja F5")
        r, h = self.post(**campos)
        self.assertEqual(r.status_code, 400)
        self.assertIn("ocupada", h)
        self.assertEqual(self.s.escrituras, [])

    def test_tara_cambiada_entre_resumen_y_confirmar(self):
        campos, _ = self.resumen(ref="4", bruto="1181,4", ubicacion="Bolsa")
        self.s.spool[31]["spool_weight"] = 165.0
        r, h = self.post(**campos)
        self.assertIn("han cambiado", h)
        self.assertEqual(self.s.escrituras, [])
        campos = {**dict(re.findall(r'type="hidden" name="(\w+)" value="([^"]*)"', h)), "confirmar": "1"}
        self.post(**campos)
        self.assertEqual(self.s.spool[32]["spool_weight"], 165.0)

    def test_pesos_malos(self):
        self.error("no es un peso", ref="4", bruto="abc", ubicacion="Bolsa")
        self.error("no llega al del carrete", ref="4", bruto="150", ubicacion="Bolsa")
        self.error("mayor que 0", ref="4", bruto="0", ubicacion="Bolsa")
        _, h = self.resumen(ref="4", bruto="1300", ubicacion="Bolsa")
        self.assertIn("Sale más filamento", h)

    # ------------------------------------------------------------------ taras
    def test_manda_la_tara_pesada_vacia(self):
        self.db.anotar(2, "acabada")
        _, h = self.resumen(ref="4", bruto="1181,4", ubicacion="Bolsa")
        self.assertIn("162,8 g", h)
        self.assertIn("bobina #2", h)

    def test_tara_provisional_del_grupo(self):
        self.assertIn('name="sin_abrir"', self.c.get("/nueva/24").get_data(as_text=True))
        self.assertNotIn('name="sin_abrir"', self.c.get("/nueva/4").get_data(as_text=True))
        campos, h = self.resumen(ref="24", bruto="700", ubicacion="Bolsa")          # empezada: vale la provisional
        self.assertEqual((campos["visto"]), "170.0|530.0|True")
        campos, h = self.resumen(ref="24", bruto="1182", ubicacion="Bolsa", sin_abrir="1")
        self.assertEqual((campos["visto"]), "182.0|1000.0|True")
        self.post(**campos)
        self.assertEqual(self.s.spool[32]["extra"]["tara_provisional"], "true")

    def test_sin_tara(self):
        self.error("No hay tara de este carrete", ref="28", bruto="900", ubicacion="Bolsa")
        self.error("imposible para un carrete", ref="28", bruto="1020", ubicacion="Bolsa", sin_abrir="1")
        self.error("imposible", ref="28", bruto="800", ubicacion="Bolsa", sin_abrir="1")
        _, h = self.resumen(ref="28", bruto="1090", ubicacion="Bolsa", sin_abrir="1")
        self.assertIn("Tara fuera de lo normal", h)

    def test_tara_calculada_se_corrige_al_acabar(self):
        campos, _ = self.resumen(ref="28", bruto="1200", ubicacion="Bolsa", sin_abrir="1")
        self.post(**campos)
        campos, _ = self.resumen(ref="28", bruto="1201", ubicacion="Bolsa", sin_abrir="1")
        self.post(**campos)
        self.c.post("/b/32/acabada", data={"csrf": "abc", "vacia": "180", "confirmar": "1", "aplicar_grupo": "1"})
        b = self.s.spool[33]
        self.assertEqual((b["spool_weight"], b["initial_weight"], b["extra"]["tara_provisional"]), (180.0, 1021.0, "false"))

    # ------------------------------------------------------- referencia nueva
    def test_referencia_nueva_carrete_nuevo(self):
        campos, h = self.resumen(**NUEVA)
        self.assertIn("SUNLU PLA Silk Gold", h)                      # respeta cómo está escrita la marca
        self.assertIn("la de tus otras referencias de PLA", h)
        self.assertEqual(self.s.escrituras, [])
        r, _ = self.post(**campos)
        self.assertEqual(self.s.escrituras, [("POST", "/filament"), ("POST", "/spool")])
        f = self.s.filament[29]
        self.assertEqual((f["name"], f["material"], f["density"], f["weight"], f["diameter"], f["color_hex"]),
                         ("SUNLU PLA Silk Gold", "PLA", 1.24, 1000.0, 1.75, "D4AF37"))
        self.assertEqual({k: json.loads(v) for k, v in f["extra"].items()},
                         {"id_catalogo": 29, "grupo_tara": "SUNLU_PLA_SILK", "umbral_compra": 150})
        self.assertEqual(self.s.vendor[f["vendor_id"]]["name"], "SUNLU")
        b = self.s.spool[32]
        self.assertEqual((b["filament_id"], b["spool_weight"], b["initial_weight"], b["extra"]["tara_provisional"]),
                         (29, 185.2, 1000.0, "true"))
        h = self.c.get(r.location).get_data(as_text=True)
        self.assertIn("29;PLA;FF_PLA_BASIC;SUNLU PLA Silk|Gold;SUNLU PLA Silk Gold", h)

    def test_mismo_carrete_que_otro_grupo(self):
        d = {**NUEVA, "gama": "PLA Matte", "color": "Bone"}
        self.error("elige su carrete en la lista", **d)
        campos, h = self.resumen(**{**d, "grupo": "SUNLU_PLA_MATTE", "sin_abrir": "", "bruto": "600"})
        r, _ = self.post(**campos)
        self.assertEqual(self.s.spool[32]["initial_weight"], 417.1)
        self.assertEqual(self.s.spool[32]["extra"]["tara_provisional"], "false")
        self.assertIn(";SUNLU_PLA_MATTE;", self.c.get(r.location).get_data(as_text=True))

    def test_fabricante_y_campos_que_faltan(self):
        self.s.field = {"spool": {}, "filament": {}}
        for t in (self.s.filament, self.s.spool, self.s.vendor):
            t.clear()
        campos, _ = self.resumen(**{**NUEVA, "marca": "Polymaker", "material": "PETG"})
        r, _ = self.post(**campos)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(set(self.s.field["filament"]), {"id_catalogo", "grupo_tara", "umbral_compra"})
        self.assertEqual(self.s.field["filament"]["umbral_compra"]["unit"], "g")
        self.assertEqual(self.s.filament[1]["density"], 1.27)
        self.assertEqual(self.s.vendor[1]["name"], "Polymaker")

    def test_datos_malos(self):
        for cambio, texto in (({"marca": " "}, "Falta la marca"), ({"gama": ""}, "Falta la gama"),
                              ({"densidad": "12,4"}, "Densidad imposible"), ({"densidad": "x"}, "Densidad"),
                              ({"material": "PPS"}, "Escribe la densidad"), ({"nominal": "1.000"}, "Peso nominal"),
                              ({"hex": "azul"}, "Código de color"), ({"grupo": "NADA"}, "ya no está"),
                              ({"nombre": "sunlu  pla matte WHITE"}, "ya existe"),
                              ({"sin_abrir": ""}, "No hay tara")):
            with self.subTest(cambio):
                self.error(texto, **{**NUEVA, **cambio})

    def test_id_catalogo_no_se_reutiliza(self):
        campos, _ = self.resumen(**NUEVA)
        self.post(**campos)
        self.s.spool.pop(32)
        self.s.filament.pop(29)                                      # borrada en Spoolman
        campos, _ = self.resumen(**{**NUEVA, "color": "Silver"})
        self.post(**campos)
        self.assertEqual(json.loads(self.s.filament[29]["extra"]["id_catalogo"]), 30)

    def test_nombre_con_html(self):
        _, h = self.post(**{**NUEVA, "color": "<b>x</b>"})
        r = self.c.post("/nueva/guardar", data={"csrf": "abc", **NUEVA, "color": "<b>x</b>"})
        self.assertNotIn("<b>x</b>", r.get_data(as_text=True))

    # -------------------------------------------------- dobles altas y cortes
    def test_doble_clic(self):
        campos, _ = self.resumen(**NUEVA)
        clientes = []
        for _ in range(4):
            c = self.app.test_client()
            with c.session_transaction() as ses:
                ses.update(csrf="abc", autorizado=True)
            clientes.append(c)
        res = []
        hilos = [threading.Thread(target=lambda c=c: res.append(self.post(c, **campos)[0].status_code)) for c in clientes]
        [t.start() for t in hilos]
        [t.join() for t in hilos]
        self.assertEqual(res, [302] * 4)
        self.assertEqual(self.s.escrituras, [("POST", "/filament"), ("POST", "/spool")])

    def test_corte_despues_de_guardar(self):
        for ruta in ("/spool", "/filament"):
            with self.subTest(ruta):
                self.s.escrituras.clear()
                campos, _ = self.resumen(**{**NUEVA, "gama": "PLA " + ruta[1:], "ubicacion": "Caja F1" + str(len(ruta) - 6 or 7)})
                self.s.cortar.add(ruta)
                r, h = self.post(**campos)
                self.assertEqual(r.status_code, 503)
                self.assertIn("no se repite", h)
                campos = {**dict(re.findall(r'type="hidden" name="(\w+)" value="([^"]*)"', h)), "confirmar": "1"}
                r, h = self.post(**campos)
                self.assertEqual(r.status_code, 302, h)
                self.assertEqual(self.s.escrituras, [("POST", "/filament"), ("POST", "/spool")])

    def test_fallo_sin_guardar(self):
        campos, _ = self.resumen(**NUEVA)
        self.s.rechazar.add("/spool")
        self.assertEqual(self.post(**campos)[0].status_code, 503)
        self.s.rechazar.clear()
        self.assertEqual(self.post(**campos)[0].status_code, 302)
        self.assertEqual((len(self.s.filament), len(self.s.spool)), (5, 5))

    def test_dos_bobinas_iguales_de_verdad(self):
        for n in (32, 33):
            campos, h = self.resumen(ref="4", bruto="1181,5", ubicacion="Bolsa")
            self.assertEqual("Ya hay una igual" in h, n == 33)
            self.assertEqual(self.post(**campos)[0].location, f"/nueva/hecha/{n}")

    def test_cambiar_datos_conserva_lo_escrito(self):
        campos, _ = self.resumen(**NUEVA)
        campos.pop("confirmar")
        _, h = self.post(volver="1", **campos)
        self.assertIn('value="PLA Silk"', h)
        self.assertRegex(h, r'name="sin_abrir" value="1" checked')
        self.assertNotIn('name="alta"', h)

    # ------------------------------------------------------------- seguridad
    def test_pin_y_csrf(self):
        otro = self.app.test_client()
        self.assertEqual(otro.get("/nueva").location, "/pin?siguiente=/nueva")
        self.assertEqual(self.post(otro, ref="4", bruto="1181", ubicacion="Bolsa")[0].status_code, 302)
        r = self.c.post("/nueva/guardar", data={"ref": "4", "bruto": "1181", "ubicacion": "Bolsa"})
        self.assertEqual(r.status_code, 400)
        r, _ = self.post(ref="4", bruto="1181", ubicacion="Bolsa", confirmar="1")     # sin pasar por el resumen
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.s.escrituras, [])

    def test_linea_nextion(self):
        def f(**k):
            return {"name": "X;Y", "material": "PLA", "extra": {"id_catalogo": "40", "grupo_tara": '"FF_HS_PLA"'}, **k}
        self.assertEqual(al.linea_nextion(f()), {"linea": "40;PLA;FF_PLA_HS;X Y;X Y", "prestada": ""})
        self.assertIsNone(al.linea_nextion(f(material="PA")))
        self.assertIsNone(al.linea_nextion(f(extra={})))
        self.assertEqual(al.nombre_corto("Smart Materials 3D PLA Matte Indian Orange"), "Smart|Materials 3D|PLA Matte")


if __name__ == "__main__":
    unittest.main()
