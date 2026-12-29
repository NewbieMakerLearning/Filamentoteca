"""Spoolman simulado por HTTP: rechaza lo mismo que el real en lo que usa el alta (campos extra sin crear,
extra que no es texto JSON del tipo del campo, filamento o fabricante inexistente)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TIPOS = {"integer": int, "text": str, "boolean": bool}


class SpoolmanHTTP:
    def __init__(self):
        self.vendor, self.filament, self.spool = {}, {}, {}
        self.field = {"spool": {}, "filament": {}}
        self.escrituras = []            # (método, ruta)
        self.cortar = set()             # rutas que guardan el siguiente POST pero no contestan bien
        self.rechazar = set()           # rutas que fallan sin guardar
        yo = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _r(self, codigo, cuerpo):
                d = json.dumps(cuerpo).encode()
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(d)))
                self.end_headers()
                self.wfile.write(d)

            def _todo(self):
                n = int(self.headers.get("Content-Length") or 0)
                cuerpo = json.loads(self.rfile.read(n)) if n else None
                self._r(*yo.atender(self.command, self.path.removeprefix("/api/v1"), cuerpo))
            do_GET = do_POST = do_PATCH = do_PUT = _todo

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def cerrar(self):
        self.srv.shutdown()
        self.srv.server_close()

    # ---------------------------------------------------------------- datos
    def ver(self, tipo, i):
        o = dict(getattr(self, tipo)[i])
        if tipo == "filament":
            v = o.pop("vendor_id", None)
            if v:
                o["vendor"] = self.vendor[v]
        if tipo == "spool":
            o["filament"] = self.ver("filament", o.pop("filament_id"))
            o["remaining_weight"] = max(0, round(o["initial_weight"] - o["used_weight"], 2))
        return o

    def _mal(self, tipo, cuerpo):
        for k, x in (cuerpo.get("extra") or {}).items():
            if k not in self.field[tipo]:
                return f"Unknown extra field {k}."
            try:
                if type(json.loads(x)) is not TIPOS[self.field[tipo][k]["field_type"]]:
                    return f"Invalid extra field {k}"
            except (TypeError, ValueError):
                return f"Invalid extra field {k}"
        if "color_hex" in cuerpo and len(cuerpo["color_hex"]) not in (6, 8):
            return "color_hex"
        if tipo == "spool" and "filament_id" in cuerpo and cuerpo["filament_id"] not in self.filament:
            return "No filament"
        if tipo == "filament" and cuerpo.get("vendor_id") and cuerpo["vendor_id"] not in self.vendor:
            return "No vendor"
        return None

    def atender(self, metodo, ruta, cuerpo):
        ruta, _, consulta = ruta.partition("?")
        p = ruta.strip("/").split("/")
        if metodo != "GET":
            self.escrituras.append((metodo, ruta))
        if p == ["info"]:
            return 200, {"version": "simulado"}
        if metodo == "POST" and ruta in self.rechazar:
            return 500, {"message": "prueba"}
        if p[0] == "field":
            if metodo == "POST":
                self.field[p[1]][p[2]] = {"key": p[2], **cuerpo}
            return 200, list(self.field[p[1]].values())
        tipo, tabla = p[0], getattr(self, p[0])
        if metodo == "GET" and len(p) == 1:
            r = [self.ver(tipo, i) for i in tabla]
            return 200, r if tipo != "spool" or "allow_archived=true" in consulta else [x for x in r if not x["archived"]]
        if metodo == "POST":
            mal = self._mal(tipo, cuerpo)
            if mal:
                return 400, {"message": mal}
            i = max(tabla, default=0) + 1
            base = {"id": i, "extra": {}}
            if tipo == "spool":
                base.update(used_weight=0, archived=False, location=None)
            tabla[i] = {**base, **cuerpo}
            if ruta in self.cortar:
                self.cortar.discard(ruta)
                return 500, {"message": "corte tras guardar"}
            return 200, self.ver(tipo, i)
        i = int(p[1])
        if i not in tabla:
            return 404, {"message": "no"}
        if metodo == "PATCH":
            mal = self._mal(tipo, cuerpo)
            if mal:
                return 400, {"message": mal}
            tabla[i].update(cuerpo)
        if metodo == "PUT":
            tabla[i]["used_weight"] += cuerpo["use_weight"]
        return 200, self.ver(tipo, i)

    # ------------------------------------------------- datos de ejemplo
    def campos_del_alta(self):
        for e, k, t in (("spool", "n_pesaje", "integer"), ("spool", "tara_provisional", "boolean"),
                        ("filament", "id_catalogo", "integer"), ("filament", "grupo_tara", "text"),
                        ("filament", "umbral_compra", "integer")):
            self.field[e][k] = {"key": k, "name": k, "field_type": t}

    def poner_filamento(self, i, nombre, marca, grupo=None, material="PLA", densidad=1.24, peso=1000.0, idc=None, color=None):
        v = next((k for k, x in self.vendor.items() if x["name"] == marca), None)
        if v is None:
            v = len(self.vendor) + 1
            self.vendor[v] = {"id": v, "name": marca}
        ex = {"id_catalogo": json.dumps(idc or i), "umbral_compra": "150"}
        if grupo:
            ex["grupo_tara"] = json.dumps(grupo)
        self.filament[i] = {"id": i, "name": nombre, "vendor_id": v, "material": material, "density": densidad,
                            "diameter": 1.75, "weight": peso, "extra": ex, **({"color_hex": color} if color else {})}

    def poner_bobina(self, i, fil, inicial, tara, donde="Bolsa", provisional=False, usado=0, archivada=False, **ex):
        self.spool[i] = {"id": i, "filament_id": fil, "initial_weight": inicial, "used_weight": usado, "spool_weight": tara,
                         "location": donde, "archived": archivada,
                         "extra": {"tara_provisional": json.dumps(provisional), **{k: json.dumps(v) for k, v in ex.items()}}}
