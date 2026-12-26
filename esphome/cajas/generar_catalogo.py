#!/usr/bin/env python3
"""Genera referencias.h y catalogo_opciones.yaml a partir de catalogo.csv.

Uso (en esta carpeta):  python generar_catalogo.py
Ejecutar después de cada cambio en catalogo.csv y antes de compilar.
"""
import csv
import re
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
FAMILIAS = {"PLA": "FAM_PLA", "PETG": "FAM_PETG", "ASA": "FAM_ASA", "ASA-CF": "FAM_ASACF", "TPU": "FAM_TPU"}
MAX_CORTO = 45      # txt_maxl de los componentes en la Nextion: 40 (+ margen por los "\r")
MAX_LINEAS = 3


def materiales_validos():
    texto = (AQUI / "materiales.h").read_text(encoding="utf-8")
    return set(re.findall(r"^\s*MAT_([A-Z0-9_]+),", texto, re.M)) - {"GEN_PLA", "GEN_PETG", "GEN_ASA", "GEN_ASACF", "GEN_TPU"}


def c_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', "'") + '"'


def yaml_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', "'") + '"'


def main():
    mats = materiales_validos()
    filas, errores, ids = [], [], set()
    with open(AQUI / "catalogo.csv", encoding="utf-8-sig", newline="") as f:
        lineas = [l for l in f if l.strip() and not l.lstrip().startswith("#")]
    for n, r in enumerate(csv.DictReader(lineas, delimiter=";"), start=2):
        r = {k.strip(): (v or "").strip() for k, v in r.items()}
        try:
            rid = int(r["id"])
        except ValueError:
            errores.append(f"fila {n}: id no numérico '{r['id']}'")
            continue
        if rid <= 0 or rid > 65535:
            errores.append(f"fila {n}: id fuera de rango (1–65535)")
        if rid in ids:
            errores.append(f"fila {n}: id {rid} repetido")
        ids.add(rid)
        if r["familia"] not in FAMILIAS:
            errores.append(f"fila {n}: familia '{r['familia']}' no válida ({', '.join(FAMILIAS)})")
        if r["material"] not in mats:
            errores.append(f"fila {n}: material '{r['material']}' no existe en materiales.h")
        if not r["corto"] or not r["completo"]:
            errores.append(f"fila {n}: falta el nombre corto o el completo")
        if len(r["corto"]) > MAX_CORTO:
            errores.append(f"fila {n}: nombre corto de {len(r['corto'])} caracteres (máx. {MAX_CORTO})")
        if r["corto"].count("|") + 1 > MAX_LINEAS:
            errores.append(f"fila {n}: nombre corto de más de {MAX_LINEAS} líneas")
        if "·" in r["completo"]:
            errores.append(f"fila {n}: el nombre completo no puede contener '·'")
        filas.append((rid, r))
    if errores:
        print("ERRORES en catalogo.csv:\n  " + "\n  ".join(errores))
        sys.exit(1)

    h = ["// GENERADO por generar_catalogo.py a partir de catalogo.csv. NO EDITAR A MANO.",
         "#pragma once", '#include "materiales.h"', "", "namespace cajas {", "",
         "static const Referencia CATALOGO[] = {"]
    for rid, r in filas:
        h.append(f"    {{{rid}, {FAMILIAS[r['familia']]}, MAT_{r['material']}, {c_str(r['corto'])}, {c_str(r['completo'])}}},")
    h += ["};", "static const int N_CATALOGO = sizeof(CATALOGO) / sizeof(CATALOGO[0]);", "", "}  // namespace cajas", ""]
    (AQUI / "referencias.h").write_text("\n".join(h), encoding="utf-8")

    # El formato de las opciones lo interpreta cajas.h: "Sin bobina" | "<id> · <completo>" | "Otro · <familia>"
    y = ["# GENERADO por generar_catalogo.py a partir de catalogo.csv. NO EDITAR A MANO.", "- " + yaml_str("Sin bobina")]
    y += ["- " + yaml_str(f"{rid} · {r['completo']}") for rid, r in filas]
    y += ["- " + yaml_str(f"Otro · {fam}") for fam in FAMILIAS]
    (AQUI / "catalogo_opciones.yaml").write_text("\n".join(y) + "\n", encoding="utf-8")

    por_fam = {}
    for _, r in filas:
        por_fam[r["familia"]] = por_fam.get(r["familia"], 0) + 1
    print(f"OK: {len(filas)} referencias ({', '.join(f'{k} {v}' for k, v in por_fam.items())}).")
    print("Generados referencias.h y catalogo_opciones.yaml.")


if __name__ == "__main__":
    main()
