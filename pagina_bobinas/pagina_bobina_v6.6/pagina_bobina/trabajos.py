"""Trabajos de impresión: recibir laminado, empezar, seguir, terminar, aplicar, deshacer.
Lo usan la página (acciones manuales y API) y el puente (automático)."""

from datetime import datetime

import nucleo

AVISO_A_MITAD = "el seguimiento empezó con la impresión ya avanzada: el contador no es completo"
VENTANA_ENVIO_MIN = 60      # un laminado recibido espera hasta 60 min a que empiece la impresión
VENTANA_ADOPCION_S = 180    # v6.1: margen para un laminado que llega con la impresión ya empezada
HUECO_MAX_S = 30            # sin lecturas más tiempo durante la impresión = hueco


def ahora():
    return datetime.now()


def bobinas_cargadas(db, sp):
    """{extrusor: bobina de Spoolman} según las cargas registradas en la página."""
    out = {}
    for e, c in db.cargas().items():
        b = sp.bobina(c["bobina_id"])
        if b is not None:
            out[e] = b
    return out


def retales_declarados(db, bobinas):
    """v6.1: (extrusores, aviso). Solo valen si en esos extrusores siguen las mismas bobinas."""
    r = db.ajuste("retales")
    if not r:
        return None, None
    if any((bobinas.get(int(e)) or {}).get("id") != b for e, b in r["bobinas"].items()):
        return None, "los retales declarados no coinciden con las bobinas cargadas: vuelve a declararlos en Extrusores"
    return sorted(int(e) for e in r["bobinas"]), None


def comprobar(db, lam, bobinas, slots, reserva_g=10.0):
    retales, aviso = retales_declarados(db, bobinas)
    comp = nucleo.comprobar(lam, bobinas, slots, reserva_g, db.huella_aplicada(lam["huella"]), retales)
    if aviso:
        comp["avisos"].append(aviso)
    return comp


# ------------------------------------------------------------ recibir laminado
def recibir_laminado(db, sp, impresora, datos, nombre, reserva_g=10.0, coste_cfg=None):
    """Lo llama la API cuando el vigilante envía el .3mf. Devuelve (id, comprobación).
    v5.5: el .3mf no se guarda; lo que hace falta después (gramos, perfiles, huella) queda en la base de datos."""
    lam = nucleo.leer_3mf(datos)
    bobinas = bobinas_cargadas(db, sp)
    slots = {}
    if impresora is not None:
        try:
            slots = nucleo.info_slots(impresora.detalle())["slots"]
        except Exception:
            slots = {}
    comp = comprobar(db, lam, bobinas, slots, reserva_g)
    if coste_cfg is not None:                                   # v5.4
        comp["coste"] = nucleo.calcular_coste(lam, bobinas, coste_cfg)
        for x in comp.get("extrusores", []):
            x["eur"] = comp["coste"]["extrusores"].get(str(x["extrusor"]))
    id_t = db.crear_trabajo("enviado", "vigilante", nombre=nombre[:200], huella=lam["huella"],
                            laminado=lam, comprobacion=comp,
                            bobinas={str(e): b for e, b in bobinas.items()})
    return id_t, comp


# ------------------------------------------------------- empezar un trabajo
def elegir_laminado(db, det):
    """Empareja la impresión que empieza con un laminado recibido. Devuelve (trabajo, aviso)."""
    t = laminado_por_tiempo(db, det.get("estimatedTime") or 0)
    if t is not None:
        return t, None
    et = det.get("estimatedTime") or 0
    enviados = enviados_recientes(db)
    if len(enviados) == 1:
        return enviados[0], (f"la previsión del laminador ({enviados[0]['laminado'].get('prediccion_s')} s) "
                             f"no coincide con la de la impresora ({et} s)")
    return None, None


def enviados_recientes(db):
    limite = ahora().timestamp() - VENTANA_ENVIO_MIN * 60
    return [t for t in db.trabajos(20, "enviado")
            if datetime.fromisoformat(t["creado"]).timestamp() >= limite]


