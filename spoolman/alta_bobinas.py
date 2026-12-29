"""Paso B: da de alta las bobinas en Spoolman a partir de taras.csv y pesaje.csv.

v3 (28-12-2026): solo para la carga inicial. Las bobinas que ya están en Spoolman no se tocan:
enseña en qué difieren y solo las cambia con --actualizar. Las bobinas nuevas se dan de alta en la
página de bobinas (v6.5), que no usa los CSV.
v2 (23-12-2026): la ubicación de pesaje.csv solo se usa al crear la bobina; después manda
la de Spoolman y este script no la cambia. Cajas F1–F20.

Uso:
    python alta_bobinas.py            -> modo prueba: calcula, valida y muestra lo que haría
    python alta_bobinas.py --aplicar  -> escribe en Spoolman y genera etiquetas_nfc.csv
    python alta_bobinas.py --actualizar            -> prueba, incluidos los cambios en bobinas que ya existen
    python alta_bobinas.py --aplicar --actualizar  -> además pone en las que ya existen la tara y la referencia de los CSV

Se puede ejecutar varias veces: identifica cada bobina por el campo extra
"n_pesaje" (la columna n de pesaje.csv) y no la duplica.
Las filas sin id_catalogo se ignoran; las que no tienen peso (o ubicación, si la
bobina aún no está en Spoolman) quedan pendientes y se avisan, sin bloquear el resto.
Solo usa la biblioteca estándar de Python. Significado de cada campo: glosario.md.
"""
import csv
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

SPOOLMAN = "http://TU_IP:7912/api/v1"      # IP de tu servidor
URL_PAGINA = "http://TU_IP:7913/b/{id}"        # página de bobinas; solo para etiquetas_nfc.csv

CARPETA = Path(__file__).parent
CSV_TARAS = CARPETA / "taras.csv"
CSV_PESAJE = CARPETA / "pesaje.csv"
CSV_ETIQUETAS = CARPETA / "etiquetas_nfc.csv"

METODOS = ("vacia", "nueva", "provisional")
TARA_MIN_G, TARA_MAX_G = 100, 350     # rango plausible (estimación): fuera de él, aviso
MARGEN_SOBRE_NOMINAL_G = 30           # neto > nominal + margen -> aviso
UBICACIONES = [f"Caja F{i}" for i in range(1, 21)] + ["Bolsa"]
UNICAS = {u for u in UBICACIONES if u.startswith("Caja")}  # una bobina como máximo

CAMPOS_EXTRA_BOBINA = {
    # clave: (nombre visible, tipo)
    "n_pesaje": ("Nº de pesaje", "integer"),
    "tara_provisional": ("Tara provisional", "boolean"),
}

# Nombres propios (CSV y código, en español) -> campos de la API de Spoolman.
# Es el único sitio donde aparecen los nombres de la API.
API = {
    "peso_inicial": "initial_weight",     # neto en el momento de pesar (g)
    "peso_bobina": "spool_weight",        # tara: bobina vacía (g)
    "peso_usado": "used_weight",          # consumido desde el alta (g)
    "peso_restante": "remaining_weight",  # lo calcula Spoolman: inicial - usado (g)
    "ubicacion": "location",
    "filamento": "filament_id",
}

APLICAR = "--aplicar" in sys.argv
ACTUALIZAR = "--actualizar" in sys.argv


# ---------------------------------------------------------------- API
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


def a_api(datos):
    """Traduce un dict con nombres propios a nombres de la API."""
    return {API.get(k, k): v for k, v in datos.items()}


def extra_valor(objeto, clave):
    """Los valores extra de Spoolman se guardan como texto JSON."""
    crudo = (objeto.get("extra") or {}).get(clave)
    return json.loads(crudo) if crudo is not None else None


# ---------------------------------------------------------------- CSV
def numero(texto):
    texto = (texto or "").strip().replace(",", ".")
    return float(texto) if texto else None


