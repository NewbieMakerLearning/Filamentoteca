"""Cliente mínimo de la API de Spoolman (biblioteca estándar)."""

import json
import urllib.error
import urllib.request


class ErrorSpoolman(Exception):
    pass


class Spoolman:
    def __init__(self, url, timeout=5):
        self.url = url.rstrip("/")
        self.timeout = timeout

    def _peticion(self, metodo, ruta, cuerpo=None):
        datos = json.dumps(cuerpo).encode("utf-8") if cuerpo is not None else None
        cab = {"Content-Type": "application/json"} if datos else {}
        req = urllib.request.Request(f"{self.url}/api/v1{ruta}", data=datos, method=metodo, headers=cab)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            raise ErrorSpoolman(f"Spoolman respondió {e.code} en {ruta}")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ErrorSpoolman(f"Spoolman no responde ({e})")

    def bobina(self, id_bobina):
        return self._peticion("GET", f"/spool/{id_bobina}")

    def bobinas(self):
        """Bobinas no archivadas."""
        return self._peticion("GET", "/spool") or []

    def todas(self):
        """Bobinas activas y archivadas."""
        return self._peticion("GET", "/spool?allow_archived=true") or []

    def modificar(self, id_bobina, cambios):
        """PATCH: solo los campos indicados (used_weight, location, archived...)."""
        return self._peticion("PATCH", f"/spool/{id_bobina}", cambios)

    def campos(self):
        """Claves de los campos extra de bobina que existen en Spoolman."""
        return {c.get("key") for c in (self._peticion("GET", "/field/spool") or [])}

    def crear_campo(self, clave, nombre, orden=0):
        return self._peticion("POST", f"/field/spool/{clave}",
                              {"name": nombre, "field_type": "text", "order": orden})

    def usar(self, id_bobina, gramos):
        """PUT /use: resta gramos de la bobina."""
        return self._peticion("PUT", f"/spool/{id_bobina}/use", {"use_weight": gramos})


def extra(objeto, campo, defecto=None):
    """Spoolman guarda los campos extra como texto JSON ('"2026-12-10"', 'true', '150')."""
    valor = (objeto.get("extra") or {}).get(campo)
    if valor is None:
        return defecto
    if isinstance(valor, str):
        try:
            return json.loads(valor)
        except ValueError:
            return valor
    return valor
