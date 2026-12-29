"""v6.1: relevo entre retales de referencias distintas, descuentos que no se repiten y laminado que llega tarde."""
import re
import unittest

from test_puente import Base, ImpresoraFalsa, Puente, UNO, bob, crear_app, det, hash_pin, m, nucleo, tr

GRIS, NEGRO = "#808080", "#101010"
K = m(29.27, 1.27)            # metros de un_color.3mf


class BaseV61(Base):
    def setUp(self):
        super().setUp()
        self.sp.d[27].update(remaining_weight=20.0, used_weight=443.5)
        self.sp.d[40] = bob(40, 140, "Otro PETG marron", "PETG", 1.27, 25.0)
        self.sp.d[41] = bob(41, 141, "Tercer PETG", "PETG", 1.31, 30.0)
        cfg = {"spoolman_url": "x", "spoolman_web": "http://s", "pin_hash": hash_pin("1234"), "clave": "k",
               "dias_sesion": 90, "db": self.dbp, "purga_carga_g": 0.3, "token": "secreto",
               "carpeta_datos": self.tmp.name}
        self.c = crear_app(cfg, self.sp).test_client()

    def lectura(self, st, metros, slot, prog=0.5, colores=None, slots=(1, 2, 3)):
        d = det(st, round(2646.63 + metros, 4), slot, prog, 3088, "p.3mf", slots, {1: "PETG", 2: "PETG", 3: "PETG"})
        for s in d["matlStationInfo"]["slotInfos"]:
            s["materialColor"] = (colores or {}).get(s["slotId"], GRIS)
        return d

    def declarar(self, **e_b):
        self.cargar(**e_b)
        self.db.poner_ajuste("retales", {"bobinas": {e[1:]: b for e, b in e_b.items()}, "fecha": "2026-01-01T00:00:00"})

    def imprimir(self, tramos, final="completed"):
        """tramos: [(slot, fracción acumulada)]"""
        sec = [self.lectura("printing", 0, 0, 0)]
        for slot, fr in tramos:
            sec += [self.lectura("printing", sec[-1]["cumulativeFilament"] - 2646.63, slot, fr),
                    self.lectura("printing", K * fr, slot, fr)]
        sec.append(self.lectura(final, K * tramos[-1][1], 0, 0 if final == "completed" else tramos[-1][1]))
        return self.correr(sec)


