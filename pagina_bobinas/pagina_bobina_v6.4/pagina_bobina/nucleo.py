"""Núcleo de cálculo compartido por el puente (y validado antes en prueba_descuento.py).

Funciones puras: no hablan con la impresora; Spoolman solo en aplicar()/deshacer().
"""

import hashlib
import io
import json
import math
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

# v6.4: en pausa la impresora informa «pause» (visto el 23-12-2026); «paused» se mantiene por si cambia el firmware
ESTADOS_ACTIVOS = ("unzipping", "printing", "pausing", "pause", "paused", "canceling")
ESTADOS_FINALES = ("completed", "cancel")
UMBRAL_CONTRASTE_PCT = 15.0   # contador frente a laminador, metros totales
MINIMO_CONTRASTE_M = 2.0      # por debajo, la diferencia solo se informa
TOLERANCIA_G = 0.05
MINIMO_RELEVO_M = 0.1          # el contador va a saltos de unos 0,05 m: menos que esto no es un relevo


# ----------------------------------------------------------------- utilidades
def normalizar(texto):
    """Minúsculas, sin tildes, espacios, guiones, puntos ni guiones bajos."""
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    for c in " -._":
        t = t.replace(c, "")
    return t


def num(x, dec=2):
    if x is None or x == "":
        return ""
    return f"{x:.{dec}f}".replace(".", ",")


def gramos_desde_metros(metros, diametro_mm, densidad):
    return metros * math.pi * (diametro_mm / 2) ** 2 * densidad   # m·mm² = cm³


