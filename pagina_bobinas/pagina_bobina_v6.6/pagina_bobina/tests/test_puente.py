"""Pruebas del puente y de los trabajos con impresora y Spoolman simulados."""
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
import nucleo                      # noqa: E402
import trabajos as tr              # noqa: E402
from app import crear_app          # noqa: E402
from db import BaseDatos           # noqa: E402
from puente import Puente          # noqa: E402
from seguridad import hash_pin     # noqa: E402
from spoolman import ErrorSpoolman  # noqa: E402

TRES = (AQUI / "datos" / "tres_colores.3mf").read_bytes()   # E1 Ice Blue 0,85 g, E2 White 2,36, E3 Black 3,17; 2960 s
UNO = (AQUI / "datos" / "un_color.3mf").read_bytes()        # E1 eSUN ePETG-Lite negro 29,27 g / 9,58 m; 3088 s


def bob(i, fid, nombre, mat, dens, rest, inicial=1000.0, **extra):
    return {"id": i, "filament": {"id": fid, "name": nombre, "material": mat, "density": dens, "diameter": 1.75},
            "remaining_weight": rest, "initial_weight": inicial, "used_weight": round(inicial - rest, 2),
            "spool_weight": 170.0, "location": "Bolsa", "archived": False, "extra": dict(extra)}


class SpoolmanFalso:
    def __init__(self):
        self.d = {
            8: bob(8, 108, "Flashforge HS PLA+ Ice Blue", "PLA", 1.24, 932.45),
            3: bob(3, 103, "SUNLU PLA Matte White", "PLA", 1.24, 859.46),
            5: bob(5, 105, "SUNLU PLA Matte Black", "PLA", 1.24, 861.07),
            27: bob(27, 124, "eSUN ePETG-Lite negro", "PETG", 1.27, 433.03, 463.5, tara_provisional="true"),
            28: bob(28, 124, "eSUN ePETG-Lite negro", "PETG", 1.27, 1000.0),
        }
        self.caido = False

    def _c(self):
        if self.caido:
            raise ErrorSpoolman("Spoolman no responde (prueba)")

    def bobina(self, i):
        self._c()
        return dict(self.d[i], filament=dict(self.d[i]["filament"])) if i in self.d else None

    def bobinas(self):
        self._c()
        return [dict(b) for b in self.d.values() if not b["archived"]]

    def todas(self):
        self._c()
        return [dict(b) for b in self.d.values()]

    def usar(self, i, g):
        self._c()
        b = self.d[i]
        b["used_weight"] = round(b["used_weight"] + g, 2)
        b["remaining_weight"] = max(0, round(b["initial_weight"] - b["used_weight"], 2))   # como el real

    def modificar(self, i, cambios):
        self._c()
        b = self.d[i]
        b.update(cambios)
        if "used_weight" in cambios or "initial_weight" in cambios:
            b["remaining_weight"] = max(0, round(b["initial_weight"] - b["used_weight"], 2))   # como el real


def det(st, cum, slot=0, prog=0.0, et=2960, archivo="SnoppyWriter.3mf", slots=(1, 2, 3), mat=None):
    mat = mat or {}
    return {"status": st, "cumulativeFilament": cum, "printProgress": prog, "estimatedTime": et,
            "printFileName": archivo,
            "matlStationInfo": {"currentSlot": slot, "slotInfos": [
                {"slotId": i, "hasFilament": i in slots, "materialName": mat.get(i, "PLA") if i in slots else ""}
                for i in range(1, 5)]}}


class ImpresoraFalsa:
    def __init__(self, secuencia):
        self.sec, self.n = list(secuencia), 0

    def detalle(self):
        d = self.sec[min(self.n, len(self.sec) - 1)]
        self.n += 1
        if isinstance(d, Exception):
            raise d
        return d


