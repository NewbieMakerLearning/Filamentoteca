"""v6.4: uso de cada boquilla (horas y gramos por tipo de filamento).

No guarda contadores: lo calcula de los trabajos ya registrados, así incluye los anteriores a la v6.4 y no se
descuadra al aplicar, descartar o deshacer descuentos (el filamento ha pasado por la boquilla igualmente).
En ajustes['boquillas'] solo están los cambios de boquilla, las horas previas y las revisiones."""

import re
from datetime import datetime

from nucleo import gramos_desde_metros

EXTRUSORES = (1, 2, 3, 4)
MAS_HORAS_REVISADA = 100.0       # «Sigue bien»: vuelve a avisar tras estas horas
ABRASIVO = re.compile(r"(CF|GF)\d*\b|CARBON|FIBRA|FIBER|GLOW|LUMINIS|FOSFORES|WOOD|MADERA", re.I)
MATE = re.compile(r"\b(MATTE|MATE)\b", re.I)


def tipo_filamento(fil):
    """(tipo, abrasivo): 'PLA', 'PLA mate', 'ASA-CF'... según el material y el nombre en Spoolman."""
    if not fil:
        return "Sin bobina registrada", False
    material, nombre = (fil.get("material") or "Sin material").strip(), fil.get("name") or ""
    return material + (" mate" if MATE.search(nombre) else ""), bool(ABRASIVO.search(f"{material} {nombre}"))


def _segundos_entre(a, b):
    try:
        return max(0.0, (datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds())
    except (TypeError, ValueError):
        return 0.0


def uso_trabajo(t):
    """{extrusor: {"s", "estimado", "g", "tipo", "abrasivo"}} de un trabajo.
    Antes de la v6.4 no se guardaba el tiempo por extrusor: se reparte la duración según los metros
    (exacto con un solo extrusor, estimado con varios)."""
    seg = t["seguimiento"]
    metros = {int(e): v for e, v in (seg.get("metros_slot") or {}).items() if int(e) in EXTRUSORES and v > 0}
    if "s_slot" in seg:
        segundos = {int(e): v for e, v in seg["s_slot"].items() if int(e) in EXTRUSORES}
        estimado = False
    else:
        total_m, dur = sum(metros.values()), _segundos_entre(seg.get("inicio"), seg.get("fin"))
        segundos = {e: dur * v / total_m for e, v in metros.items()}
        estimado = len(metros) > 1
    out = {}
    for e in set(metros) | set(segundos):
        fil = (t["bobinas"].get(str(e)) or {}).get("filament") or {}
        tipo, abrasivo = tipo_filamento(fil)
        out[e] = {"s": segundos.get(e, 0.0), "estimado": estimado, "tipo": tipo, "abrasivo": abrasivo,
                  "g": gramos_desde_metros(metros.get(e, 0.0), float(fil.get("diameter") or 1.75),
                                           float(fil.get("density") or 1.24))}
    return out


def _leer(db):
    return db.ajuste("boquillas") or {}


def resumen(db, limite_h=400.0):
    """Lista E1…E4 con el uso de la boquilla montada."""
    datos = _leer(db)
    filas = {}
    for e in EXTRUSORES:
        d = datos.get(str(e)) or {}
        filas[e] = {"extrusor": e, "original": not d.get("desde"), "desde": d.get("desde"), "previas": d.get("previas") or 0.0,
                    "horas": 0.0, "estimado": False, "g": 0.0, "abrasivo_g": 0.0, "tipos": {},
                    "anteriores": [{k: v for k, v in a.items() if k != "estado"} for a in d.get("anteriores") or []]}
    primero = None
    for t in db.trabajos_seguimiento():
        inicio = t["seguimiento"].get("inicio")
        if not inicio:
            continue
        primero = min(primero or inicio, inicio)
        for e, u in uso_trabajo(t).items():
            f = filas[e]
            if f["desde"] and inicio < f["desde"]:
                continue
            f["horas"] += u["s"] / 3600
            f["estimado"] = f["estimado"] or u["estimado"]
            f["g"] += u["g"]
            if u["g"] <= 0:
                continue
            x = f["tipos"].setdefault((u["tipo"], u["abrasivo"]), {"tipo": u["tipo"], "abrasivo": u["abrasivo"],
                                                                 "g": 0.0, "s": 0.0})
            x["g"] += u["g"]
            x["s"] += u["s"]
            if u["abrasivo"]:
                f["abrasivo_g"] += u["g"]
    for e, f in filas.items():
        f["desde"] = f["desde"] or primero
        f["tipos"] = sorted(f["tipos"].values(), key=lambda x: -x["g"])
        f["total_h"] = f["horas"] + f["previas"]
        f["avisar_en"] = (datos.get(str(e)) or {}).get("avisar_en") or limite_h
        f["avisa"] = limite_h > 0 and f["total_h"] >= f["avisar_en"]
    return [filas[e] for e in EXTRUSORES]


def _guardar(db, e, d):
    datos = _leer(db)
    datos[str(e)] = d
    db.poner_ajuste("boquillas", datos)


def cambiar(db, e, limite_h=400.0):
    """Boquilla nueva: a cero. Guarda lo que duró la anterior y su estado, para poder deshacerlo."""
    f = resumen(db, limite_h)[e - 1]
    d = _leer(db).get(str(e)) or {}
    ahora = datetime.now().isoformat(timespec="seconds")
    antes = {k: v for k, v in d.items() if k != "anteriores"}
    _guardar(db, e, {"desde": ahora, "anteriores": (d.get("anteriores") or []) + [
        {"desde": f["desde"], "hasta": ahora, "original": f["original"], "horas": round(f["total_h"], 2),
         "g": round(f["g"], 1), "abrasivo_g": round(f["abrasivo_g"], 1), "estado": antes}]})
    return f


def deshacer_cambio(db, e):
    d = _leer(db).get(str(e)) or {}
    anteriores = list(d.get("anteriores") or [])
    if not anteriores:
        return False
    _guardar(db, e, dict(anteriores.pop()["estado"], anteriores=anteriores))
    return True


def poner_previas(db, e, horas):
    _guardar(db, e, dict(_leer(db).get(str(e)) or {}, previas=horas))


def revisada(db, e, limite_h=400.0):
    """Sigue bien: no vuelve a avisar hasta MAS_HORAS_REVISADA horas más."""
    f = resumen(db, limite_h)[e - 1]
    _guardar(db, e, dict(_leer(db).get(str(e)) or {}, avisar_en=round(f["total_h"] + MAS_HORAS_REVISADA, 1)))
