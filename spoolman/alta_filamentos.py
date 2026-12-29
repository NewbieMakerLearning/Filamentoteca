"""Paso A: da de alta fabricantes y filamentos en Spoolman a partir de filamentos.csv.

v2 (28-12-2026): solo para la carga inicial. Los filamentos que ya están en Spoolman no se tocan: enseña en qué
difieren y solo los cambia con --actualizar. Las referencias nuevas se dan de alta en la página de bobinas (v6.5).

Uso:
    python alta_filamentos.py            -> modo prueba: solo consulta y muestra lo que haría
    python alta_filamentos.py --aplicar  -> escribe en Spoolman
    python alta_filamentos.py --actualizar            -> prueba, incluidos los cambios en filamentos que ya existen
    python alta_filamentos.py --aplicar --actualizar  -> además pone en los que ya existen los datos del CSV

Se puede ejecutar varias veces: identifica cada filamento por el campo extra
"id_catalogo" y no lo duplica.
"umbral_compra" se escribe con 150 g solo si el filamento no lo tiene: si lo
cambias en Spoolman, el script no lo pisa. Significado de cada campo: glosario.md.
Solo usa la biblioteca estándar de Python.
"""
import csv
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

SPOOLMAN = "http://TU_IP:7912/api/v1"   # IP de tu servidor
CSV_FILAMENTOS = Path(__file__).with_name("filamentos.csv")
DIAMETRO = 1.75

CAMPOS_EXTRA = {
    # clave: (nombre visible, tipo)
    "id_catalogo": ("ID catálogo", "integer"),
    "grupo_tara": ("Grupo de tara", "text"),
    "umbral_compra": ("Umbral de compra", "integer"),
}
UNIDADES = {"umbral_compra": "g"}
UMBRAL_COMPRA_G = 150   # valor inicial; se puede cambiar por filamento en Spoolman y no se sobrescribe

APLICAR = "--aplicar" in sys.argv
ACTUALIZAR = "--actualizar" in sys.argv


def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(SPOOLMAN + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            txt = r.read().decode()
            return json.loads(txt) if txt else None
    except urllib.error.HTTPError as e:
        sys.exit(f"ERROR {e.code} en {method} {path}: {e.read().decode()}")
    except urllib.error.URLError as e:
        sys.exit(f"No se puede conectar con Spoolman ({SPOOLMAN}): {e.reason}")


def escribir(method, path, body, descripcion):
    """Escribe solo con --aplicar; en modo prueba solo lo anuncia."""
    print(("  [APLICAR] " if APLICAR else "  [PRUEBA]  ") + descripcion)
    if APLICAR:
        return api(method, path, body)
    return None


def leer_csv():
    with open(CSV_FILAMENTOS, encoding="utf-8-sig", newline="") as f:
        filas = list(csv.DictReader(f, delimiter=";"))
    for fila in filas:
        fila["id_catalogo"] = int(fila["id_catalogo"])
        fila["densidad"] = float(fila["densidad"].replace(",", "."))
        fila["peso_nominal_g"] = float(fila["peso_nominal_g"].replace(",", "."))
    ids = [f["id_catalogo"] for f in filas]
    if len(ids) != len(set(ids)):
        sys.exit("ERROR: hay id_catalogo repetidos en filamentos.csv")
    return filas


def main():
    print(f"Modo: {'APLICAR (escribe en Spoolman)' if APLICAR else 'PRUEBA (no escribe nada)'}")
    info = api("GET", "/info")
    print(f"Spoolman {info.get('version', '?')} en {SPOOLMAN}\n")

    filas = leer_csv()

    # 1. Campos extra de filamento
    print("Campos extra:")
    existentes = {c["key"] for c in api("GET", "/field/filament")}
    for clave, (nombre, tipo) in CAMPOS_EXTRA.items():
        if clave in existentes:
            print(f"  ya existe: {clave}")
        else:
            cuerpo_campo = {"name": nombre, "field_type": tipo}
            if clave in UNIDADES:
                cuerpo_campo["unit"] = UNIDADES[clave]
            escribir("POST", f"/field/filament/{clave}", cuerpo_campo,
                     f"crear campo '{clave}' ({tipo})")

    # 2. Fabricantes
    print("\nFabricantes:")
    vendors = {v["name"]: v["id"] for v in api("GET", "/vendor")}
    for nombre in sorted({f["fabricante"] for f in filas}):
        if nombre in vendors:
            print(f"  ya existe: {nombre}")
        else:
            r = escribir("POST", "/vendor", {"name": nombre}, f"crear fabricante '{nombre}'")
            vendors[nombre] = r["id"] if r else None

    # 3. Filamentos
    print("\nFilamentos:")
    actuales = {}
    for fil in api("GET", "/filament"):
        extra = fil.get("extra") or {}
        if "id_catalogo" in extra:
            actuales[int(json.loads(extra["id_catalogo"]))] = fil

    creados = actualizados = sin_cambios = distintos = 0
    for f in filas:
        cuerpo = {
            "name": f["nombre"],
            "vendor_id": vendors.get(f["fabricante"]),
            "material": f["material"],
            "density": f["densidad"],
            "diameter": DIAMETRO,
            "weight": f["peso_nominal_g"],
            "extra": {
                "id_catalogo": json.dumps(f["id_catalogo"]),
                "grupo_tara": json.dumps(f["grupo_tara"]),
            },
        }
        etiqueta = f"#{f['id_catalogo']:>2} {f['nombre']}"
        previo = actuales.get(f["id_catalogo"])
        if previo is None:
            cuerpo["extra"]["umbral_compra"] = json.dumps(UMBRAL_COMPRA_G)
            escribir("POST", "/filament", cuerpo, f"crear   {etiqueta}")
            creados += 1
            continue
        cambios = {k: v for k, v in cuerpo.items()
                   if k not in ("vendor_id", "extra") and previo.get(k) != v}
        if (previo.get("vendor") or {}).get("id") != cuerpo["vendor_id"]:
            cambios["vendor_id"] = cuerpo["vendor_id"]
        extra_previo = previo.get("extra") or {}
        if "umbral_compra" not in extra_previo:
            cuerpo["extra"]["umbral_compra"] = json.dumps(UMBRAL_COMPRA_G)   # solo si falta
        if any(extra_previo.get(k) != v for k, v in cuerpo["extra"].items()):
            cambios["extra"] = {**extra_previo, **cuerpo["extra"]}
        if cambios and not ACTUALIZAR:
            print(f"  [NO SE TOCA] {etiqueta}: en Spoolman (#{previo['id']}, «{previo['name']}») es distinto: {', '.join(cambios)}")
            distintos += 1
        elif cambios:
            escribir("PATCH", f"/filament/{previo['id']}", cambios,
                     f"actualizar {etiqueta}: {', '.join(cambios)}")
            actualizados += 1
        else:
            sin_cambios += 1

    print(f"\nResumen: {creados} a crear, {actualizados} a actualizar, {sin_cambios} sin cambios, "
          f"{distintos} distintos que no se tocan.")
    if distintos:
        print("Manda Spoolman. Para poner en ellos los datos del CSV: --actualizar.")
    if not APLICAR:
        print("Nada se ha escrito. Revisa la lista y repite con --aplicar.")


if __name__ == "__main__":
    main()
