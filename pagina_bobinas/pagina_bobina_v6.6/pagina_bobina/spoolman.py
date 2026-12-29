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
            motivo = e.read().decode("utf-8", "replace")[:200] if e.code in (400, 422) else ""
            raise ErrorSpoolman(f"Spoolman respondió {e.code} en {ruta}" + (f": {motivo}" if motivo else ""))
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

    def campos(self, entidad="spool"):
        """Claves de los campos extra que existen en Spoolman. entidad: "spool" (bobina) o "filament"."""
        return {c.get("key") for c in (self._peticion("GET", f"/field/{entidad}") or [])}

    def crear_campo(self, clave, nombre, orden=0, tipo="text", entidad="spool", unidad=None):
        cuerpo = {"name": nombre, "field_type": tipo, "order": orden}
        if unidad:
            cuerpo["unit"] = unidad
        return self._peticion("POST", f"/field/{entidad}/{clave}", cuerpo)

    # v6.5: alta de bobinas
    def filamentos(self):
        return self._peticion("GET", "/filament") or []

    def fabricantes(self):
        return self._peticion("GET", "/vendor") or []

    def modificar_filamento(self, id_filamento, cambios):
        """PATCH de un filamento. "extra" sustituye el bloque entero."""
        return self._peticion("PATCH", f"/filament/{id_filamento}", cambios)

    def _crear(self, ruta, cuerpo):
        r = self._peticion("POST", ruta, cuerpo)
        if not r or "id" not in r:
            raise ErrorSpoolman(f"Spoolman no ha confirmado el alta en {ruta}")
        return r

    def crear_fabricante(self, nombre):
        return self._crear("/vendor", {"name": nombre})

    def crear_filamento(self, cuerpo):
        return self._crear("/filament", cuerpo)

    def crear_bobina(self, cuerpo):
        return self._crear("/spool", cuerpo)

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
