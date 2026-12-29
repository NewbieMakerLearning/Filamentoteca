"""v6.6: catálogo de la pantalla de las cajas (ESP32 + Nextion), servido desde Spoolman.

Cada filamento con id_catalogo lleva en campos extra de Spoolman su botón (familia), nombre corto, límites de
humedad y secado. Lo que no esté guardado se propone aquí por grupo de tara o por material. Un material sin
familia conocida no sale en la pantalla hasta que se rellene en la página («Pantalla de las cajas»).
"""
import json
import re
import unicodedata
import zlib

from spoolman import extra

FAMILIAS = ("PLA", "PETG", "ASA", "ASA-CF", "TPU")          # botones fijos del HMI
# hr_ok, hr_secar (%), secado_c (°C), secado_h (0 = sin dato), confirmado. Origen: Diseno_sistema.md §6.1
POR_FAMILIA = {"PLA": (30, 40, 50, 6, True), "PETG": (20, 30, 60, 6, False), "ASA": (20, 30, 80, 4, False),
               "ASA-CF": (20, 30, 80, 5, False), "TPU": (20, 30, 50, 6, False)}
POR_GRUPO = {"ESUN_EPETG_LITE": (20, 30, 60, 6, True), "SUNLU_PETG": (20, 30, 60, 6, True),
             "FF_ASA_BASIC": (20, 30, 80, 0, True), "SMARTFIL_TPU": (20, 30, 50, 4, True)}
CAMPOS = {                             # clave en Spoolman: (nombre visible, tipo, unidad)
    "pantalla_familia": ("Pantalla: botón", "text", None),
    "pantalla_corto": ("Pantalla: nombre corto", "text", None),
    "hr_ok": ("Humedad: OK por debajo de", "integer", "%"),
    "hr_secar": ("Humedad: SECAR por encima de", "integer", "%"),
    "secado_c": ("Secado: temperatura", "integer", "°C"),
    "secado_h": ("Secado: horas", "integer", "h"),
    "secado_confirmado": ("Secado: confirmado", "boolean", None),
}
ANCHO, LINEAS = 15, 3                  # tarjeta de la Nextion
MAX_COMPLETO = 60
MAX_BYTES = 12000                      # el firmware v3 reserva 12 288 B para el catálogo
ABREVIATURAS = {"flashforge": "FF", "smart materials 3d": "SM3D"}
# Caracteres de las fuentes del HMI (f16.zi, f22b.zi)
FUENTE = set(map(chr, range(32, 127))) | set("¡ª°·º¿ÀÁÇÈÉÌÍÑÒÓÙÚÜàáâäçèéêëìíîïñòóôöùúûü–…€")


def limpiar(texto):
    """Solo caracteres que la Nextion sabe dibujar y que no son separadores del catálogo."""
    s = []
    for c in " ".join(str(texto or "").split()):
        if c not in FUENTE:
            c = "".join(x for x in unicodedata.normalize("NFKD", c) if x in FUENTE)
        s.append(c)
    return " ".join(re.sub(r'[;|·"\\]', " ", "".join(s)).split())


def _repartir(texto, ancho=ANCHO):
    salida = [""]
    for p in texto.split():
        if salida[-1] and len(salida[-1]) + 1 + len(p) > ancho:
            salida.append("")
        salida[-1] = f"{salida[-1]} {p}".strip()
    return salida


def _prefijo(fil, filamentos):
    """Marca y gama: las palabras con las que empiezan todas las referencias del mismo grupo de tara y fabricante."""
    grupo = extra(fil, "grupo_tara")
    marca = (fil.get("vendor") or {}).get("name")
    iguales = [f["name"].split() for f in filamentos if f.get("name") and grupo and extra(f, "grupo_tara") == grupo
               and (f.get("vendor") or {}).get("name") == marca]
    if len(iguales) < 2:
        return 0
    n = 0
    for palabras in zip(*iguales):
        if len(set(palabras)) > 1:
            break
        n += 1
    return min(n, min(map(len, iguales)) - 1)       # queda al menos una palabra para el color


def corto_propuesto(fil, filamentos=()):
    """«SUNLU PLA|Blue Grey»: marca y gama arriba, color debajo; máx. 3 líneas de 15 caracteres."""
    nombre = " ".join((fil.get("name") or "").split())
    n = _prefijo(fil, filamentos)
    palabras = nombre.split()
    partes = [" ".join(palabras[:n]), " ".join(palabras[n:])] if n else [nombre]
    for largo, abreviado in ABREVIATURAS.items():
        if partes[0].lower().startswith(largo):
            partes[0] = abreviado + partes[0][len(largo):]
    lineas = [x for p in partes for x in _repartir(limpiar(p)) if x]
    if len(lineas) > LINEAS:                         # no cabe separando el color: seguido
        lineas = _repartir(limpiar(" ".join(partes)))
    return "|".join(x[:ANCHO] for x in lineas[:LINEAS])


def _entero(v, minimo, maximo):
    return v if type(v) is int and minimo <= v <= maximo else None