def m(g, dens=1.24):     # gramos → metros con 1,75 mm
    return g / (nucleo.gramos_desde_metros(1, 1.75, dens))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dbp = str(Path(self.tmp.name) / "p.db")
        self.db = BaseDatos(self.dbp)
        self.sp = SpoolmanFalso()

    def tearDown(self):
        self.tmp.cleanup()

    def cargar(self, **e_b):
        for e, b in e_b.items():
            self.db.poner_carga(int(e[1:]), b)

    def recibir(self, datos, imp=None):
        return tr.recibir_laminado(self.db, self.sp, imp, datos, "x.3mf")

    def correr(self, secuencia):
        p = Puente(self.db, self.sp, ImpresoraFalsa(secuencia))
        for _ in range(len(secuencia) + 2):
            p.paso()
        return p


class PruebasPuente(Base):
    def secuencia_tres(self, final="completed", c0=2656.15):
        g = {1: 0.85, 2: 2.36, 3: 3.17}
        s = [det("ready", c0), det("unzipping", c0, et=786766), det("printing", c0)]
        c = c0
        for slot in (1, 2, 3):
            c += m(g[slot]) * 0.98
            s.append(det("printing", round(c, 4), slot, 0.3 * slot))
        s.append(det(final, round(c, 4), 0, 0.0 if final == "completed" else 0.5))
        return s

    def test_tres_colores_aplicado_automatico(self):
        self.cargar(E1=8, E2=3, E3=5)
        id_t, comp = self.recibir(TRES)
        self.assertEqual(comp["bloqueos"], [])
        self.correr(self.secuencia_tres())
        t = self.db.trabajo(id_t)
        self.assertEqual(t["estado"], "aplicado", t["resultado"])
        self.assertAlmostEqual(self.sp.d[8]["remaining_weight"], 932.45 - 0.85, places=2)
        self.assertAlmostEqual(self.sp.d[3]["remaining_weight"], 859.46 - 2.36, places=2)
        self.assertAlmostEqual(self.sp.d[5]["remaining_weight"], 861.07 - 3.17, places=2)
        self.assertEqual(sorted(t["seguimiento"]["slots_vistos"]), [1, 2, 3])
        self.assertIn("trabajo #", self.db.acciones(5)[0]["detalle"])

    def test_perfil_que_no_casa_queda_pendiente_y_se_aplica_a_mano(self):
        self.cargar(E1=3, E2=8, E3=5)          # bobinas cambiadas
        id_t, comp = self.recibir(TRES)
        self.assertTrue(comp["bloqueos"])
        self.correr(self.secuencia_tres())
        self.assertEqual(self.db.trabajo(id_t)["estado"], "pendiente")
        self.assertEqual(self.sp.d[8]["remaining_weight"], 932.45)
        self.assertEqual(tr.descartar(self.db, id_t), "descartado")

    def test_cancelada_varios_extrusores_pendiente(self):
        self.cargar(E1=8, E2=3, E3=5)
        id_t, _ = self.recibir(TRES)
        self.correr(self.secuencia_tres("cancel"))
        t = self.db.trabajo(id_t)
        self.assertEqual(t["estado"], "pendiente")
        self.assertTrue(any("cancelada" in b for b in t["resultado"]["bloqueos"]))

    def test_sin_consumo(self):
        self.cargar(E1=8, E2=3, E3=5)
        id_t, _ = self.recibir(TRES)
        c = 2656.15
        self.correr([det("ready", c), det("printing", c), det("canceling", c), det("cancel", c)])
        self.assertEqual(self.db.trabajo(id_t)["estado"], "sin_consumo")

    def test_un_color_completo_y_deshacer(self):
        self.cargar(E1=27)
        id_t, comp = self.recibir(UNO)
        c = 2646.63
        sec = [det("ready", c, et=3088, archivo="porta.3mf", slots=(1,), mat={1: "PETG"}),
               det("printing", c, et=3088, archivo="porta.3mf", slots=(1,), mat={1: "PETG"})]
        for i in range(1, 5):
            sec.append(det("printing", round(c + m(29.27, 1.27) * 0.994 * i / 4, 4), 1, i / 4, 3088, "porta.3mf", (1,), {1: "PETG"}))
        sec.append(det("completed", round(c + m(29.27, 1.27) * 0.994, 4), 0, 0, 3088, "porta.3mf", (1,), {1: "PETG"}))
        self.correr(sec)
        self.assertEqual(self.db.trabajo(id_t)["estado"], "aplicado")
        self.assertAlmostEqual(self.sp.d[27]["remaining_weight"], 433.03 - 29.27, places=2)
        estado, fallos = tr.deshacer(self.db, self.sp, id_t)
        self.assertEqual((estado, fallos), ("deshecho", []))
        self.assertAlmostEqual(self.sp.d[27]["remaining_weight"], 433.03, places=2)
        # reimpresión desde la pantalla, sin laminado nuevo
        self.correr(sec)
        ult = self.db.trabajos(1)[0]
        self.assertEqual((ult["origen"], ult["estado"]), ("reimpresion", "pendiente"))
        self.assertEqual(tr.aplicar(self.db, self.sp, ult["id"]), "aplicado")

    def test_relevo_por_laminador(self):
        self.sp.d[27].update(remaining_weight=10.0, used_weight=453.5)
        self.cargar(E1=27, E2=28)
        id_t, comp = self.recibir(UNO)
        self.assertTrue(any("relevo" in x for x in comp["info"]))
        c = 2646.63
        k = m(29.27, 1.27)
        sec = [det("printing", c, et=3088, archivo="p.3mf", slots=(1, 2), mat={1: "PETG", 2: "PETG"}),
               det("printing", round(c + k * 0.3, 4), 1, 0.3, 3088, "p.3mf", (1, 2), {1: "PETG", 2: "PETG"}),
               det("printing", round(c + k * 0.6, 4), 2, 0.6, 3088, "p.3mf", (1, 2), {1: "PETG", 2: "PETG"}),
               det("completed", round(c + k * 0.99, 4), 0, 0, 3088, "p.3mf", (1, 2), {1: "PETG", 2: "PETG"})]
        self.correr(sec)
        t = self.db.trabajo(id_t)
        self.assertEqual(t["estado"], "aplicado", t["resultado"])
        self.assertTrue(self.sp.d[27]["archived"])
        self.assertEqual(self.sp.d[27]["remaining_weight"], 0)
        self.assertAlmostEqual(self.sp.d[28]["remaining_weight"], 1000 - 19.27, places=2)

    def test_sin_laminado_estimado(self):
        self.cargar(E2=3)
        c = 2660.0
        k = m(14.0)
        self.correr([det("printing", c, et=1000, archivo="otra.3mf", slots=(2,)),
                     det("printing", round(c + k / 2, 4), 2, .5, 1000, "otra.3mf", (2,)),
                     det("completed", round(c + k, 4), 0, 0, 1000, "otra.3mf", (2,))])
        t = self.db.trabajos(1)[0]
        self.assertEqual((t["origen"], t["estado"]), ("sin_laminado", "pendiente"))
        self.assertAlmostEqual(t["resultado"]["movimientos"][0]["g"], 14.0, places=1)

    def test_reinicio_del_puente_retoma(self):
        self.cargar(E1=8, E2=3, E3=5)
        id_t, _ = self.recibir(TRES)
        sec = self.secuencia_tres()
        p = Puente(self.db, self.sp, ImpresoraFalsa(sec[:5]))
        for _ in range(5):
            p.paso()
        self.db.actualizar_trabajo(p.id_activo, seguimiento=p.seg)    # lo que guarda cada 30 s
        p2 = Puente(self.db, self.sp, ImpresoraFalsa(sec[5:]))         # reinicio
        self.assertEqual(p2.id_activo, id_t)
        for _ in range(4):
            p2.paso()
        self.assertEqual(self.db.trabajo(id_t)["estado"], "aplicado")

    def test_spoolman_caido_al_aplicar_queda_pendiente(self):
        self.cargar(E1=8, E2=3, E3=5)
        id_t, _ = self.recibir(TRES)
        sec = self.secuencia_tres()
        p = Puente(self.db, self.sp, ImpresoraFalsa(sec))
        for _ in range(len(sec) - 1):
            p.paso()
        self.sp.caido = True
        p.paso()             # error capturado en bucle(); aquí lo llama paso directamente
        self.sp.caido = False
        self.assertIn(self.db.trabajo(id_t)["estado"], ("pendiente", "imprimiendo"))

    def test_huecos_y_impresora_sin_respuesta(self):
        from impresora import ErrorImpresora
        self.cargar(E1=8, E2=3, E3=5)
        id_t, _ = self.recibir(TRES)
        sec = self.secuencia_tres()
        sec.insert(4, ErrorImpresora("sin red"))
        self.correr(sec)
        self.assertEqual(self.db.trabajo(id_t)["estado"], "aplicado")

    def test_laminado_caduca(self):
        id_t, _ = self.recibir(TRES)
        self.db.actualizar_trabajo(id_t, creado="2000-01-01T00:00:00")
        self.correr([det("ready", 1.0)])
        self.assertEqual(self.db.trabajo(id_t)["estado"], "caducado")


