"""Cliente de la API local de la Creator 5 Pro (solo con 'Solo LAN' activado)."""
import json
import urllib.request


class ErrorImpresora(Exception):
    pass


class Impresora:
    def __init__(self, ip, serie, codigo, timeout=5):
        self.url = f"http://{ip}:8898/detail"
        self.cuerpo = json.dumps({"serialNumber": serie, "checkCode": codigo}).encode()
        self.timeout = timeout

    def detalle(self):
        req = urllib.request.Request(self.url, data=self.cuerpo, method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                d = json.loads(r.read().decode("utf-8"))
        except Exception as e:
            raise ErrorImpresora(f"la impresora no responde ({e})")
        if d.get("code") != 0:
            raise ErrorImpresora(f"{d.get('code')}: {d.get('message')} (¿'Solo LAN' activado?)")
        return d.get("detail", {})