def leer(ruta):
    with open(ruta, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def calcular_taras(errores, avisos):
    """Devuelve {grupo: {tara, nominal, provisional}} de los grupos completos."""
    taras = {}
    for fila in leer(CSV_TARAS):
        grupo = fila["grupo_tara"].strip()
        metodo = (fila.get("metodo") or "").strip().lower()
        medido = numero(fila.get("peso_medido_g"))
        nominal = numero(fila.get("peso_nominal_g"))
        if not metodo and medido is None:
            continue                                   # grupo aún sin pesar
        if metodo not in METODOS:
            errores.append(f"taras.csv {grupo}: método '{metodo}' no válido ({' / '.join(METODOS)})")
            continue
        if medido is None:
            errores.append(f"taras.csv {grupo}: falta peso_medido_g")
            continue
        tara = medido - nominal if metodo == "nueva" else medido
        if not TARA_MIN_G <= tara <= TARA_MAX_G:
            avisos.append(f"taras.csv {grupo}: tara {tara:.0f} g fuera de {TARA_MIN_G}–{TARA_MAX_G} g; revisa el peso o el método")
        taras[grupo] = {"tara": round(tara, 1), "nominal": nominal,
                        "provisional": metodo == "provisional", "metodo": metodo}
    return taras


def normalizar_ubicacion(texto):
    t = " ".join((texto or "").split()).lower()
    for u in UBICACIONES:
        if t == u.lower() or t == u.lower().replace("caja ", ""):   # "caja f3" o "f3"
            return u
    return None


def leer_bobinas_spoolman():
    """Devuelve ({n_pesaje: bobina}, {caja: "#id"}). La ocupación solo cuenta las no archivadas."""
    por_n, ocupadas = {}, {}
    for s in api("GET", "/spool?allow_archived=true"):
        n = extra_valor(s, "n_pesaje")
        if n is not None:
            por_n[int(n)] = s
        ubicacion = normalizar_ubicacion(s.get("location"))
        if ubicacion in UNICAS and not s.get("archived"):
            ocupadas[ubicacion] = f"#{s['id']}"
    return por_n, ocupadas


def calcular_bobinas(taras, filamentos, actuales, ocupadas, errores, avisos):
    bobinas, pendientes = [], []
    ocupadas = dict(ocupadas)                          # se le suman las cajas de las bobinas nuevas
    for fila in leer(CSV_PESAJE):
        if not (fila.get("id_catalogo") or "").strip():
            continue                                   # fila libre
        n = int(fila["n"])
        idc = int(fila["id_catalogo"])
        grupo = fila["grupo_tara"].strip()
        etiqueta = f"n{n:>2} #{idc:>2} {fila['filamento']}"

        fil = filamentos.get(idc)
        if fil is None:
            errores.append(f"{etiqueta}: id_catalogo {idc} no existe en Spoolman (¿paso A hecho?)")
            continue
        grupo_spoolman = extra_valor(fil, "grupo_tara")
        if grupo_spoolman != grupo:
            errores.append(f"{etiqueta}: grupo_tara '{grupo}' no coincide con Spoolman '{grupo_spoolman}'")
            continue
        if fil["name"] != fila["filamento"].strip():
            avisos.append(f"{etiqueta}: el nombre no coincide con Spoolman ('{fil['name']}')")

        bruto = numero(fila.get("peso_bruto_g"))
        ubic_txt = (fila.get("ubicacion") or "").strip()
        previa = actuales.get(n)
        falta = [] if bruto is not None else ["peso_bruto_g"]
        if previa is None and not ubic_txt:
            falta.append("ubicacion")
        if grupo not in taras:
            falta.append(f"tara del grupo {grupo}")
        if falta:
            pendientes.append(f"{etiqueta}: falta {', '.join(falta)}")
            continue

        if previa is not None:                         # ya existe: manda la ubicación de Spoolman
            ubicacion = previa.get("location") or ""
            if ubicacion not in UBICACIONES and not previa.get("archived"):
                avisos.append(f"{etiqueta}: en Spoolman (#{previa['id']}) la ubicación es '{ubicacion}'; "
                              f"debe ser Caja F1…F20 o Bolsa, escrita igual. Cámbiala en la página de la bobina")
        else:
            ubicacion = normalizar_ubicacion(ubic_txt)
            if ubicacion is None:
                errores.append(f"{etiqueta}: ubicación '{ubic_txt}' no válida ({UBICACIONES[0]}…{UBICACIONES[-2]}, Bolsa)")
                continue
            if ubicacion in UNICAS:
                if ubicacion in ocupadas:
                    errores.append(f"{etiqueta}: {ubicacion} ya la ocupa {ocupadas[ubicacion]}")
                    continue
                ocupadas[ubicacion] = f"n{n}"

        t = taras[grupo]
        neto = round(bruto - t["tara"], 1)
        if neto < 0:
            errores.append(f"{etiqueta}: neto negativo ({neto} g = {bruto} − tara {t['tara']}); revisa bruto o tara")
            continue
        if neto > t["nominal"] + MARGEN_SOBRE_NOMINAL_G:
            avisos.append(f"{etiqueta}: neto {neto:.0f} g supera el nominal ({t['nominal']:.0f} g) en más de {MARGEN_SOBRE_NOMINAL_G} g")

        bobinas.append({"n": n, "etiqueta": etiqueta, "filamento": fil, "neto": neto,
                        "tara": t["tara"], "provisional": t["provisional"],
                        "ubicacion": ubicacion})
    return bobinas, pendientes


# ---------------------------------------------------------------- Spoolman
def asegurar_campos():
    print("Campos extra de bobina:")
    existentes = {c["key"] for c in api("GET", "/field/spool")}
    for clave, (nombre, tipo) in CAMPOS_EXTRA_BOBINA.items():
        if clave in existentes:
            print(f"  ya existe: {clave}")
        else:
            escribir("POST", f"/field/spool/{clave}", {"name": nombre, "field_type": tipo},
                     f"crear campo '{clave}' ({tipo})")


def sincronizar(bobinas, actuales):
    """Crea cada bobina; las que ya existen solo cambian con --actualizar. Devuelve [(bobina, id_spoolman)]."""
    resultado = []
    creadas = actualizadas = sin_cambios = distintas = 0
    for b in bobinas:
        extra = {"n_pesaje": json.dumps(b["n"]),
                 "tara_provisional": json.dumps(b["provisional"])}
        previa = actuales.get(b["n"])
        texto = f"{b['etiqueta']}: {b['neto']:.0f} g netos (tara {b['tara']:.0f}{' prov.' if b['provisional'] else ''}) → {b['ubicacion']}"

        if previa is None:
            cuerpo = a_api({"filamento": b["filamento"]["id"], "peso_inicial": b["neto"],
                            "peso_bobina": b["tara"], "peso_usado": 0,
                            "ubicacion": b["ubicacion"]})
            cuerpo["extra"] = extra
            r = escribir("POST", "/spool", cuerpo, f"crear      {texto}")
            resultado.append((b, r["id"] if r else None))
            creadas += 1
            continue

        cambios = {}
        if previa["filament"]["id"] != b["filamento"]["id"]:
            cambios["filamento"] = b["filamento"]["id"]
        if previa.get("spool_weight") != b["tara"]:
            cambios["peso_bobina"] = b["tara"]
        usado = previa.get("used_weight") or 0
        if previa.get("initial_weight") != b["neto"]:
            if usado == 0:
                cambios["peso_inicial"] = b["neto"]
            else:
                print(f"  [AVISO]   {b['etiqueta']}: ya tiene {usado:.0f} g consumidos; no se cambia el peso "
                      f"inicial. Para corregirlo, usa «Corregir con báscula» en la página de la bobina.")
        cuerpo = a_api(cambios)
        if extra_valor(previa, "tara_provisional") != b["provisional"]:
            cuerpo["extra"] = {**(previa.get("extra") or {}), **extra}
        if cuerpo and not ACTUALIZAR:
            print(f"  [NO SE TOCA] {b['etiqueta']}: en Spoolman (#{previa['id']}) es distinto: {', '.join(cambios) or 'tara provisional'}")
            distintas += 1
        elif cuerpo:
            escribir("PATCH", f"/spool/{previa['id']}", cuerpo,
                     f"actualizar {b['etiqueta']}: {', '.join(cambios) or 'tara provisional'}")
            actualizadas += 1
        else:
            sin_cambios += 1
        resultado.append((b, previa["id"]))

    print(f"\nResumen: {creadas} a crear, {actualizadas} a actualizar, {sin_cambios} sin cambios, "
          f"{distintas} distintas que no se tocan.")
    if distintas:
        print("Manda Spoolman. Para poner en ellas los datos de los CSV: --actualizar.")
    return resultado


def guardar_etiquetas(resultado):
    with open(CSV_ETIQUETAS, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["n", "id_bobina", "url", "filamento", "ubicacion"])
        for b, sid in sorted(resultado, key=lambda x: x[0]["n"]):
            w.writerow([b["n"], sid, URL_PAGINA.format(id=sid), b["filamento"]["name"], b["ubicacion"]])
    print(f"Lista para grabar las etiquetas: {CSV_ETIQUETAS.name} ({len(resultado)} bobinas)")


# ---------------------------------------------------------------- main
def main():
    print(f"Modo: {'APLICAR (escribe en Spoolman)' if APLICAR else 'PRUEBA (no escribe nada)'}")
    info = api("GET", "/info")
    print(f"Spoolman {info.get('version', '?')} en {SPOOLMAN}\n")

    filamentos = {}
    for fil in api("GET", "/filament"):
        idc = extra_valor(fil, "id_catalogo")
        if idc is not None:
            filamentos[int(idc)] = fil

    errores, avisos = [], []
    taras = calcular_taras(errores, avisos)
    print("Taras:")
    for g, t in taras.items():
        print(f"  {g:<20} {t['tara']:>6.1f} g  ({t['metodo']})")
    if not taras:
        print("  (ningún grupo pesado todavía)")

    actuales, ocupadas = leer_bobinas_spoolman()
    bobinas, pendientes = calcular_bobinas(taras, filamentos, actuales, ocupadas, errores, avisos)

    for titulo, lista in (("Pendientes (no se dan de alta)", pendientes),
                          ("Avisos", avisos), ("ERRORES", errores)):
        if lista:
            print(f"\n{titulo}:")
            for linea in lista:
                print(f"  - {linea}")

    if errores:
        sys.exit("\nHay errores: corrige los CSV y repite. No se ha escrito nada.")
    if not bobinas:
        sys.exit("\nNo hay ninguna bobina completa que dar de alta.")

    print()
    asegurar_campos()
    print("\nBobinas:")
    resultado = sincronizar(bobinas, actuales)

    if APLICAR:
        guardar_etiquetas(resultado)
    else:
        print("Nada se ha escrito. Revisa la lista y repite con --aplicar.")


if __name__ == "__main__":
    main()