def laminado_por_tiempo(db, et):
    """El laminado recibido más reciente cuya previsión coincide con la de la impresora, o None."""
    for t in enviados_recientes(db):
        p = t["laminado"].get("prediccion_s") or 0
        if p and abs(et - p) <= max(10, 0.05 * p):
            return t
    return None


def adoptar_laminado(db, id_t, seg, det):
    """v6.1: si la impresión empezó antes de que llegara su laminado, se tomó por reimpresión o sin laminado.
    Si el laminado llega en los primeros minutos, el seguimiento pasa a su trabajo. Devuelve su id o None."""
    if seg.get("estimada") is None or \
            ahora().timestamp() - datetime.fromisoformat(seg["inicio"]).timestamp() > VENTANA_ADOPCION_S:
        return None
    actual = db.trabajo(id_t)
    if actual["origen"] not in ("reimpresion", "sin_laminado"):
        return None
    t = laminado_por_tiempo(db, seg["estimada"])
    if t is None:
        return None
    bobinas = {int(e): b for e, b in actual["bobinas"].items()}      # las que había al empezar
    comp = comprobar(db, t["laminado"], bobinas, nucleo.info_slots(det)["slots"])
    if nucleo.progreso_valido(det.get("printProgress")) > 0.02 and seg.get("a_mitad"):
        comp["avisos"].append(AVISO_A_MITAD)
    db.actualizar_trabajo(t["id"], estado="imprimiendo", archivo=actual["archivo"], comprobacion=comp,
                          bobinas=actual["bobinas"], seguimiento=seg)
    db.actualizar_trabajo(id_t, estado="descartado", seguimiento={}, resultado={
        "movimientos": [], "bloqueos": [], "avisos": [], "sin_consumo": False,
        "info": [f"el laminado llegó con la impresión empezada: sigue en el trabajo #{t['id']}"]})
    return t["id"]


def empezar(db, sp, det):
    """La impresora empieza a imprimir: crea o activa el trabajo. Devuelve su id."""
    archivo = det.get("printFileName") or ""
    t, aviso = elegir_laminado(db, det)
    bobinas = bobinas_cargadas(db, sp)
    slots = nucleo.info_slots(det)["slots"]
    seg = {"cum_inicio": det.get("cumulativeFilament"), "cum_ant": det.get("cumulativeFilament"),
           "slot_ant": 0, "slots_vistos": [], "metros_slot": {}, "ultimo_progreso": 0.0, "huecos": [],
           "t_ultima": ahora().timestamp(), "inicio": ahora().isoformat(timespec="seconds"),
           "orden_slots": [], "estimada": det.get("estimatedTime"), "s_slot": {}, "st_ant": det.get("status")}
    a_mitad = nucleo.progreso_valido(det.get("printProgress")) > 0.02
    seg["a_mitad"] = a_mitad
    if t is not None:
        comp = comprobar(db, t["laminado"], bobinas, slots)
        if aviso:
            comp["avisos"].append(aviso)
        if a_mitad:
            comp["avisos"].append(AVISO_A_MITAD)
        db.actualizar_trabajo(t["id"], estado="imprimiendo", archivo=archivo, comprobacion=comp,
                              bobinas={str(e): b for e, b in bobinas.items()}, seguimiento=seg)
        return t["id"]
    # sin laminado nuevo: ¿reimpresión de algo conocido?
    previo = next((x for x in db.trabajos(200) if x["archivo"] == archivo and x["laminado"]), None) if archivo else None
    if previo:
        comp = comprobar(db, previo["laminado"], bobinas, slots)
        comp["avisos"].append(f"reimpresión de '{archivo}' sin laminado nuevo (trabajo #{previo['id']}): confírmala")
        return db.crear_trabajo("imprimiendo", "reimpresion", nombre=previo["nombre"], archivo=archivo,
                                huella=previo["huella"], laminado=previo["laminado"], comprobacion=comp,
                                bobinas={str(e): b for e, b in bobinas.items()}, seguimiento=seg)
    comp = {"bloqueos": [], "avisos": ["impresión sin laminado (¿vigilante apagado?): solo se puede estimar con el contador"],
            "info": [], "usados": {}, "reservas": {}}
    return db.crear_trabajo("imprimiendo", "sin_laminado", archivo=archivo, comprobacion=comp,
                            bobinas={str(e): b for e, b in bobinas.items()}, seguimiento=seg)