def progreso_valido(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return 0.0
    return x if 0.0 <= x <= 1.0 else 0.0      # en "unzipping" llega basura (3,8e-38)


def info_slots(det):
    """matlStationInfo de /detail (currentSlot no existe en el nivel superior)."""
    m = det.get("matlStationInfo") or {}
    return {"slot": m.get("currentSlot") or 0,
            "slots": {s.get("slotId"): s for s in (m.get("slotInfos") or [])}}


def es_verdad(v):
    return v in (True, "true", '"true"')


def extra(objeto, campo):
    v = (objeto.get("extra") or {}).get(campo)
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return v
    return v


class Mensajes:
    def __init__(self):
        self.bloqueos, self.avisos, self.info = [], [], []

    def a_dict(self):
        return {"bloqueos": self.bloqueos, "avisos": self.avisos, "info": self.info}


# ------------------------------------------------------------------ laminador
def leer_3mf(origen):
    """origen: ruta o bytes del .3mf que escribe Flash Studio al enviar."""
    fuente = io.BytesIO(origen) if isinstance(origen, (bytes, bytearray)) else origen
    with zipfile.ZipFile(fuente) as z:
        si = ET.fromstring(z.read("Metadata/slice_info.config"))
        ps = json.loads(z.read("Metadata/project_settings.config"))
        gcodes = sorted(n for n in z.namelist() if n.startswith("Metadata/plate_") and n.endswith(".gcode"))
        # el uuid del .3mf es del proyecto y se repite entre laminados: se usa la huella del G-code
        huella = hashlib.md5(b"".join(z.read(n) for n in gcodes)).hexdigest() if gcodes else ""
    placa = si.find("plate")
    meta = {m.get("key"): m.get("value") for m in placa.findall("metadata")}
    mapas = [int(x) for x in (meta.get("filament_maps") or "").split()]
    filamentos = []
    for f in placa.findall("filament"):
        fid = int(f.get("id"))
        i = fid - 1
        if float(f.get("used_g")) <= 0:
            continue
        filamentos.append({
            "id": fid,
            "extrusor": mapas[i] if i < len(mapas) else fid,
            "used_g": float(f.get("used_g")),
            "used_m": float(f.get("used_m")),
            "tipo": f.get("type"),
            "perfil": ps["filament_settings_id"][i],
            "densidad": float(ps["filament_density"][i]),
            "diametro": float(ps["filament_diameter"][i]),
        })
    return {
        "huella": huella,
        "prediccion_s": int(float(meta.get("prediction", "0"))),
        "peso_total_g": float(meta.get("weight", "0")),
        "objetos": [o.get("name") for o in placa.findall("object")],
        "filamentos": filamentos,
    }


# ----------------------------------------------------- comprobaciones previas
def comprobar(lam, bobinas, slots_imp, reserva_g=10.0, ya_descontado=False, retales=None):
    """lam: leer_3mf(); bobinas: {extrusor: bobina de Spoolman}; slots_imp: info_slots(det)["slots"].
    retales: extrusores declarados como retales para este trabajo (v6.1), o None.
    Devuelve mensajes + usados {e: filamento} + reservas {extrusor_reserva: extrusor_relevado}
    + retales [extrusor del laminado, los que le relevan...] ([] si no se aplican)."""
    msg = Mensajes()
    usados = {f["extrusor"]: f for f in lam["filamentos"]}
    for e, b in sorted(bobinas.items()):
        if b.get("archived"):
            msg.bloqueos.append(f"E{e}: la bobina #{b['id']} está archivada")
    for e, f in sorted(usados.items()):
        if e not in bobinas:
            msg.bloqueos.append(f"E{e}: el laminador lo usa y no hay bobina registrada en ese extrusor "
                                f"(pulsa E{e} en la ficha de la bobina cargada)")
            continue
        fil = bobinas[e]["filament"]
        if not normalizar(f["perfil"]).startswith(normalizar(fil["name"])):
            msg.bloqueos.append(f"E{e}: el perfil '{f['perfil']}' no corresponde a la bobina "
                                f"#{bobinas[e]['id']} '{fil['name']}'")
        if (f["tipo"] or "").upper() != (fil.get("material") or "").upper():
            msg.bloqueos.append(f"E{e}: material del laminador {f['tipo']} distinto del de la bobina {fil.get('material')}")
        if fil.get("density") and abs(f["densidad"] - float(fil["density"])) > 0.01:
            msg.avisos.append(f"E{e}: densidad del perfil {f['densidad']} distinta de Spoolman {fil['density']}")
        if fil.get("diameter") and abs(f["diametro"] - float(fil["diameter"])) > 0.01:
            msg.avisos.append(f"E{e}: diámetro del perfil {f['diametro']} distinto de Spoolman {fil['diameter']}")

    if not slots_imp:
        msg.avisos.append("la impresora no dio matlStationInfo: no se comprueba material ni filamento cargado")
    for e in sorted(set(usados) | set(bobinas)):
        si = slots_imp.get(e)
        if not si:
            continue
        if not si.get("hasFilament"):
            if e in usados:
                msg.bloqueos.append(f"E{e}: el laminador lo usa pero la impresora dice que no tiene filamento")
            else:
                msg.avisos.append(f"E{e}: hay registrada la bobina #{bobinas[e]['id']} pero la impresora dice que está vacío")
            continue
        if e in bobinas:
            mi = (si.get("materialName") or "").upper()
            mb = (bobinas[e]["filament"].get("material") or "").upper()
            if mi and mb and mi != mb:
                msg.bloqueos.append(f"E{e}: la impresora tiene {mi} y la bobina #{bobinas[e]['id']} es {mb}")

    grupo = comprobar_retales(msg, retales, usados, bobinas, slots_imp)
    reservas = {r: grupo[0] for r in grupo[1:]}
    for e in sorted(set(bobinas) - set(usados) - set(grupo)):
        parejas = [u for u in usados if u in bobinas and u not in grupo and
                   bobinas[u]["filament"]["id"] == bobinas[e]["filament"]["id"]]
        if len(parejas) == 1:
            reservas[e] = parejas[0]
            msg.info.append(f"E{e} (#{bobinas[e]['id']}) es la reserva de E{parejas[0]}")

    for e, f in sorted(usados.items()):
        if e not in bobinas:
            continue
        if grupo and e == grupo[0]:
            restos = [float(bobinas[x].get("remaining_weight") or 0) for x in grupo]
            msg.info.append("Retales " + " + ".join(f"E{x}" for x in grupo) + ": quedan "
                            + " + ".join(num(x, 1) for x in restos) + f" = {num(sum(restos), 1)} g")
            if sum(restos) - f["used_g"] < reserva_g:
                msg.avisos.append(f"FALTA FILAMENTO en los retales: entre todos quedarían "
                                  f"{num(sum(restos) - f['used_g'], 1)} g (margen {num(reserva_g, 0)} g)")
            continue
        resto = (bobinas[e].get("remaining_weight") or 0)
        if resto - f["used_g"] >= reserva_g:
            continue
        r = next((r for r, u in reservas.items() if u == e), None)
        if r is None:
            msg.avisos.append(f"FALTA FILAMENTO en E{e}: quedarían {num(resto - f['used_g'], 1)} g y no hay reserva")
        elif resto + (bobinas[r].get("remaining_weight") or 0) - f["used_g"] < reserva_g:
            msg.avisos.append(f"FALTA FILAMENTO en E{e} incluso con la reserva E{r}")
        else:
            msg.info.append(f"E{e} quedaría por debajo del margen de {num(reserva_g, 0)} g "
                            f"({num(resto - f['used_g'], 1)} g): si se acaba, relevo a E{r}")

    if ya_descontado:
        msg.avisos.append("este mismo G-code ya se descontó antes (¿reimpresión?)")
    for e, f in sorted(usados.items()):
        if e in bobinas:
            msg.info.append(f"E{e}: #{bobinas[e]['id']} {bobinas[e]['filament']['name']} · "
                            f"{num(f['used_g'])} g (quedan {num(bobinas[e].get('remaining_weight'), 1)} g)")
    d = msg.a_dict()
    d.update(usados={str(k): v for k, v in usados.items()}, reservas={str(k): v for k, v in reservas.items()},
             retales=grupo, extrusores=resumen_extrusores(usados, bobinas, reservas, reserva_g, grupo))
    return d


def comprobar_retales(msg, retales, usados, bobinas, slots_imp):
    """v6.1: retales de referencias distintas que se relevan entre sí. El laminado usa solo uno de ellos.
    Devuelve [extrusor del laminado, los demás] o [] si no se aplican a este trabajo."""
    retales = [e for e in (retales or []) if e in bobinas]
    if len(retales) < 2:
        return []
    texto = ", ".join(f"E{e}" for e in retales)
    del_laminado = [e for e in retales if e in usados]
    if not del_laminado:
        msg.info.append(f"retales declarados en {texto}: esta impresión no los usa")
        return []
    if len(del_laminado) > 1:
        msg.avisos.append(f"el laminado usa más de uno de los retales declarados ({texto}): no se tratan como relevo")
        return []
    u = del_laminado[0]
    grupo = [u] + [e for e in retales if e != u]
    msg.info.append(f"E{u} (#{bobinas[u]['id']}) se releva con los retales " +
                    ", ".join(f"E{r} (#{bobinas[r]['id']} {bobinas[r]['filament']['name']})" for r in grupo[1:]) +
                    ": comprueba en la pantalla que la calibración es la misma")
    su = slots_imp.get(u) or {}
    for r in grupo[1:]:
        if (bobinas[r]["filament"].get("material") or "").upper() != (bobinas[u]["filament"].get("material") or "").upper():
            msg.bloqueos.append(f"E{r}: el retal no es del mismo material que E{u}")
        sr = slots_imp.get(r)
        if not sr or not sr.get("hasFilament") or not su:
            continue                    # sin dato o vacío: ya lo dicen los avisos generales
        for clave, que in (("materialName", "tipo"), ("materialColor", "color")):
            a, b = (su.get(clave) or "").upper(), (sr.get(clave) or "").upper()
            if a != b:
                msg.avisos.append(f"la impresora no hará el relevo a E{r}: {que} distinto en su pantalla "
                                  f"(E{u} {a or 'sin dato'}, E{r} {b or 'sin dato'})")
    return grupo


def resumen_extrusores(usados, bobinas, reservas, reserva_g, grupo=()):
    """v5.3: datos por extrusor para el aviso del vigilante (colores y textos los decide el vigilante).
    suficiente = quedará al menos reserva_g en esa bobina, sin contar la reserva.
    Con retales (v6.1) nombre, resto y suficiente son los del conjunto."""
    out = []
    for e, f in sorted(usados.items()):
        if e not in bobinas:
            continue
        b = bobinas[e]
        fil = b.get("filament") or {}
        resto = float(b.get("remaining_weight") or 0)
        nombre = fil.get("name") or ""
        retal = bool(grupo) and e == grupo[0]
        if retal:
            resto = sum(float(bobinas[x].get("remaining_weight") or 0) for x in grupo)
            nombre = " + ".join([nombre] + [f"E{x} #{bobinas[x]['id']} {bobinas[x]['filament'].get('name') or ''}"
                                            for x in grupo[1:]])
        quedara = resto - f["used_g"]
        r = None if retal else next((r for r, u in reservas.items() if u == e), None)
        con_reserva = None
        if r is not None:
            con_reserva = quedara + float(bobinas[r].get("remaining_weight") or 0) >= reserva_g
        color = fil.get("color_hex") or ""
        out.append({
            "extrusor": e,
            "bobina": b.get("id"),
            "nombre": nombre,
            "color_hex": color if re.fullmatch(r"[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?", color) else "",
            "usado_g": round(f["used_g"], 2),
            "resto_g": round(resto, 1),
            "quedara_g": round(quedara, 1),
            "margen_g": reserva_g,
            "suficiente": quedara >= reserva_g,
            "reserva": r,
            "suficiente_con_reserva": con_reserva,
        })
    return out


# ------------------------------------------------------------- coste (v5.4)
def eur_por_gramo(bobina):
    """Precio de la bobina / su peso neto inicial; si la bobina no tiene precio, el del filamento / su peso."""
    fil = bobina.get("filament") or {}
    for precio, peso in ((bobina.get("price"), bobina.get("initial_weight") or fil.get("weight")),
                         (fil.get("price"), fil.get("weight"))):
        try:
            if precio and peso and float(precio) > 0 and float(peso) > 0:
                return float(precio) / float(peso)
        except (TypeError, ValueError):
            pass
    return None


def calcular_coste(lam, bobinas, coste_cfg):
    """Coste estimado antes de imprimir: filamento (gramos del laminador × €/g de Spoolman),
    luz (horas previstas × W medios × €/kWh) y desgaste (€/h). None = no se puede calcular."""
    horas = (lam.get("prediccion_s") or 0) / 3600
    por_ext, sin_precio, filamento = {}, [], 0.0
    for f in lam["filamentos"]:
        e = f["extrusor"]
        eg = eur_por_gramo(bobinas[e]) if e in bobinas else None
        if eg is None:
            sin_precio.append(e)
            por_ext[str(e)] = None
            continue
        eur = f["used_g"] * eg
        por_ext[str(e)] = round(eur, 4)
        filamento += eur
    pk, pw = coste_cfg.get("precio_kwh"), coste_cfg.get("potencia_w")
    luz = None if pk is None or pw is None else horas * pw / 1000 * pk
    desgaste = horas * (coste_cfg.get("desgaste_eur_h") or 0.0)
    return {
        "horas": round(horas, 3),
        "extrusores": por_ext,
        "sin_precio": sorted(sin_precio),
        "filamento_eur": round(filamento, 4),
        "luz_eur": None if luz is None else round(luz, 4),
        "luz_pendiente": luz is None,
        "desgaste_eur": round(desgaste, 4),
        "total_eur": round(filamento + (luz or 0.0) + desgaste, 4),
        "incompleto": bool(sin_precio) or luz is None,
        "precio_kwh": None if pk is None else round(pk, 5),
        "potencia_w": pw,
        "desgaste_eur_h": coste_cfg.get("desgaste_eur_h") or 0.0,
    }


# ------------------------------------------------------- cálculo al terminar
def calcular(lam, bobinas, comp, seg):
    """seg: seguimiento de la impresión con estado_final, progreso_final, ultimo_progreso,
    cum_inicio, cum_fin, slots_vistos [..], metros_slot {slot: m}, huecos [..].
    Devuelve mensajes + movimientos + datos del contraste."""
    msg = Mensajes()
    msg.bloqueos += comp["bloqueos"]
    msg.avisos += comp["avisos"]
    usados = {int(k): v for k, v in comp["usados"].items()}
    reservas = {int(k): v for k, v in comp["reservas"].items()}
    slots_vistos = set(seg.get("slots_vistos") or [])
    metros_slot = {int(k): v for k, v in (seg.get("metros_slot") or {}).items()}
    huecos = seg.get("huecos") or []
    estado = seg.get("estado_final")
    hay_info_slot = any(slots_vistos)
    slot_fiable = hay_info_slot and not huecos
    res = {"movimientos": [], "factor": None, "slot_fiable": slot_fiable, "sin_consumo": False}

    if huecos:
        msg.avisos.append(f"{len(huecos)} hueco(s) sin lecturas durante la impresión: el reparto por slot no es fiable")
    if not hay_info_slot and (len(usados) > 1 or reservas):
        msg.avisos.append("la impresora no informó del extrusor activo: el relevo se calcula con el laminador")
    no_previstos = sorted(s for s in slots_vistos if s not in usados and s not in reservas)
    if no_previstos:
        (msg.bloqueos if slot_fiable else msg.avisos).append(
            f"la impresora usó el slot {no_previstos}, que no es del laminador ni una reserva")

    ci, cf = seg.get("cum_inicio"), seg.get("cum_fin")
    if estado == "cancel" and progreso_valido(seg.get("progreso_final")) == 0 and \
            (seg.get("ultimo_progreso") or 0) == 0 and ci is not None and cf is not None and cf - ci <= 0.05:
        res["sin_consumo"] = True
        msg.info.append("cancelada antes de extruir: sin consumo")
        res.update(msg.a_dict())
        return res
    if estado not in ESTADOS_FINALES:
        msg.bloqueos.append("no se llegó a un estado final")
        res.update(msg.a_dict())
        return res

    hubo_relevo = any(r in slots_vistos for r in reservas)
    if estado == "cancel" and (len(usados) > 1 or hubo_relevo):
        msg.bloqueos.append("cancelada con varios extrusores o con relevo: el reparto no es fiable; "
                            "corrige con la báscula. Previsto completo: " +
                            ", ".join(f"E{e} {num(f['used_g'])} g" for e, f in sorted(usados.items())))
    factor = 1.0 if estado == "completed" else (progreso_valido(seg.get("progreso_final")) or seg.get("ultimo_progreso") or 0)
    res["factor"] = factor
    grupo = comp.get("retales") or []
    for e, f in sorted(usados.items()):
        if e not in bobinas:
            continue
        b = bobinas[e]
        g_total = round(f["used_g"] * factor, 2)
        if grupo and e == grupo[0]:
            if not slot_fiable:
                msg.bloqueos.append("retales: no se sabe cuánto gastó cada bobina (faltan lecturas del extrusor activo). "
                                    "Pésalas y corrige con la báscula")
                continue
            if any(metros_slot.get(r, 0) > MINIMO_RELEVO_M for r in grupo[1:]):
                if estado == "completed":       # cancelada con relevo: bloqueada arriba, sin movimientos
                    repartir_retales(res, msg, grupo, bobinas, f, g_total, metros_slot, seg)
                continue
        resto = b.get("remaining_weight") or 0
        r = None if e in grupo else next((r for r, u in reservas.items() if u == e), None)
        if r is not None and r in slots_vistos and g_total <= resto:
            (msg.bloqueos if slot_fiable else msg.avisos).append(
                f"la impresora usó la reserva E{r} aunque a E{e} le quedaban {num(resto, 1)} g "
                "(¿atasco, rotura o tara errónea?): pesa las dos bobinas")
        if g_total <= resto or r is None:
            if g_total > resto:
                msg.avisos.append(f"E{e}: la bobina #{b['id']} quedará en {num(resto - g_total, 1)} g (negativo): pésala")
            res["movimientos"].append({"extrusor": e, "bobina": b["id"], "tipo": "uso", "g": g_total,
                                       "g_laminador": f["used_g"], "perfil": f["perfil"]})
            msg.info.append(f"E{e}: descontar {num(g_total)} g de #{b['id']}")
            continue
        g_r = round(g_total - resto, 2)
        if hay_info_slot and r not in slots_vistos:
            msg.avisos.append(f"la impresora no informó de uso de E{r}: comprueba que hubo relevo")
        res["movimientos"].append({"extrusor": e, "bobina": b["id"], "tipo": "vaciar", "g": round(resto, 2),
                                   "g_laminador": f["used_g"], "perfil": f["perfil"]})
        res["movimientos"].append({"extrusor": r, "bobina": bobinas[r]["id"], "tipo": "uso", "g": g_r,
                                   "g_laminador": None, "perfil": f"reserva de E{e}"})
        msg.info.append(f"RELEVO E{e} → E{r}: #{b['id']} a 0 g y archivada; #{bobinas[r]['id']} −{num(g_r)} g")
        if es_verdad((b.get("extra") or {}).get("tara_provisional")):
            msg.info.append(f"#{b['id']} tenía tara provisional: pesa el carrete vacío (Bobina acabada)")

    if ci is not None and cf is not None:
        dm = cf - ci
        m_lam = sum(f["used_m"] for f in usados.values()) * factor
        res.update(m_contador=round(dm, 3), m_laminador=round(m_lam, 3))
        if m_lam > 0:
            dif = (dm - m_lam) / m_lam * 100
            res["dif_pct"] = round(dif, 1)
            msg.info.append(f"contador {num(dm, 3)} m frente a laminador {num(m_lam, 3)} m ({num(dif, 1)} %)")
            if m_lam >= MINIMO_CONTRASTE_M and abs(dif) > UMBRAL_CONTRASTE_PCT:
                msg.bloqueos.append(f"el contador difiere más de {UMBRAL_CONTRASTE_PCT:.0f} % del laminador")
    if not res["movimientos"] and not msg.bloqueos:
        msg.bloqueos.append("no hay nada que descontar")
    res.update(msg.a_dict())
    return res


def repartir_retales(res, msg, grupo, bobinas, f, g_total, metros_slot, seg):
    """v6.1: reparte los gramos del laminador según el volumen extruido con cada extrusor (contador), cada uno con
    su densidad. No usa el restante de Spoolman, que en un retal depende de la tara. Todas las bobinas con gasto
    menos la última se han agotado: a 0 g y sin archivar, para poder medir su tara."""
    fil = {e: bobinas[e]["filament"] for e in grupo}
    volumen = {e: metros_slot[e] * float(fil[e].get("diameter") or f["diametro"]) ** 2
               for e in grupo if metros_slot.get(e, 0) > 0 and (e == grupo[0] or metros_slot[e] > MINIMO_RELEVO_M)}
    total = sum(volumen.values())
    orden = [e for e in (seg.get("orden_slots") or []) if e in volumen]
    ultimo = orden[-1] if orden else list(volumen)[-1]
    res["relevo_retales"] = True
    for e in sorted(volumen, key=lambda x: (x == ultimo, grupo.index(x))):
        b = bobinas[e]
        g = round(g_total * volumen[e] / total * float(fil[e].get("density") or f["densidad"]) / f["densidad"], 2)
        resto = b.get("remaining_weight") or 0
        mov = {"extrusor": e, "bobina": b["id"], "g_laminador": f["used_g"] if e == grupo[0] else None,
               "perfil": f"retal, {num(metros_slot[e])} m del contador"}
        if e == ultimo:
            res["movimientos"].append(dict(mov, tipo="uso", g=g))
            msg.info.append(f"E{e}: descontar {num(g)} g de #{b['id']}")
            if g > resto:
                msg.avisos.append(f"E{e}: a #{b['id']} le quedaban {num(resto, 1)} g y ha gastado {num(g, 1)} g: pésala")
            continue
        res["movimientos"].append(dict(mov, tipo="agotar", g_medido=g,
                                       g=round((b.get("initial_weight") or 0) - (b.get("used_weight") or 0), 2)))
        msg.info.append(f"RETAL AGOTADO E{e}: #{b['id']} a 0 g sin archivar. Gastó {num(g)} g y Spoolman decía {num(resto)} g "
                        f"(diferencia {num(resto - g)} g). Pesa el carrete vacío y pulsa «Bobina acabada»")


def estimar_sin_laminado(seg, bobinas):
    """Impresión sin .3mf (reimpresión desde la pantalla o vigilante apagado): solo con un
    slot fiable se puede estimar con el contador. Devuelve movimientos o []."""
    vistos = [s for s in (seg.get("slots_vistos") or []) if s]
    ci, cf = seg.get("cum_inicio"), seg.get("cum_fin")
    if len(set(vistos)) != 1 or ci is None or cf is None or seg.get("huecos"):
        return []
    e = vistos[0]
    b = bobinas.get(e)
    if not b:
        return []
    fil = b["filament"]
    g = round(gramos_desde_metros(cf - ci, float(fil.get("diameter") or 1.75), float(fil.get("density") or 1.24)), 2)
    return [{"extrusor": e, "bobina": b["id"], "tipo": "uso", "g": g, "g_laminador": None,
             "perfil": "estimado con el contador"}] if g > 0 else []


# -------------------------------------------------------- aplicar y deshacer
def aplicar(sp, movimientos):
    """Escribe en Spoolman una a una comprobando cada escritura. Valida todas antes.
    Devuelve (antes {id: bobina}, despues {id: bobina}, hechos [ids], fallo|None)."""
    antes = {}
    for m in movimientos:
        b = sp.bobina(m["bobina"])
        if b is None:
            return {}, {}, [], f"no existe la bobina #{m['bobina']}"
        if b.get("archived"):
            return {}, {}, [], f"la bobina #{m['bobina']} está archivada"
        antes[m["bobina"]] = b
    despues, hechos = {}, []
    for m in movimientos:
        b = antes[m["bobina"]]
        try:
            if m["tipo"] == "vaciar":
                sp.modificar(b["id"], {"used_weight": b["initial_weight"], "archived": True})
                d = sp.bobina(b["id"])
                ok = abs(d["remaining_weight"]) <= TOLERANCIA_G and d.get("archived")
            elif m["tipo"] == "agotar":     # v6.1: a 0 g sin archivar; g = lo que cambia, para poder deshacer
                m["g"] = round(b["initial_weight"] - b["used_weight"], 2)
                sp.modificar(b["id"], {"used_weight": b["initial_weight"]})
                d = sp.bobina(b["id"])
                ok = abs(d["remaining_weight"]) <= TOLERANCIA_G
            else:
                sp.usar(b["id"], m["g"])
                d = sp.bobina(b["id"])
                # v6.1: se mira lo usado; Spoolman nunca muestra un restante por debajo de 0
                ok = abs(d["used_weight"] - (b["used_weight"] + m["g"])) <= TOLERANCIA_G
        except Exception as e:
            return antes, despues, hechos, f"#{b['id']}: {e}"
        hechos.append(b["id"])
        despues[b["id"]] = d
        if not ok:
            return antes, despues, hechos, f"#{b['id']}: Spoolman no muestra lo esperado tras escribir"
    return antes, despues, hechos, None


def deshacer(sp, movimientos, hechos):
    """Revierte por diferencia (no borra descuentos posteriores). Devuelve lista de fallos."""
    fallos = []
    for m in reversed([m for m in movimientos if m["bobina"] in hechos]):
        try:
            b = sp.bobina(m["bobina"])
            if m["tipo"] == "vaciar":
                sp.modificar(b["id"], {"used_weight": round(b["used_weight"] - m["g"], 2), "archived": False})
            else:
                sp.modificar(b["id"], {"used_weight": round(b["used_weight"] - m["g"], 2)})
        except Exception as e:
            fallos.append(f"#{m['bobina']}: {e}")
    return fallos