class PruebasRetales(BaseV61):
    def test_reparto_por_contador_y_deshacer(self):
        self.declarar(E1=27, E2=40)
        id_t, comp = self.recibir(UNO)
        self.assertEqual((comp["bloqueos"], comp["retales"], comp["reservas"]), ([], [1, 2], {"2": 1}))
        x = comp["extrusores"][0]
        self.assertEqual((x["resto_g"], x["suficiente"], x["reserva"]), (45.0, True, None))
        self.imprimir([(1, 0.6), (2, 0.99)])
        t = self.db.trabajo(id_t)
        self.assertEqual(t["estado"], "pendiente")              # el primero se revisa a mano
        self.assertEqual((t["resultado"]["bloqueos"], t["resultado"]["avisos"]), ([], []))
        a, b = t["resultado"]["movimientos"]
        self.assertEqual((a["bobina"], a["tipo"], b["bobina"], b["tipo"]), (27, "agotar", 40, "uso"))
        self.assertAlmostEqual(a["g_medido"], 29.27 * 0.6 / 0.99, delta=0.03)
        self.assertAlmostEqual(a["g_medido"] + b["g"], 29.27, delta=0.02)
        self.assertIsNone(self.db.ajuste("retales"))            # vale para una impresión
        self.assertEqual(tr.aplicar(self.db, self.sp, id_t), "aplicado")
        self.assertEqual((self.sp.d[27]["remaining_weight"], self.sp.d[27]["archived"]), (0, False))
        self.assertAlmostEqual(self.sp.d[40]["remaining_weight"], 25 - b["g"], places=2)
        self.assertIn("retal agotado", self.c.get(f"/trabajos/{id_t}").get_data(as_text=True))
        self.assertIn("29,3 g", self.c.get("/trabajos").get_data(as_text=True))
        self.assertEqual(tr.deshacer(self.db, self.sp, id_t), ("deshecho", []))
        self.assertAlmostEqual(self.sp.d[27]["remaining_weight"], 20.0, places=2)
        self.assertAlmostEqual(self.sp.d[40]["remaining_weight"], 25.0, places=2)

    def test_el_segundo_relevo_ya_es_automatico(self):
        self.declarar(E1=27, E2=40)
        self.db.crear_trabajo("aplicado", "vigilante", resultado={"relevo_retales": True})
        id_t, _ = self.recibir(UNO)
        self.imprimir([(1, 0.6), (2, 0.99)])
        self.assertEqual(self.db.trabajo(id_t)["estado"], "aplicado")

    def test_tres_retales_y_densidad(self):
        self.declarar(E1=27, E2=40, E3=41)
        id_t, _ = self.recibir(UNO)
        self.imprimir([(1, 0.3), (2, 0.6), (3, 1.0)])
        movs = self.db.trabajo(id_t)["resultado"]["movimientos"]
        self.assertEqual([(x["bobina"], x["tipo"]) for x in movs], [(27, "agotar"), (40, "agotar"), (41, "uso")])
        self.assertAlmostEqual(movs[2]["g"], 29.27 * 0.4 * 1.31 / 1.27, delta=0.05)

    def test_relevo_en_orden_inverso(self):
        self.declarar(E1=27, E2=40, E3=41)
        id_t, _ = self.recibir(UNO)
        self.imprimir([(1, 0.3), (3, 0.6), (2, 1.0)])
        movs = self.db.trabajo(id_t)["resultado"]["movimientos"]
        self.assertEqual([(x["bobina"], x["tipo"]) for x in movs], [(27, "agotar"), (41, "agotar"), (40, "uso")])

    def test_sin_relevo_descuenta_normal(self):
        self.sp.d[27].update(remaining_weight=60.0, used_weight=403.5)
        self.declarar(E1=27, E2=40)
        id_t, _ = self.recibir(UNO)
        self.imprimir([(1, 1.0)])
        self.assertEqual(self.db.trabajo(id_t)["estado"], "aplicado")
        self.assertAlmostEqual(self.sp.d[27]["remaining_weight"], 60 - 29.27, places=2)
        self.assertEqual(self.sp.d[40]["remaining_weight"], 25.0)

    def test_color_distinto_y_falta(self):
        self.declarar(E1=27, E2=40)
        self.sp.d[40].update(remaining_weight=5.0, used_weight=995.0)
        imp = ImpresoraFalsa([self.lectura("ready", 0, 0, colores={2: NEGRO})])
        _, comp = self.recibir(UNO, imp)
        self.assertTrue(any("no hará el relevo a E2: color distinto" in x for x in comp["avisos"]), comp["avisos"])
        self.assertTrue(any("FALTA FILAMENTO en los retales" in x for x in comp["avisos"]))
        self.assertFalse(comp["extrusores"][0]["suficiente"])

    def test_hueco_y_cancelada_no_reparten(self):
        for caso in ("hueco", "cancel"):
            with self.subTest(caso):
                self.declarar(E1=27, E2=40)
                id_t, comp = self.recibir(UNO)
                if caso == "cancel":
                    self.imprimir([(1, 0.3), (2, 0.6)], "cancel")
                    self.assertIsNotNone(self.db.ajuste("retales"))
                else:
                    seg = {"estado_final": "completed", "cum_inicio": 0, "cum_fin": K, "slots_vistos": [1, 2],
                           "metros_slot": {"1": K / 2, "2": K / 2}, "huecos": [{"segundos": 90}]}
                    res = nucleo.calcular(self.db.trabajo(id_t)["laminado"],
                                          tr.bobinas_cargadas(self.db, self.sp), comp, seg)
                    self.db.actualizar_trabajo(id_t, estado="pendiente", resultado=res)
                r = self.db.trabajo(id_t)["resultado"]
                self.assertTrue(r["bloqueos"])
                self.assertEqual(r["movimientos"], [])

    def test_cambio_de_bobina_invalida_la_declaracion(self):
        self.declarar(E1=27, E2=40)
        self.db.poner_carga(2, 41)
        _, comp = self.recibir(UNO)
        self.assertEqual(comp["retales"], [])
        self.assertTrue(any("vuelve a declararlos" in x for x in comp["avisos"]))

    def test_pagina(self):
        self.cargar(E1=27, E2=40, E3=3)
        self.assertEqual(self.c.post("/extrusores/retales", data={"retal": ["1", "2"]}).status_code, 302)
        self.assertIsNone(self.db.ajuste("retales"))            # sin PIN no
        self.c.post("/pin", data={"pin": "1234"})
        csrf = re.search(r'name="csrf" value="([0-9a-f]+)"', self.c.get("/extrusores").get_data(as_text=True)).group(1)

        def enviar(**d):
            return self.c.post("/extrusores/retales", data={"csrf": csrf, **d}, follow_redirects=True).get_data(as_text=True)
        self.assertEqual(self.c.post("/extrusores/retales", data={"retal": ["1", "2"]}).status_code, 400)
        self.assertIn("al menos dos", enviar(retal=["1"]))
        self.assertIn("mismo material", enviar(retal=["1", "3"]))
        self.assertIn("Declarados: E1 + E2", enviar(retal=["1", "2"]))
        self.assertEqual(self.db.ajuste("retales")["bobinas"], {"1": 27, "2": 40})
        self.assertNotIn("Declarados:", enviar(quitar="1"))


