"""v6.5: alta de bobinas y de referencias nuevas desde la página.

Spoolman manda: las taras, los grupos y las referencias salen de lo que ya hay en él, no de los CSV.
Aquí están los cálculos, las comprobaciones y la escritura; las rutas están en app.py.
"""
import json
import re
import threading
import unicodedata
from collections import Counter

from spoolman import ErrorSpoolman, extra

DIAMETRO = 1.75
TARA_MIN_G, TARA_MAX_G = 100, 350      # rango habitual: fuera de él, aviso
TARA_TOPE_G = (50, 400)                # fuera de aquí no se guarda (igual que «Bobina acabada»)
MARGEN_SOBRE_NOMINAL_G = 30            # neto > nominal + margen → aviso
DENSIDADES = {"PLA": 1.24, "PETG": 1.27, "ASA": 1.07, "ABS": 1.04, "TPU": 1.21, "ASA-CF": 1.10}  # si no hay otra igual

CAMPOS_FILAMENTO = {                   # clave: (nombre visible, tipo, unidad)
    "id_catalogo": ("ID catálogo", "integer", None),
    "grupo_tara": ("Grupo de tara", "text", None),
    "umbral_compra": ("Umbral de compra", "integer", "g"),
}
CAMPOS_BOBINA = {"tara_provisional": ("Tara provisional", "boolean", None)}

# Pantalla de las cajas: claves de materiales.h (firmware)
CLAVES_NEXTION = {"FF_PLA_BASIC", "FF_PLA_PRO", "FF_PLA_HS", "FF_HS_PLA_PLUS", "SUNLU_PLA", "SUNLU_PLA_PLUS",
                  "SUNLU_PLA_PLUS2", "SUNLU_PLA_MATTE", "SM3D_PLA_MATTE", "ESUN_EPETG_LITE", "SUNLU_PETG",
                  "FF_ASA_BASIC", "SM3D_ASA", "INNOVATEFIL_ASA_CF", "SMARTFIL_FLEX_93A"}
GRUPO_A_CLAVE = {"FF_HS_PLA": "FF_PLA_HS", "SMARTFIL_TPU": "SMARTFIL_FLEX_93A"}      # las que no se llaman igual
CLAVE_FAMILIA = {"PLA": "FF_PLA_BASIC", "PETG": "SUNLU_PETG", "ASA": "FF_ASA_BASIC",
                 "ASA-CF": "INNOVATEFIL_ASA_CF", "TPU": "SMARTFIL_FLEX_93A"}

CERROJO = threading.Lock()             # la página es un solo proceso con varios hilos: un alta cada vez


