#!/usr/bin/env python3
"""Crea o actualiza config_pagina.ini con el PIN cifrado (el PIN nunca se guarda en claro).

Uso:  python3 generar_pin.py
"""
import configparser
import getpass
import secrets
from pathlib import Path

from seguridad import hash_pin

AQUI = Path(__file__).resolve().parent
RUTA = AQUI / "config_pagina.ini"
ORIGEN = next(p for p in (RUTA, AQUI / "config.ini", AQUI / "config_pagina.ini.ejemplo") if p.exists())

cp = configparser.ConfigParser()
cp.read(ORIGEN, encoding="utf-8")
while True:
    pin = getpass.getpass("PIN nuevo (4 cifras): ")
    if len(pin) == 4 and pin.isdigit() and pin == getpass.getpass("Repite el PIN: "):
        break
    print("El PIN debe tener 4 cifras y coincidir. Vuelve a intentarlo.")
cp["seguridad"]["pin_hash"] = hash_pin(pin)
if not cp["seguridad"].get("clave_sesion"):
    cp["seguridad"]["clave_sesion"] = secrets.token_hex(32)
with open(RUTA, "w", encoding="utf-8") as f:
    cp.write(f)
print(f"Guardado en {RUTA}. Reinicia la página para aplicar el PIN nuevo: docker compose restart")