class PruebasFallos(BaseV61):
    def test_no_repite_el_descuento_al_pasar_de_cero(self):
        """Trabajo #40 real del 23-12-2026: 88,84 g sobre 21,4 g se descontaron tres veces."""
        self.cargar(E1=27)
        id_t, _ = self.recibir(UNO)
        self.imprimir([(1, 1.0)])
        self.assertEqual(self.db.trabajo(id_t)["estado"], "pendiente")
        for _ in range(3):
            self.assertEqual(tr.aplicar(self.db, self.sp, id_t), "aplicado")
        self.assertAlmostEqual(self.sp.d[27]["used_weight"], 443.5 + 29.27, places=2)

    def test_reintento_solo_lo_que_falta(self):
        self.declarar(E1=27, E2=40)
        id_t, _ = self.recibir(UNO)
        self.imprimir([(1, 0.5), (2, 1.0)])
        g = self.db.trabajo(id_t)["resultado"]["movimientos"][1]["g"]
        usar = self.sp.usar
        self.sp.usar = lambda *a: (_ for _ in ()).throw(RuntimeError("corte"))
        self.assertEqual(tr.aplicar(self.db, self.sp, id_t), "pendiente")
        self.sp.usar = usar
        self.assertEqual(tr.aplicar(self.db, self.sp, id_t), "aplicado")
        self.assertAlmostEqual(self.sp.d[40]["remaining_weight"], 25 - g, places=2)
        tr.deshacer(self.db, self.sp, id_t)
        self.assertAlmostEqual(self.sp.d[27]["remaining_weight"], 20.0, places=2)

    def test_laminado_que_llega_tarde(self):
        self.sp.d[27].update(remaining_weight=400.0, used_weight=63.5)
        self.cargar(E1=27)
        viejo = self.db.crear_trabajo("caducado", "vigilante", archivo="p.3mf",
                                      laminado={"huella": "z", "prediccion_s": 9999, "filamentos": []})
        sec = [self.lectura("printing", 0, 0, 0)] + [self.lectura("printing", K * f, 1, f) for f in (.01, .5, 1)] + \
              [self.lectura("completed", K, 0, 0)]
        p = Puente(self.db, self.sp, ImpresoraFalsa(sec))
        p.paso()
        primero = p.id_activo
        self.assertEqual(self.db.trabajo(primero)["origen"], "reimpresion")
        id_t, _ = self.recibir(UNO)
        for _ in range(4):
            p.paso()
        self.assertEqual(self.db.trabajo(primero)["estado"], "descartado")
        self.assertEqual(self.db.trabajo(id_t)["estado"], "aplicado", self.db.trabajo(id_t)["resultado"])
        self.assertAlmostEqual(self.sp.d[27]["remaining_weight"], 400 - 29.27, places=2)
        self.assertNotEqual(viejo, primero)


if __name__ == "__main__":
    unittest.main()