def datos(fil, filamentos=()):
    """Lo que la pantalla usa de un filamento. familia None = falta rellenarlo; guardado = está en Spoolman."""
    idc = _entero(extra(fil, "id_catalogo"), 1, 65535)
    material = " ".join((fil.get("material") or "").upper().split())
    familia = extra(fil, "pantalla_familia")
    guardado = familia in FAMILIAS
    if not guardado:
        familia = material if material in FAMILIAS else None
    base = POR_GRUPO.get(extra(fil, "grupo_tara")) if material in FAMILIAS else None
    base = base or POR_FAMILIA.get(familia) or (None,) * 5
    ok, secar = _entero(extra(fil, "hr_ok"), 1, 98), _entero(extra(fil, "hr_secar"), 2, 99)
    if ok is None or secar is None or ok >= secar:
        ok, secar = base[0], base[1]
    c, h = _entero(extra(fil, "secado_c"), 30, 150), _entero(extra(fil, "secado_h"), 0, 48)
    conf = extra(fil, "secado_confirmado") is True
    if c is None or h is None:
        c, h, conf = base[2], base[3], bool(base[4])
    corto = extra(fil, "pantalla_corto")
    corto = "|".join(x for x in (limpiar(p)[:ANCHO] for p in str(corto).split("|")[:LINEAS]) if x) if corto else ""
    return {"idc": idc, "familia": familia, "guardado": guardado, "hr_ok": ok, "hr_secar": secar, "secado_c": c,
            "secado_h": h, "confirmado": conf, "corto": corto or corto_propuesto(fil, filamentos),
            "completo": limpiar(fil.get("name"))[:MAX_COMPLETO].strip(),
            "sale": bool(idc and familia and fil.get("name"))}


def catalogo(filamentos):
    """(texto para el ESP32, crc, referencias que no caben).
    Primera línea «v1;crc;n»; después n líneas «id;familia;ok;secar;°C;h;confirmado;corto;completo».
    El crc (CRC-32, 8 cifras hex) es de todo lo que va detrás de la primera línea."""
    refs, vistos = [], set()
    for f in filamentos:
        d = datos(f, filamentos)
        if d["sale"] and d["idc"] not in vistos and d["completo"]:
            vistos.add(d["idc"])
            refs.append(d)
    lineas, usado, fuera = [], 0, 0
    for d in sorted(refs, key=lambda d: d["idc"]):
        x = (f"{d['idc']};{d['familia']};{d['hr_ok']};{d['hr_secar']};{d['secado_c']};{d['secado_h']};"
             f"{int(d['confirmado'])};{d['corto']};{d['completo']}\n")
        if usado + len(x.encode()) > MAX_BYTES:
            fuera += 1
            continue
        usado += len(x.encode())
        lineas.append(x)
    cuerpo = "".join(lineas)
    crc = f"{zlib.crc32(cuerpo.encode()):08x}"
    return f"v1;{crc};{len(lineas)}\n{cuerpo}", crc, fuera


def leer(form):
    """Datos del formulario, comprobados: {campo de Spoolman: valor}. ValueError con el motivo."""
    familia = form.get("familia") or ""
    if familia not in FAMILIAS:
        raise ValueError("Elige en qué botón de la pantalla sale.")

    def entero(clave, que, minimo, maximo):
        t = (form.get(clave) or "").strip()
        if not re.fullmatch(r"\d{1,3}", t) or not minimo <= int(t) <= maximo:
            raise ValueError(f"{que}: escribe un número entero entre {minimo} y {maximo}.")
        return int(t)
    ok, secar = entero("hr_ok", "Humedad OK", 1, 98), entero("hr_secar", "Humedad SECAR", 2, 99)
    if ok >= secar:
        raise ValueError("El límite de SECAR tiene que ser mayor que el de OK.")
    c = entero("secado_c", "Temperatura de secado", 30, 150)
    h = entero("secado_h", "Horas de secado (0 = sin dato)", 0, 48)
    lineas = []
    for n in range(1, LINEAS + 1):
        x = " ".join((form.get(f"linea{n}") or "").split())
        if limpiar(x) != x:
            raise ValueError(f"Línea {n}: la pantalla no puede escribir alguno de sus caracteres. Quedaría «{limpiar(x)}».")
        if len(x) > ANCHO:
            raise ValueError(f"Línea {n}: {len(x)} caracteres; caben {ANCHO}.")
        if x:
            lineas.append(x)
    if not lineas:
        raise ValueError("Escribe el nombre corto.")
    return {"pantalla_familia": familia, "pantalla_corto": "|".join(lineas), "hr_ok": ok, "hr_secar": secar,
            "secado_c": c, "secado_h": h, "secado_confirmado": form.get("confirmado") == "1"}


def guardar(sp, fil, valores):
    existentes = sp.campos("filament")
    for clave, (nombre, tipo, unidad) in CAMPOS.items():
        if clave not in existentes:
            sp.crear_campo(clave, nombre, tipo=tipo, entidad="filament", unidad=unidad)
    # Se mandan todos los campos extra: Spoolman sustituye el bloque entero
    mezcla = {**(fil.get("extra") or {}), **{k: json.dumps(v, ensure_ascii=False) for k, v in valores.items()}}
    return sp.modificar_filamento(fil["id"], {"extra": mezcla})