# ------------------------------------------------------- seguir y terminar
def seguir(seg, det):
    """Actualiza el seguimiento con una lectura de la impresora. Devuelve True si hubo hueco."""
    t = ahora().timestamp()
    dt = t - (seg.get("t_ultima") or t)
    hueco = dt > HUECO_MAX_S
    # v6.4: segundos imprimiendo con cada extrusor. Sin pausas ni huecos, y solo en trabajos empezados con la v6.4
    if "s_slot" in seg and not hueco and dt > 0 and seg.get("slot_ant") and seg.get("st_ant") == "printing":
        k = str(seg["slot_ant"])
        seg["s_slot"][k] = round(seg["s_slot"].get(k, 0.0) + dt, 1)
    if hueco:
        seg["huecos"].append({"desde": datetime.fromtimestamp(seg["t_ultima"]).isoformat(timespec="seconds"),
                              "segundos": round(t - seg["t_ultima"])})
    seg["t_ultima"] = t
    slot = nucleo.info_slots(det)["slot"]
    cum = det.get("cumulativeFilament")
    if cum is not None and seg.get("cum_ant") is not None and cum > seg["cum_ant"]:
        destino = str(seg.get("slot_ant") or slot)
        seg["metros_slot"][destino] = seg["metros_slot"].get(destino, 0.0) + (cum - seg["cum_ant"])
        orden = seg.setdefault("orden_slots", [])        # v6.1: extrusores por orden de su último gasto
        if int(destino) in orden:
            orden.remove(int(destino))
        orden.append(int(destino))
    if cum is not None:
        seg["cum_ant"] = cum
    st = det.get("status")
    if st in nucleo.ESTADOS_ACTIVOS:
        if slot and slot not in seg["slots_vistos"]:
            seg["slots_vistos"].append(slot)
        p = nucleo.progreso_valido(det.get("printProgress"))
        if p:
            seg["ultimo_progreso"] = p
    seg["slot_ant"] = slot if st in nucleo.ESTADOS_ACTIVOS else 0
    seg["st_ant"] = st
    return hueco


def terminar(db, sp, id_t, det, aplicar_auto=True):
    """La impresión ha terminado (completed/cancel) o se ha perdido: calcula y aplica o deja pendiente."""
    t = db.trabajo(id_t)
    seg = t["seguimiento"]
    seg.update(estado_final=det.get("status") if det else None,
               progreso_final=nucleo.progreso_valido((det or {}).get("printProgress")),
               cum_fin=(det or {}).get("cumulativeFilament"), fin=ahora().isoformat(timespec="seconds"))
    bobinas = {int(e): b for e, b in t["bobinas"].items()}
    r = db.ajuste("retales")            # v6.1: la declaración vale para un trabajo; si se cancela, sigue puesta
    if r and t["comprobacion"].get("retales") and seg["estado_final"] == "completed" and \
            r["fecha"] <= (seg.get("inicio") or ""):
        db.poner_ajuste("retales", None)
    if t["origen"] == "sin_laminado":
        movs = nucleo.estimar_sin_laminado(seg, bobinas) if seg["estado_final"] == "completed" else []
        res = {"movimientos": movs, "bloqueos": [] if movs else ["no se puede estimar: varios extrusores, huecos o carga sin registrar"],
               "avisos": list(t["comprobacion"]["avisos"]), "info": [], "sin_consumo": False}
        db.actualizar_trabajo(id_t, estado="pendiente", seguimiento=seg, resultado=res)
        return "pendiente"
    res = nucleo.calcular(t["laminado"], bobinas, t["comprobacion"], seg)
    if res["sin_consumo"]:
        db.actualizar_trabajo(id_t, estado="sin_consumo", seguimiento=seg, resultado=res)
        return "sin_consumo"
    if res.get("relevo_retales") and not db.relevo_retales_validado():
        aplicar_auto = False
        res["info"].append("primer relevo con retales: compáralo con la báscula antes de aplicarlo")
    db.actualizar_trabajo(id_t, estado="pendiente", seguimiento=seg, resultado=res)
    if aplicar_auto and t["origen"] == "vigilante" and not res["bloqueos"] and not res["avisos"]:
        return aplicar(db, sp, id_t, motivo="automático")
    return "pendiente"


