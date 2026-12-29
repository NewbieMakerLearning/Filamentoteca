"""Lectura de config_pagina.ini, común a la página y al puente."""
import configparser
import os
import secrets
from pathlib import Path

BASE = Path(__file__).resolve().parent


def ruta_config():
    if os.environ.get("PAGINA_CONFIG"):
        return Path(os.environ["PAGINA_CONFIG"])
    for nombre in ("config_pagina.ini", "config.ini"):   # config.ini: nombre antiguo (v1–v4)
        if (BASE / nombre).exists():
            return BASE / nombre
    return BASE / "config_pagina.ini"


def cargar_config(generar_token=False):
    ruta = ruta_config()
    cp = configparser.ConfigParser()
    if not cp.read(ruta, encoding="utf-8"):
        raise SystemExit(f"No existe {ruta}: copia config_pagina.ini.ejemplo y ejecuta generar_pin.py")
    datos = Path(cp.get("datos", "db", fallback=str(BASE / "data" / "pagina.db"))).parent
    cfg = {
        "spoolman_url": cp["spoolman"]["url"],
        "spoolman_web": cp["spoolman"].get("url_web", cp["spoolman"]["url"]),
        "pin_hash": cp["seguridad"]["pin_hash"],
        "clave": cp["seguridad"]["clave_sesion"],
        "dias_sesion": cp["seguridad"].getint("dias_sesion", 90),
        "db": cp.get("datos", "db", fallback=str(BASE / "data" / "pagina.db")),
        "purga_carga_g": cp.getfloat("datos", "purga_carga_g", fallback=0.3),
        "impresora_ip": cp.get("impresora", "ip", fallback="").strip(),
        "impresora_serie": cp.get("impresora", "numero_serie", fallback="").strip(),
        "impresora_codigo": cp.get("impresora", "codigo", fallback="").strip(),
        "intervalo_s": cp.getfloat("puente", "intervalo_s", fallback=2.0),
        "reserva_g": cp.getfloat("puente", "reserva_g", fallback=10.0),
        "token": cp.get("api", "token", fallback="").strip(),
        "umbral_compra_g": cp.getfloat("cajas", "umbral_compra_g", fallback=150.0),
        "umbral_bajo_g": cp.getfloat("cajas", "umbral_bajo_g", fallback=150.0),
        "umbral_retal_g": cp.getfloat("avisos", "umbral_retal_g", fallback=50.0),
        "aviso_boquilla_h": cp.getfloat("avisos", "aviso_boquilla_h", fallback=400.0),
    }
    if not cfg["token"]:
        ruta_t = datos / "token_api.txt"
        if generar_token:                       # solo la página lo crea (evita carreras con el puente)
            cfg["token"] = token_api(datos)
        elif ruta_t.exists():
            cfg["token"] = ruta_t.read_text(encoding="utf-8").strip()
    return cfg


def _num_ini(cp, clave):
    v = cp.get("coste", clave, fallback="").split("#")[0].split(";")[0].strip().replace(",", ".")
    if not v:
        return None
    try:
        return float(v)
    except ValueError:
        return None


def leer_coste(ruta=None):
    """v5.4: sección [coste] de config_pagina.ini. Se lee en cada laminado: cambiar un valor no pide reiniciar.
    Vacío o ausente = pendiente (None); desgaste ausente = 0."""
    cp = configparser.ConfigParser(inline_comment_prefixes=("#", ";"))
    try:
        cp.read(ruta or ruta_config(), encoding="utf-8")
    except configparser.Error:
        cp = configparser.ConfigParser()
    energia = _num_ini(cp, "energia_eur_kwh")
    imp = _num_ini(cp, "impuesto_electrico_pct") or 0.0
    iva = _num_ini(cp, "iva_pct") or 0.0
    return {
        "precio_kwh": None if energia is None else energia * (1 + imp / 100) * (1 + iva / 100),
        "potencia_w": _num_ini(cp, "potencia_media_w"),
        "desgaste_eur_h": _num_ini(cp, "desgaste_eur_h") or 0.0,
    }


def token_api(carpeta_datos):
    """Token para el vigilante: si no está en la configuración, se crea en data/token_api.txt."""
    ruta = Path(carpeta_datos) / "token_api.txt"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if not ruta.exists():
        ruta.write_text(secrets.token_hex(16), encoding="utf-8")
    return ruta.read_text(encoding="utf-8").strip()
