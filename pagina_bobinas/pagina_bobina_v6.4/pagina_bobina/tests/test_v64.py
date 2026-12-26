"""v6.4: pausa de la impresora y uso de las boquillas."""
import re
import unittest
from datetime import datetime, timedelta
from unittest import mock

from test_puente import ImpresoraFalsa, Puente, UNO, bob, crear_app, hash_pin, nucleo, tr
from test_v61 import BaseV61, K
import boquillas as bq             # noqa: E402  (test_puente añade la ruta)
import puente as mod_puente        # noqa: E402


class Reloj:
    """Hora simulada para el puente y los trabajos."""
    def __init__(self):
        self.t = datetime(2026, 12, 24, 10, 0, 0)

    def ahora(self):
        return self.t

    def time(self):
        return self.t.timestamp()


class BaseV64(BaseV61):
    def setUp(self):
        super().setUp()
        self.reloj = Reloj()
        for p in (mock.patch.object(tr, "ahora", self.reloj.ahora), mock.patch.object(mod_puente, "time", self.reloj)):
            p.start()
            self.addCleanup(p.stop)

    def pasos(self, tramos):
        """tramos: [(estado, metros al final, slot, segundos)], con una lectura cada 20 s."""
        p, cum = None, 0.0
        for st, fin, slot, seg in tramos:
            n = max(1, seg // 20)
            for i in range(1, n + 1):
                d = self.lectura(st, cum + (fin - cum) * i / n, slot, min(0.99, fin / K))
                if p is None:
                    p = Puente(self.db, self.sp, ImpresoraFalsa([d]))
                p.imp = ImpresoraFalsa([d])
                p.paso()
                self.reloj.t += timedelta(seconds=20)
            cum = fin
        return p


class PruebasPausa(BaseV64):
    def caso(self, final="completed", metros=K, pausa="pause"):
        self.declarar(E1=27, E2=40)
        id_t, _ = self.recibir(UNO)
        self.pasos([("printing", 0, 0, 20), ("printing", 0.6 * K, 1, 1200), ("printing", 0.7 * K, 2, 600),
                    ("pausing", 0.7 * K, 2, 20), (pausa, 0.7 * K, 2, 4200),
                    ("printing" if final == "completed" else "canceling", metros, 2, 600), (final, metros, 0, 20)])
        return id_t

    def test_pausa_larga_y_reanudada_es_un_solo_trabajo(self):
        id_t = self.caso()
        self.assertEqual(len(self.db.trabajos()), 1)
        t = self.db.trabajo(id_t)
        self.assertEqual((t["resultado"]["bloqueos"], t["resultado"]["avisos"]), ([], []))
        a, b = t["resultado"]["movimientos"]
        self.assertEqual((a["bobina"], a["tipo"], b["bobina"], b["tipo"]), (27, "agotar", 40, "uso"))
        self.assertAlmostEqual(a["g_medido"], 29.27 * 0.6, delta=0.15)     # una lectura cada 20 s
        self.assertAlmostEqual(a["g_medido"] + b["g"], 29.27, delta=0.02)
        s = t["seguimiento"]["s_slot"]                      # 70 min de pausa no cuentan
        self.assertAlmostEqual(s["1"], 1200, delta=25)
        self.assertAlmostEqual(s["2"], 1200, delta=45)

    def test_cancelada_tras_la_pausa_con_relevo_queda_bloqueada(self):
        t = self.db.trabajo(self.caso("cancel", 0.7 * K))
        self.assertEqual(t["estado"], "pendiente")
        self.assertIn("cancelada con varios extrusores", t["resultado"]["bloqueos"][0])
        self.assertEqual(self.sp.d[27]["remaining_weight"], 20.0)

    def test_cancelada_tras_la_pausa_con_una_bobina_descuenta_lo_impreso(self):
        self.cargar(E1=28)
        id_t, _ = self.recibir(UNO)
        self.pasos([("printing", 0, 0, 20), ("printing", 0.5 * K, 1, 600), ("pause", 0.5 * K, 1, 3600),
                    ("canceling", 0.5 * K, 1, 20), ("cancel", 0.5 * K, 0, 20)])
        t = self.db.trabajo(id_t)
        self.assertEqual(t["seguimiento"]["estado_final"], "cancel")
        self.assertEqual(t["estado"], "aplicado", t["resultado"])
        self.assertAlmostEqual(self.sp.d[28]["remaining_weight"], 1000 - 29.27 * 0.5, delta=0.05)

    def test_con_un_estado_desconocido_sigue_dandolo_por_perdido(self):
        id_t = self.caso(pausa="raro")                      # lo que pasaba con «pause» hasta la v6.3
        self.assertEqual(len(self.db.trabajos()), 2)
        self.assertEqual(self.db.trabajo(id_t)["resultado"]["bloqueos"], ["no se llegó a un estado final"])

    def test_los_huecos_no_suman_tiempo(self):
        self.cargar(E1=28)
        id_t, _ = self.recibir(UNO)
        p = self.pasos([("printing", 0, 0, 20), ("printing", 0.5 * K, 1, 600)])
        self.reloj.t += timedelta(hours=2)
        p.imp = ImpresoraFalsa([self.lectura("printing", 0.6 * K, 1, 0.6)])
        p.paso()
        self.assertLess(p.seg["s_slot"]["1"], 640)
        self.assertEqual(len(p.seg["huecos"]), 1)


class PruebasBoquillas(BaseV64):
    def setUp(self):
        super().setUp()
        self.cf = bob(50, 150, "Innovatefil ASA CF Natural Black", "ASA-CF", 1.10, 500.0)

    def trabajo(self, inicio, horas, metros, bobinas=None, nuevo=True, estado="aplicado"):
        """horas: {extrusor: h}. nuevo=False imita un trabajo anterior a la v6.4 (sin tiempo por extrusor)."""
        fin = datetime.fromisoformat(inicio) + timedelta(hours=sum(horas.values()))
        seg = {"inicio": inicio, "fin": fin.isoformat(), "metros_slot": {str(e): v for e, v in metros.items()}}
        if nuevo:
            seg["s_slot"] = {str(e): h * 3600 for e, h in horas.items()}
        b = bobinas or {1: self.sp.d[3], 2: self.sp.d[28]}
        return self.db.crear_trabajo(estado, "vigilante", seguimiento=seg, bobinas={str(e): x for e, x in b.items()})

    def html(self, ruta="/extrusores"):
        return self.c.get(ruta).get_data(as_text=True)

    def entrar(self):
        self.c.post("/pin", data={"pin": "1234"})
        self.csrf = re.search(r'name="csrf" value="([0-9a-f]+)"', self.html("/extrusores/1/boquilla")).group(1)

    def post(self, que, e=1, **k):
        return self.c.post(f"/extrusores/{e}/boquilla", data={"csrf": self.csrf, "que": que, **k}, follow_redirects=True)

    def test_tipos(self):
        casos = [("PLA", "SUNLU PLA Matte White", ("PLA mate", False)), ("PLA", "Flashforge PLA Pro negro", ("PLA", False)),
                 ("ASA-CF", "Innovatefil ASA CF Natural Black", ("ASA-CF", True)), ("PLA", "PLA Glow Green", ("PLA", True)),
                 ("PETG", "eSUN ePETG-Lite negro", ("PETG", False)), ("PA6-GF25", "Nylon", ("PA6-GF25", True)),
                 ("TPU", "Smartfil Flex 93A True Black", ("TPU", False))]
        for mat, nombre, sale in casos:
            self.assertEqual(bq.tipo_filamento({"material": mat, "name": nombre}), sale)
        self.assertEqual(bq.tipo_filamento({}), ("Sin bobina registrada", False))

    def test_suma_por_extrusor_y_tipo(self):
        self.trabajo("2026-12-12T18:00:00", {1: 2, 2: 1}, {1: 20.0, 2: 10.0})
        self.trabajo("2026-12-13T18:00:00", {1: 3}, {1: 30.0}, {1: self.cf}, estado="descartado")   # también gasta
        e1, e2, e3, _ = bq.resumen(self.db)
        g = nucleo.gramos_desde_metros
        self.assertAlmostEqual(e1["horas"], 5)
        self.assertAlmostEqual(e1["g"], g(20, 1.75, 1.24) + g(30, 1.75, 1.10))
        self.assertAlmostEqual(e1["abrasivo_g"], g(30, 1.75, 1.10))
        self.assertEqual([x["tipo"] for x in e1["tipos"]], ["ASA-CF", "PLA mate"])
        self.assertEqual((e2["tipos"][0]["tipo"], round(e2["horas"], 6), e3["horas"], e1["estimado"]), ("PETG", 1, 0, False))
        self.assertEqual(e1["desde"], "2026-12-12T18:00:00")

    def test_trabajos_anteriores_reparten_por_metros(self):
        self.trabajo("2026-12-12T18:00:00", {1: 4}, {1: 30.0, 2: 10.0}, nuevo=False)
        e1, e2 = bq.resumen(self.db)[:2]
        self.assertAlmostEqual(e1["horas"], 3)
        self.assertAlmostEqual(e2["horas"], 1)
        self.assertTrue(e1["estimado"])
        self.assertIn("Parte de las horas es estimada", self.html("/extrusores/1/boquilla"))

    def test_un_solo_extrusor_anterior_no_es_estimado(self):
        self.trabajo("2026-12-12T18:00:00", {1: 4}, {1: 30.0}, nuevo=False)
        self.assertEqual((bq.resumen(self.db)[0]["estimado"], round(bq.resumen(self.db)[0]["horas"], 6)), (False, 4))

    def test_cambiar_y_deshacer(self):
        self.trabajo("2026-12-12T18:00:00", {1: 60}, {1: 400.0})
        self.entrar()
        self.post("previas", previas="80,5")
        self.assertIn("140 h", self.html())
        h = self.post("cambiada").get_data(as_text=True)
        self.assertIn("La anterior duró 140 h", h)
        self.assertIn("Boquillas anteriores", h)
        self.assertNotIn("Horas anteriores al registro", h)
        e1, e2 = bq.resumen(self.db)[:2]
        self.assertEqual((e1["horas"], e1["g"], e1["total_h"], e2["original"]), (0, 0, 0, True))
        self.trabajo("2099-01-01T00:00:00", {1: 2}, {1: 10.0})
        self.assertAlmostEqual(bq.resumen(self.db)[0]["horas"], 2)
        self.assertIn("sigue con la boquilla anterior", self.post("deshacer").get_data(as_text=True))
        e1 = bq.resumen(self.db)[0]
        self.assertEqual((e1["original"], e1["previas"], e1["anteriores"]), (True, 80.5, []))
        self.assertAlmostEqual(e1["total_h"], 142.5)
        self.assertIn("No hay ningún cambio", self.post("deshacer").get_data(as_text=True))

    def test_aviso_y_sigue_bien(self):
        self.trabajo("2026-12-12T18:00:00", {1: 399, 2: 1}, {1: 1000.0, 2: 1.0})
        self.assertNotIn("Boquillas</h2>", self.html("/avisos"))
        self.entrar()
        self.post("previas", previas="1")
        h = self.html("/avisos")
        self.assertIn("Boquillas</h2>", h)
        self.assertIn("E1: 400 h", h)
        self.assertNotIn("E2: ", h)
        self.assertIn("REVISAR", self.html())
        self.post("revisada")
        self.assertNotIn("Boquillas</h2>", self.html("/avisos"))
        self.trabajo("2026-12-14T18:00:00", {1: 100}, {1: 10.0})
        self.assertIn("Boquillas</h2>", self.html("/avisos"))

    def test_limite_cero_no_avisa(self):
        self.trabajo("2026-12-12T18:00:00", {1: 900}, {1: 1000.0})
        self.assertFalse(bq.resumen(self.db, 0)[0]["avisa"])

    def test_seguridad_y_datos_malos(self):
        self.assertIn("/pin", self.c.post("/extrusores/1/boquilla", data={"que": "cambiada"}).headers["Location"])
        self.assertIsNone(self.db.ajuste("boquillas"))
        self.entrar()
        self.assertEqual(self.c.post("/extrusores/1/boquilla", data={"que": "cambiada"}).status_code, 400)
        self.assertEqual(self.post("otra").status_code, 400)
        self.assertEqual(self.c.get("/extrusores/5/boquilla").status_code, 404)
        self.assertIn("No se ha guardado", self.post("previas", previas="-3").get_data(as_text=True))
        self.assertEqual(self.html("/extrusores").count("Boquilla</a>"), 4)      # sin trabajos también carga

    def test_tiempo_en_el_detalle_del_trabajo(self):
        i = self.trabajo("2026-12-12T18:00:00", {1: 2, 2: 1}, {1: 20.0, 2: 10.0})
        self.assertIn("Tiempo por extrusor: E1 120 min · E2 60 min", self.html(f"/trabajos/{i}"))


if __name__ == "__main__":
    unittest.main()