# ---------------------------------------------- aplicar, deshacer, descartar
def aplicar(db, sp, id_t, motivo="manual"):
    t = db.trabajo(id_t)
    if t["estado"] != "pendiente":
        return t["estado"]
    movs = t["resultado"].get("movimientos") or []
    if not movs:
        return "pendiente"
    # v6.1: lo que ya se escribió en un intento anterior no se repite
    previo = t["aplicacion"].get("hechos") or []
    try:
        antes, despues, hechos, fallo = nucleo.aplicar(sp, [m for m in movs if m["bobina"] not in previo])
    except Exception as e:      # Spoolman caído al validar: no se ha escrito nada
        antes, despues, hechos, fallo = {}, {}, [], str(e)
    nuevos, hechos = hechos, previo + hechos
    ap = {"motivo": motivo, "hechos": hechos, "fallo": fallo, "fecha": ahora().isoformat(timespec="seconds"),
          "antes": {str(k): v.get("remaining_weight") for k, v in antes.items()},
          "despues": {str(k): v.get("remaining_weight") for k, v in despues.items()}}
    for m in movs:
        if m["bobina"] in nuevos:
            texto = {"vaciar": "vaciada (relevo)",
                     "agotar": f"retal agotado: a 0 g (gastó {nucleo.num(m.get('g_medido'))} g)"
                     }.get(m["tipo"], f"−{nucleo.num(m['g'])} g")
            db.anotar(m["bobina"], "impresión", f"{texto} · E{m['extrusor']} · {t['archivo'] or t['nombre']} · trabajo #{id_t}")
    estado = "aplicado" if hechos and not fallo else "pendiente"
    db.actualizar_trabajo(id_t, estado=estado, aplicacion=ap, resultado=t["resultado"])
    return estado


def deshacer(db, sp, id_t):
    t = db.trabajo(id_t)
    if t["estado"] != "aplicado":
        return t["estado"], []
    movs = t["resultado"].get("movimientos") or []
    hechos = t["aplicacion"].get("hechos") or []
    fallos = nucleo.deshacer(sp, movs, hechos)
    for m in movs:
        if m["bobina"] in hechos:
            db.anotar(m["bobina"], "impresión deshecha", f"+{nucleo.num(m['g'])} g devueltos · trabajo #{id_t}")
    ap = dict(t["aplicacion"], deshecho=ahora().isoformat(timespec="seconds"), fallos_deshacer=fallos)
    db.actualizar_trabajo(id_t, estado="deshecho" if not fallos else "aplicado", aplicacion=ap)
    return ("deshecho" if not fallos else "aplicado"), fallos


def descartar(db, id_t):
    t = db.trabajo(id_t)
    if t["estado"] in ("pendiente", "enviado"):
        db.actualizar_trabajo(id_t, estado="descartado")
        return "descartado"
    return t["estado"]


def caducar_enviados(db):
    limite = ahora().timestamp() - VENTANA_ENVIO_MIN * 60
    for t in db.trabajos(50, "enviado"):
        if datetime.fromisoformat(t["creado"]).timestamp() < limite:
            db.actualizar_trabajo(t["id"], estado="caducado")