class PruebasPaginaTrabajos(Base):
    def setUp(self):
        super().setUp()
        cfg = {"spoolman_url": "x", "spoolman_web": "http://s", "pin_hash": hash_pin("1234"), "clave": "k",
               "dias_sesion": 90, "db": self.dbp, "purga_carga_g": 0.3, "token": "secreto",
               "carpeta_datos": self.tmp.name}
        self.app = crear_app(cfg, self.sp)
        self.c = self.app.test_client()

    def test_api_laminado_token(self):
        r = self.c.post("/api/laminado?nombre=x.3mf", data=TRES)
        self.assertEqual(r.status_code, 403)
        self.cargar(E1=8, E2=3, E3=5)
        r = self.c.post("/api/laminado?nombre=x.3mf", data=TRES, headers={"X-Token": "secreto"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["bloqueos"], [])
        self.assertEqual([p.name for p in Path(self.tmp.name).rglob("*.3mf")], [])   # v5.5: no se guarda en disco
        self.assertFalse((Path(self.tmp.name) / "laminados").exists())
        r = self.c.post("/api/laminado", data=b"no es un zip", headers={"X-Token": "secreto"})
        self.assertEqual(r.status_code, 400)

    def test_lista_y_acciones(self):
        self.cargar(E1=3, E2=8, E3=5)
        id_t, _ = self.recibir(TRES)
        Puente(self.db, self.sp, ImpresoraFalsa([])).paso  # noqa: B018
        PruebasPuente.correr(self, PruebasPuente.secuencia_tres(self))
        self.assertIn("1 pendiente", self.c.get("/").get_data(as_text=True))
        t = self.c.get(f"/trabajos/{id_t}").get_data(as_text=True)
        self.assertIn("PENDIENTE", t)
        self.assertIn("no corresponde", t)
        self.c.post("/pin", data={"pin": "1234"})
        import re
        csrf = re.search(r'name="csrf" value="([0-9a-f]+)"', self.c.get(f"/trabajos/{id_t}").get_data(as_text=True)).group(1)
        self.c.post(f"/trabajos/{id_t}/aplicar", data={"csrf": csrf})
        self.assertEqual(self.db.trabajo(id_t)["estado"], "aplicado")
        self.c.post(f"/trabajos/{id_t}/deshacer", data={"csrf": csrf})
        self.assertEqual(self.db.trabajo(id_t)["estado"], "deshecho")
        self.assertIn("Deshecho", self.c.get("/trabajos").get_data(as_text=True))
        r = self.c.post(f"/trabajos/{id_t}/aplicar", data={})
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