def simple(texto):
    """Sin tildes, mayúsculas ni espacios sobrantes: para comparar nombres."""
    t = unicodedata.normalize("NFKD", " ".join((texto or "").split()).lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def clave_grupo(marca, gama):
    t = simple(f"{marca} {gama}").upper().replace("+", " PLUS")
    return re.sub(r"[^A-Z0-9]+", "_", t).strip("_")


def es_provisional(b):
    return extra(b, "tara_provisional") in (True, "true")


# ------------------------------------------------------------------- taras
def taras(bobinas, cierres):
    """({grupo: tara}, {id de filamento sin grupo: tara}); tara = {"g", "medida", "de": id de bobina}.
    Por orden: la última medida con el carrete vacío («Bobina acabada»), la de la bobina más reciente
    con tara no provisional y, si no hay otra, la provisional más reciente."""
    mejores = {}
    for b in bobinas:
        g = b.get("spool_weight")
        if not g:
            continue
        fil = b.get("filament") or {}
        grupo = extra(fil, "grupo_tara")
        clave = ("grupo", grupo) if grupo else ("filamento", fil.get("id"))
        medida = not es_provisional(b)
        cierre = cierres.get(b["id"]) or {}
        vacia = medida and cierre.get("tipo") == "acabada"
        orden = (2 if vacia else 1 if medida else 0, cierre.get("fecha", "") if vacia else "", b["id"])
        if clave not in mejores or orden > mejores[clave][0]:
            mejores[clave] = (orden, {"g": float(g), "medida": medida, "de": b["id"]})
    por_grupo = {k: v for (t, k), (_, v) in mejores.items() if t == "grupo"}
    return por_grupo, {k: v for (t, k), (_, v) in mejores.items() if t == "filamento"}


def grupos(filamentos, por_grupo):
    """Grupos de tara de Spoolman, para elegir carrete: [{"clave", "tara", "ejemplo"}]."""
    vistos = {}
    for f in sorted(filamentos, key=lambda f: f.get("name") or ""):
        g = extra(f, "grupo_tara")
        if g and g not in vistos:
            vistos[g] = {"clave": g, "tara": por_grupo.get(g), "ejemplo": f.get("name") or ""}
    return sorted(vistos.values(), key=lambda x: x["ejemplo"])


def calcular(bruto, nominal, tara, sin_abrir):
    """Neto y tara de la bobina nueva. ValueError con el motivo si no se puede dar de alta."""
    if bruto <= 0:
        raise ValueError("El peso en báscula tiene que ser mayor que 0.")
    avisos = []
    if tara and tara["medida"]:
        t, provisional, origen = round(tara["g"], 1), False, f"la de la bobina #{tara['de']}"
    elif sin_abrir:
        if not nominal:
            raise ValueError("Esta referencia no tiene peso nominal en Spoolman: sin él no se puede calcular la tara.")
        t, provisional = round(bruto - nominal, 1), True
        origen = "calculada: báscula − peso nominal"
    elif tara:
        t, provisional, origen = round(tara["g"], 1), True, f"la de la bobina #{tara['de']}"
    else:
        raise ValueError("No hay tara de este carrete y la bobina está empezada: no se puede saber cuánto filamento "
                         "queda. Da de alta primero una sin abrir, o espera a poder pesar un carrete vacío igual.")
    if not TARA_TOPE_G[0] <= t <= TARA_TOPE_G[1]:
        raise ValueError(f"La tara sale {t:.1f} g, imposible para un carrete. Revisa el peso en báscula"
                         f"{' y el peso nominal' if sin_abrir else ''}.".replace(".", ",", 1))
    neto = round(bruto - t, 1)
    if neto <= 0:
        raise ValueError("El peso en báscula no llega al del carrete vacío: revisa el número.")
    if not TARA_MIN_G <= t <= TARA_MAX_G:
        avisos.append(f"Tara fuera de lo normal ({TARA_MIN_G}–{TARA_MAX_G} g): revisa el peso y el nominal.")
    if nominal and neto > nominal + MARGEN_SOBRE_NOMINAL_G:
        avisos.append(f"Sale más filamento del que trae una bobina nueva ({nominal:.0f} g): revisa el peso y la referencia.")
    return {"bruto": bruto, "tara": t, "provisional": provisional, "origen": origen, "neto": neto, "avisos": avisos}


# -------------------------------------------------------- referencia nueva
def _num(texto, que):
    t = (texto or "").strip().replace(",", ".")
    if not re.fullmatch(r"\d+(\.\d+)?", t):
        raise ValueError(f"{que}: escribe solo un número.")
    return float(t)


def leer_referencia(form, filamentos, fabricantes):
    """Datos de la referencia nueva, comprobados. ValueError con el motivo si falta algo o ya existe."""
    def campo(nombre, que=None, maximo=64):
        v = " ".join((form.get(nombre) or "").split())
        if que and not v:
            raise ValueError(f"Falta {que}.")
        if len(v) > maximo:
            raise ValueError(f"Texto demasiado largo (máximo {maximo} caracteres): «{v[:30]}…».")
        return v

    marca = campo("marca", "la marca")
    marca = next((v["name"] for v in fabricantes if simple(v.get("name")) == simple(marca)), marca)
    gama, color = campo("gama", "la gama"), campo("color", "el color")
    material = campo("material", "el material").upper()
    material = next((f["material"] for f in filamentos if simple(f.get("material")) == simple(material)), material)
    nombre = campo("nombre", maximo=128) or f"{marca} {gama} {color}"
    igual = next((f for f in filamentos if simple(f.get("name")) == simple(nombre)), None)
    if igual:
        raise ValueError(f"«{igual['name']}» ya existe: vuelve a «Nueva bobina» y elígela en la lista.")

    if (form.get("densidad") or "").strip():
        densidad, de = _num(form.get("densidad"), "Densidad"), ""
    else:
        iguales = Counter(f["density"] for f in filamentos if f.get("material") == material and f.get("density"))
        if iguales:
            densidad, de = iguales.most_common(1)[0][0], f"la de tus otras referencias de {material}"
        elif material in DENSIDADES:
            densidad, de = DENSIDADES[material], f"habitual en {material}"
        else:
            raise ValueError(f"Escribe la densidad: no hay otra referencia de {material} de la que copiarla.")
    if not 0.5 <= densidad <= 8:
        raise ValueError("Densidad imposible: va en g/cm³, por ejemplo 1,24.")
    nominal = _num(form.get("nominal"), "Peso nominal")
    if not 100 <= nominal <= 10000:
        raise ValueError("Peso nominal: escríbelo en gramos y sin punto de miles, por ejemplo 1000.")
    hexa = campo("hex").lstrip("#").upper()
    if hexa and not re.fullmatch(r"[0-9A-F]{6}", hexa):
        raise ValueError("Código de color: son 6 cifras o letras de la A a la F, por ejemplo 1F3A5C. Puede quedar vacío.")

    existentes = {extra(f, "grupo_tara") for f in filamentos}
    grupo = campo("grupo")
    if grupo:
        if grupo not in existentes:
            raise ValueError("Ese carrete ya no está en Spoolman: elígelo otra vez.")
    else:
        grupo = clave_grupo(marca, gama)
        if not grupo:
            raise ValueError("La marca y la gama necesitan alguna letra o número.")
        if grupo in existentes:
            raise ValueError(f"Ya hay bobinas de {marca} {gama}: elige su carrete en la lista en lugar de «Carrete nuevo».")
    return {"marca": marca, "gama": gama, "color": color, "nombre": nombre, "material": material, "densidad": densidad,
            "densidad_de": de, "nominal": nominal, "hex": hexa, "grupo": grupo}


# --------------------------------------------------------------- escritura
def _asegurar_campos(sp, entidad, definicion):
    existentes = sp.campos(entidad)
    for clave, (nombre, tipo, unidad) in definicion.items():
        if clave not in existentes:
            sp.crear_campo(clave, nombre, tipo=tipo, entidad=entidad, unidad=unidad)


def reservar_id_catalogo(db, filamentos):
    """No se reutiliza nunca: cuentan todas las referencias de Spoolman y el último que dio la página."""
    usados = [int(extra(f, "id_catalogo") or 0) for f in filamentos]
    nuevo = max(usados + [db.ajuste("ultimo_id_catalogo") or 0]) + 1
    db.poner_ajuste("ultimo_id_catalogo", nuevo)
    return nuevo


def crear_referencia(sp, ref, id_catalogo, umbral_compra, extras=None):
    """Crea el fabricante (si falta) y el filamento. extras: más campos extra ya creados en Spoolman {clave: valor}."""
    _asegurar_campos(sp, "filament", CAMPOS_FILAMENTO)
    marca = next((v for v in sp.fabricantes() if simple(v.get("name")) == simple(ref["marca"])), None)
    if marca is None:
        marca = sp.crear_fabricante(ref["marca"])
    campos = {"id_catalogo": id_catalogo, "grupo_tara": ref["grupo"], "umbral_compra": int(umbral_compra), **(extras or {})}
    cuerpo = {"name": ref["nombre"], "vendor_id": marca["id"], "material": ref["material"], "density": ref["densidad"],
              "diameter": DIAMETRO, "weight": ref["nominal"],
              "extra": {k: json.dumps(v, ensure_ascii=False) for k, v in campos.items()}}
    if ref["hex"]:
        cuerpo["color_hex"] = ref["hex"]
    return sp.crear_filamento(cuerpo)


def crear_bobina(sp, id_filamento, calculo, ubicacion):
    _asegurar_campos(sp, "spool", CAMPOS_BOBINA)
    return sp.crear_bobina({"filament_id": id_filamento, "initial_weight": calculo["neto"], "used_weight": 0,
                            "spool_weight": calculo["tara"], "location": ubicacion,
                            "extra": {"tara_provisional": json.dumps(calculo["provisional"])}})


def ya_creada(bobinas, alta, id_filamento, calculo, ubicacion):
    """Tras un intento sin respuesta: la bobina que Spoolman sí llegó a guardar, si la hay."""
    for b in bobinas:
        if (b["id"] > alta["desde_id"] and (b.get("filament") or {}).get("id") == id_filamento
                and b.get("initial_weight") == calculo["neto"] and b.get("spool_weight") == calculo["tara"]
                and (b.get("location") or "") == ubicacion):
            return b
    return None


# ---------------------------------------------------- pantalla de las cajas
def linea_nextion(fil):
    """Línea para esphome/cajas/catalogo.csv, o None si no tiene id_catalogo o la pantalla no admite el material.
    {"linea", "prestada": clave de otra marca de la misma familia, si no hay una propia}"""
    idc, material = extra(fil, "id_catalogo"), fil.get("material") or ""
    if not idc or material not in CLAVE_FAMILIA:
        return None
    grupo = extra(fil, "grupo_tara") or ""
    clave = GRUPO_A_CLAVE.get(grupo, grupo)
    prestada = "" if clave in CLAVES_NEXTION else CLAVE_FAMILIA[material]
    completo = re.sub(r"[;·|]", " ", fil.get("name") or "")
    return {"linea": f"{idc};{material};{prestada or clave};{nombre_corto(completo)};{completo}", "prestada": prestada}


def nombre_corto(nombre, ancho=14, lineas=3):
    """Reparte el nombre en 3 líneas de 14 caracteres; lo que no cabe se corta."""
    salida = [""]
    for p in nombre.split():
        if salida[-1] and len(salida[-1]) + 1 + len(p) > ancho:
            salida.append("")
        salida[-1] = f"{salida[-1]} {p}".strip()
    return "|".join(s[:ancho] for s in salida[:lineas])
