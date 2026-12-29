"""Página de bobina: ficha, lista, extrusores y acciones."""

import configparser
import json
import re
import os
import secrets
import unicodedata
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for

import altas as al
import boquillas as bq
import pantalla as pt
import trabajos as tr
from configuracion import cargar_config, leer_coste
from db import BaseDatos
from impresora import Impresora
from seguridad import Limitador, comprobar_pin
from spoolman import ErrorSpoolman, Spoolman, extra

VERSION = "v6.6"
N_CAJAS = 20                       # cajas F1–F20 (v5.2; antes F1–F10)
UBICACIONES = [f"Caja F{i}" for i in range(1, N_CAJAS + 1)] + ["Bolsa"]
AVISO_CAJA = {"": 0, "COMPRAR": 1, "RECAMBIO": 2, "VARIAS": 3}   # códigos de /api/cajas
CAMPOS_EXTRA = {"fecha_secado": "Fecha de secado", "fecha_bolsa": "Fecha al vacío"}
DESHACIBLES = {"carga", "descarga", "ubicación", "báscula", "secado", "vacío", "acabada",
               "tara de grupo", "archivada"}

ESTADOS_TRABAJO = {
    "enviado": "Enviado, esperando a que empiece",
    "imprimiendo": "Imprimiendo",
    "aplicado": "Aplicado",
    "pendiente": "PENDIENTE de revisar",
    "sin_consumo": "Sin consumo",
    "descartado": "Descartado",
    "deshecho": "Deshecho",
    "caducado": "No llegó a imprimirse",
}
ORIGENES = {"vigilante": "laminado del PC", "reimpresion": "reimpresión desde la impresora",
            "sin_laminado": "sin laminado"}

AYUDAS = {
    "restante": "Gramos de filamento que quedan en la bobina, sin contar el carrete (tara). "
                "Se descuenta al imprimir y se corrige con la báscula.",
    "inicial": "Gramos netos de filamento cuando se pesó la bobina al darla de alta.",
    "usado": "Gramos gastados desde el alta: impresiones, purgas de carga y correcciones.",
    "tara": "Peso del carrete vacío. Restante = peso en báscula − tara. "
            "Si es provisional, se corrige pesando el carrete cuando se acabe.",
    "ubicacion": "Dónde se guarda la bobina: una caja de filamento (F1–F20) o una bolsa al vacío. "
                 "Mientras se seca o imprime conserva la ubicación de donde vino.",
    "extrusor": "Extrusor en el que se confirmó la carga leyendo la etiqueta. "
                "El sistema descuenta de esta bobina lo que imprima ese extrusor.",
    "secado": "Última vez que se marcó como secada y días transcurridos.",
    "bolsa": "Última vez que se envasó al vacío y días transcurridos.",
    "acabada": "Pesa el carrete vacío. La bobina queda a 0 g y archivada, y su tara pasa a ser la medida. "
               "Si la tara era provisional, se puede aplicar a las demás bobinas del mismo grupo.",
}


def crear_app(cfg=None, cliente=None, impresora=None):
    cfg = cfg or cargar_config(generar_token=True)
    cfg.setdefault("token", "")
    cfg.setdefault("umbral_compra_g", 150.0)
    cfg.setdefault("umbral_bajo_g", 150.0)
    cfg.setdefault("umbral_retal_g", 50.0)
    cfg.setdefault("aviso_boquilla_h", 400.0)
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=cfg["clave"],
        PERMANENT_SESSION_LIFETIME=timedelta(days=cfg["dias_sesion"]),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    Path(cfg["db"]).parent.mkdir(parents=True, exist_ok=True)
    db = BaseDatos(cfg["db"])
    sp = cliente or Spoolman(cfg["spoolman_url"])
    if impresora is None and cfg.get("impresora_ip") and cfg.get("impresora_serie") and cfg.get("impresora_codigo"):
        impresora = Impresora(cfg["impresora_ip"], cfg["impresora_serie"], cfg["impresora_codigo"], timeout=3)
    limitador = Limitador()
    cache_avisos = {"t": None, "n": None}       # v6.3: número del menú, para no consultar Spoolman en cada página
    app.extensions["pagina"] = {"cfg": cfg, "db": db, "sp": sp, "impresora_real": impresora}

    # ------------------------------------------------------------ utilidades
    def autorizado():
        return session.get("autorizado") is True

    def requiere_pin(vista):
        @wraps(vista)
        def envoltura(*a, **k):
            if not autorizado():
                return redirect(url_for("pin", siguiente=request.path))
            return vista(*a, **k)
        return envoltura
    app.requiere_pin = requiere_pin   # para los pasos siguientes (acciones)

    def dias_desde(texto):
        if not texto:
            return None
        try:
            return (date.today() - date.fromisoformat(str(texto)[:10])).days
        except ValueError:
            return None

    def resumen(b):
        fil = b.get("filament") or {}
        resto = b.get("remaining_weight")
        color = str(fil.get("color_hex") or "")
        try:
            nominal = float(fil.get("weight") or 0)
        except (TypeError, ValueError):
            nominal = 0.0
        return {
            # v6, solo para mostrar. La barra va sobre el peso nominal: initial_weight es menor si se dio de alta empezada
            "color": color[:6] if re.fullmatch(r"[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?", color) else "",
            "nominal": nominal,
            "pct": None if resto is None or nominal <= 0 else max(0, min(100, round(100 * resto / nominal))),
            "poco": resto is not None and not b.get("archived") and resto < cfg["umbral_bajo_g"],
            "id": b["id"],
            "ref": fil.get("id"),
            "nombre": fil.get("name") or f"Filamento #{fil.get('id')}",
            "material": fil.get("material") or "",
            "restante": b.get("remaining_weight"),
            "inicial": b.get("initial_weight"),
            "usado": b.get("used_weight"),
            "tara": b.get("spool_weight"),
            "tara_provisional": extra(b, "tara_provisional") in (True, "true"),
            "ubicacion": b.get("location") or "sin ubicación",
            "archivada": b.get("archived"),
            "extrusor": db.extrusor_de(b["id"]),
            "secado": extra(b, "fecha_secado"),
            "dias_secado": dias_desde(extra(b, "fecha_secado")),
            "bolsa": extra(b, "fecha_bolsa"),
            "dias_bolsa": dias_desde(extra(b, "fecha_bolsa")),
            "comentario": b.get("comment") or "",
            "marca": ((fil.get("vendor") or {}).get("name") or ""),
            "grupo_tara": extra(fil, "grupo_tara") or "",
        }

    def token_csrf():
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        return session["csrf"]

    def accion(vista):
        """POST con PIN y token CSRF."""
        @wraps(vista)
        def envoltura(*a, **k):
            if not autorizado():
                return redirect(url_for("pin", siguiente=url_for("ficha", id_bobina=k.get("id_bobina", 0))))
            if request.form.get("csrf") != session.get("csrf"):
                abort(400)
            return vista(*a, **k)
        return envoltura

    def volver(id_bobina):
        """Tras cargar o descargar: a Extrusores si se pidió desde allí (v6.2); si no, a la ficha."""
        if request.form.get("volver") == "extrusores":
            return redirect(url_for("extrusores"))
        return redirect(url_for("ficha", id_bobina=id_bobina))

    def filtrar(bobinas, q):
        """Resúmenes de las bobinas que contienen todas las palabras de la búsqueda."""
        palabras, salida = normalizar(q).split(), []
        for b in bobinas:
            r = resumen(b)
            r["texto"] = normalizar(f"#{r['id']} {r['id']} {r['nombre']} {r['marca']} {r['material']} "
                                    f"{r['ubicacion']} " + (f"E{r['extrusor']}" if r["extrusor"] else ""))
            if all(p in r["texto"] for p in palabras):
                salida.append(r)
        return salida

    def obtener(id_bobina):
        b = sp.bobina(id_bobina)
        if b is None:
            abort(404)
        return b

    def umbral_compra(fil):
        """Gramos por debajo de los que hay que comprar la referencia: el campo umbral_compra del filamento en
        Spoolman o, si no lo tiene, umbral_compra_g de la configuración. Las marcadas «No reponer» no avisan."""
        if fil.get("id") in (db.ajuste("no_reponer") or []):
            return 0.0
        try:
            return float(extra(fil, "umbral_compra"))
        except (TypeError, ValueError):
            return cfg["umbral_compra_g"]

    def reunir_avisos():
        """v6.3: todo lo que enseña la página Avisos. «n» cuenta solo lo que pide hacer algo."""
        todas = sp.todas()
        activas = [b for b in todas if not b.get("archived")]
        refs = {}
        for b in todas:
            fil = b.get("filament") or {}
            x = refs.setdefault(fil.get("id"), {"ref": fil.get("id"), "fil": fil, "total": 0.0, "activas": 0, "r": None})
            if x["r"] is None or not b.get("archived"):
                x["r"] = resumen(b)
            if not b.get("archived"):
                x["activas"] += 1
                x["total"] += max(0.0, b.get("remaining_weight") or 0.0)
        silenciadas = db.ajuste("no_reponer") or []
        comprar = sorted((x for x in refs.values() if x["total"] < umbral_compra(x["fil"])),
                         key=lambda x: (x["total"], x["r"]["nombre"]))
        no_reponer = sorted((x for x in refs.values() if x["ref"] in silenciadas), key=lambda x: x["r"]["nombre"])

        retales, revisar, cajas = {}, [], {}
        for b in sorted(activas, key=lambda b: b["id"]):
            r = resumen(b)
            resto = r["restante"]
            if r["ubicacion"].startswith("Caja "):
                cajas.setdefault(r["ubicacion"], []).append(r)
            if resto is None:
                continue
            if resto <= 0:
                revisar.append({"id": r["id"], "texto": f"#{r['id']} {r['nombre']} está a 0 g"
                                + (f" y cargada en E{r['extrusor']}" if r["extrusor"] else "")
                                + ": «Bobina acabada» si se terminó, o «Corregir con báscula» si le queda"})
            elif resto < cfg["umbral_retal_g"]:
                retales.setdefault(r["material"] or "Sin material", []).append(r)
        for caja, bs in cajas.items():
            if len(bs) > 1:
                revisar.append({"id": bs[0]["id"], "texto": f"{caja} tiene {len(bs)} bobinas: "
                                + ", ".join(f"#{r['id']}" for r in bs)})
        pendientes = db.contar_pendientes()
        grupos = [{"material": m, "bobinas": sorted(bs, key=lambda r: r["restante"]),
                   "suma": sum(r["restante"] for r in bs)} for m, bs in sorted(retales.items())]
        boquillas = [f for f in bq.resumen(db, cfg["aviso_boquilla_h"]) if f["avisa"]]          # v6.4
        n = len(comprar) + len(grupos) + len(revisar) + len(boquillas) + (1 if pendientes else 0)
        cache_avisos.update(t=datetime.now(), n=n)
        return {"n": n, "comprar": comprar, "no_reponer": no_reponer, "retales": grupos, "revisar": revisar,
                "boquillas": boquillas,
                "taras": [r for r in map(resumen, activas) if r["tara_provisional"]],
                "archivadas": [b for b in todas if b.get("archived")]}

    def numero_avisos():
        """Para el menú: de hace como mucho 60 s. None (sin número) si Spoolman no responde."""
        t = cache_avisos["t"]
        if t is None or (datetime.now() - t).total_seconds() > 60:
            cache_avisos.update(t=datetime.now(), n=None)
            try:
                reunir_avisos()
            except Exception:
                pass
        return cache_avisos["n"]

    @app.after_request
    def caducar_avisos(r):
        if request.method == "POST":
            cache_avisos["t"] = None
        return r

    @app.context_processor
    def comunes():
        return {"autorizado": autorizado(), "ayudas": AYUDAS, "g": formato_g, "eur": formato_eur, "horas": formato_h, "kg": formato_kg,
                "csrf": token_csrf(), "ubicaciones": UBICACIONES, "version": VERSION,
                "pendientes": db.contar_pendientes(), "estados_trabajo": ESTADOS_TRABAJO,
                "origenes": ORIGENES, "numero_avisos": numero_avisos}

    def escribir_extra(b, valores):
        """Spoolman sustituye el diccionario 'extra' entero: se mezcla con lo que hay."""
        faltan = [k for k in valores if k in CAMPOS_EXTRA and k not in campos_creados]
        if faltan:
            existentes = sp.campos()
            for i, k in enumerate(faltan):
                if k not in existentes:
                    sp.crear_campo(k, CAMPOS_EXTRA[k], orden=100 + i)
                campos_creados.add(k)
        mezcla = dict(b.get("extra") or {})
        for k, v in valores.items():
            mezcla[k] = json.dumps(v)
        return sp.modificar(b["id"], {"extra": mezcla})

    campos_creados = set()

    @app.errorhandler(ErrorSpoolman)
    def sin_spoolman(e):
        if request.path.startswith("/api/"):
            return {"error": str(e)}, 503
        return render_template("error.html", mensaje=str(e)), 503

    # ------------------------------------------------------------------ rutas
    @app.route("/")
    def lista():
        q = (request.args.get("q") or "").strip()
        grupos = {u: [] for u in UBICACIONES}
        otras = {}
        for r in filtrar(sp.bobinas(), q):
            (grupos if r["ubicacion"] in grupos else otras).setdefault(r["ubicacion"], []).append(r)
        for v in list(grupos.values()) + list(otras.values()):
            v.sort(key=lambda r: r["nombre"])
        return render_template("lista.html", grupos=grupos, otras=otras, q=q)

    @app.route("/b/<int:id_bobina>")
    def ficha(id_bobina):
        b = sp.bobina(id_bobina)
        if b is None:
            abort(404)
        ultima = db.ultima_accion(id_bobina)
        deshacible = ultima["id"] if ultima and not ultima["deshecha"] and ultima["tipo"] in DESHACIBLES else None
        return render_template("ficha.html", b=resumen(b), acciones=db.acciones(id_bobina), deshacible=deshacible,
                               enlace_spoolman=f"{cfg['spoolman_web'].rstrip('/')}/spool/show/{id_bobina}")

    # ------------------------------------------------- v6.5: alta de bobinas
    def cajas_libres():
        ocupadas = {al.simple(b.get("location")) for b in sp.bobinas()}
        return [u for u in UBICACIONES if u == "Bolsa" or al.simple(u) not in ocupadas]

    def datos_alta(id_filamento):
        """Lo que hace falta para el formulario. id_filamento None = referencia nueva."""
        filamentos = sp.filamentos()
        todas = sp.todas()
        por_grupo, por_filamento = al.taras(todas, db.cierres())
        d = {"filamentos": filamentos, "todas": todas, "por_grupo": por_grupo, "libres": cajas_libres(),
             "fil": None, "tara": None}
        if id_filamento is not None:
            d["fil"] = next((f for f in filamentos if f["id"] == id_filamento), None)
            if d["fil"] is None:
                abort(404)
            grupo = extra(d["fil"], "grupo_tara")
            d["tara"] = por_grupo.get(grupo) if grupo else por_filamento.get(id_filamento)
        else:
            d["fabricantes"] = sp.fabricantes()
            d["grupos"] = al.grupos(filamentos, por_grupo)
            d["marcas"] = sorted({v["name"] for v in d["fabricantes"]}, key=al.simple)
            d["materiales"] = sorted({f["material"] for f in filamentos if f.get("material")} | set(al.DENSIDADES))
        return d

    @app.get("/nueva")
    @requiere_pin
    def nueva():
        """Elegir la referencia de la bobina nueva: todas las de Spoolman, también las que ya no tienen bobinas."""
        q = (request.args.get("q") or "").strip()
        activas = {}
        for b in sp.bobinas():
            fid = (b.get("filament") or {}).get("id")
            activas[fid] = activas.get(fid, 0) + 1
        filas = []
        for f in sorted(sp.filamentos(), key=lambda f: al.simple(f.get("name"))):
            r = resumen({"id": 0, "filament": f})
            texto = normalizar(f"{r['nombre']} {r['marca']} {r['material']}")
            if all(p in texto for p in normalizar(q).split()):
                filas.append({**r, "activas": activas.get(f["id"], 0)})
        return render_template("nueva.html", filas=filas, q=q)

    @app.get("/nueva/<int:id_filamento>")
    @requiere_pin
    def nueva_bobina(id_filamento):
        return render_template("nueva_datos.html", d=datos_alta(id_filamento), v={})

    @app.get("/nueva/referencia")
    @requiere_pin
    def nueva_referencia():
        return render_template("nueva_datos.html", d=datos_alta(None), v={})

    @app.post("/nueva/guardar")
    def nueva_guardar():
        """Sin «confirmar» enseña el resumen; con él, da de alta. Las dos veces se comprueba todo de nuevo."""
        if not autorizado():
            return redirect(url_for("pin", siguiente=url_for("nueva")))
        if request.form.get("csrf") != session.get("csrf"):
            abort(400)
        v = {k: x for k, x in request.form.items() if k not in ("csrf", "confirmar", "visto", "volver")}
        try:
            id_filamento = int(v["ref"]) if v.get("ref") else None
        except ValueError:
            abort(400)
        if request.form.get("volver") == "1":        # empieza de nuevo: el resumen dará otra clave
            v.pop("alta", None)
            return render_template("nueva_datos.html", d=datos_alta(id_filamento), v=v)
        with al.CERROJO:            # la segunda pulsación espera aquí y encuentra la bobina ya creada
            return guardar_alta(v, id_filamento)

    def guardar_alta(v, id_filamento):
        clave = v.get("alta") or ""
        if clave and not re.fullmatch(r"[0-9a-f]{32}", clave):
            abort(400)
        alta = db.alta(clave) if clave else None
        if alta and alta["bobina_id"]:
            flash(f"Esta bobina ya estaba dada de alta como #{alta['bobina_id']}: no se ha repetido.")
            return redirect(url_for("nueva_hecha", id_bobina=alta["bobina_id"]))

        d = datos_alta(id_filamento)
        ref, fil = None, d["fil"]
        try:
            if fil is None:
                # tras un corte, la referencia puede estar ya creada: no cuenta como repetida
                creada = alta and next((f for f in d["filamentos"] if alta["id_catalogo"]
                                        and extra(f, "id_catalogo") == alta["id_catalogo"]), None)
                otros = [f for f in d["filamentos"] if f is not creada]
                ref = al.leer_referencia(v, otros, d["fabricantes"])
                fil = creada
                nominal, tara = ref["nominal"], d["por_grupo"].get(ref["grupo"])
            else:
                nominal, tara = float(fil.get("weight") or 0), d["tara"]
            try:
                bruto = leer_peso(v.get("bruto", ""))
            except ValueError as x:
                raise ValueError(f"{x} Escribe el peso en gramos, por ejemplo 1181,4.")
            c = al.calcular(bruto, nominal, tara, v.get("sin_abrir") == "1")
            ubicacion = v.get("ubicacion", "")
            if ubicacion not in UBICACIONES:
                raise ValueError("Elige dónde la guardas.")
            hecha = al.ya_creada(d["todas"], alta, fil["id"], c, ubicacion) if alta and fil else None
            if hecha is None and ubicacion not in d["libres"]:
                raise ValueError(f"{ubicacion} ya está ocupada: elige otra.")
        except ValueError as x:
            return render_template("nueva_datos.html", d=d, v=v, error=str(x)), 400

        visto = f"{c['tara']}|{c['neto']}|{c['provisional']}"
        iguales = [b for b in d["todas"] if fil and not b.get("archived")
                   and (b.get("filament") or {}).get("id") == fil["id"]]

        def resumen_alta(error=None):
            v["alta"] = clave or secrets.token_hex(16)
            return render_template("nueva_resumen.html", v=v, ref=ref, c=c, visto=visto, ubicacion=ubicacion, error=error,
                                   nombre=ref["nombre"] if ref else fil.get("name"), nominal=nominal,
                                   iguales=[resumen(b) for b in iguales],
                                   gemela=any(b.get("initial_weight") == c["neto"] and not b.get("used_weight") for b in iguales))

        if request.form.get("confirmar") != "1":
            return resumen_alta()
        if not clave:
            abort(400)
        if request.form.get("visto") != visto:
            return resumen_alta("Los datos de Spoolman han cambiado mientras tanto: revisa las cifras y confirma otra vez.")
        try:
            if alta is None:
                db.empezar_alta(clave, max([b["id"] for b in d["todas"]] or [0]))
            if fil is None:
                idc = (alta or {}).get("id_catalogo") or al.reservar_id_catalogo(db, d["filamentos"])
                db.completar_alta(clave, id_catalogo=idc)
                fil = al.crear_referencia(sp, ref, idc, cfg["umbral_compra_g"])
            db.completar_alta(clave, filamento_id=fil["id"])
            b = hecha or al.crear_bobina(sp, fil["id"], c, ubicacion)
        except ErrorSpoolman as x:
            return resumen_alta(f"No se ha podido confirmar el alta. {x}. Pulsa otra vez «Dar de alta»: "
                                "si ya se había guardado algo, no se repite."), 503
        db.completar_alta(clave, bobina_id=b["id"])
        detalle = (f"báscula {formato_g(c['bruto'])} − tara {formato_g(c['tara'])}{' provisional' if c['provisional'] else ''} "
                   f"= {formato_g(c['neto'])} → {ubicacion}")
        db.anotar(b["id"], "alta", detalle, "{}", json.dumps({**c, "location": ubicacion, "referencia_nueva": bool(ref)}))
        flash(f"Hecho: bobina #{b['id']} dada de alta.")
        return redirect(url_for("nueva_hecha", id_bobina=b["id"], **({"ref": 1} if ref else {})))

    @app.get("/nueva/hecha/<int:id_bobina>")
    def nueva_hecha(id_bobina):
        b = obtener(id_bobina)
        fil = b.get("filament") or {}
        return render_template("nueva_hecha.html", b=resumen(b), ref=request.args.get("ref") == "1",
                               p=pt.datos(fil, sp.filamentos()))

    # --------------------------------------- v6.6: pantalla de las cajas
    @app.get("/pantalla")
    def pantalla():
        """Lo que la Nextion sabe de cada referencia; las que faltan por rellenar, primero."""
        filamentos = sp.filamentos()
        filas = [{"id": f["id"], "nombre": f.get("name") or f"Filamento #{f['id']}", "material": f.get("material") or "",
                  **pt.datos(f, filamentos)} for f in filamentos]
        filas.sort(key=lambda x: (x["sale"], pt.FAMILIAS.index(x["familia"]) if x["familia"] else -1, al.simple(x["nombre"])))
        return render_template("pantalla.html", filas=filas, fuera=pt.catalogo(filamentos)[2])

    @app.route("/pantalla/<int:id_filamento>", methods=["GET", "POST"])
    @requiere_pin
    def pantalla_ref(id_filamento):
        filamentos = sp.filamentos()
        fil = next((f for f in filamentos if f["id"] == id_filamento), None)
        if fil is None:
            abort(404)
        d = pt.datos(fil, filamentos)
        if request.method == "GET":
            v = {k: "" if d[k] is None else str(d[k]) for k in ("familia", "hr_ok", "hr_secar", "secado_c", "secado_h")}
            v["confirmado"] = "1" if d["confirmado"] else ""
            v.update({f"linea{i}": x for i, x in enumerate(d["corto"].split("|"), 1)})
            return render_template("pantalla_ref.html", fil=fil, d=d, v=v, familias=pt.FAMILIAS)
        if request.form.get("csrf") != session.get("csrf"):
            abort(400)
        try:
            valores = pt.leer(request.form)
        except ValueError as x:
            return render_template("pantalla_ref.html", fil=fil, d=d, v=request.form, familias=pt.FAMILIAS, error=str(x)), 400
        if pt.guardar(sp, fil, valores) is None:
            abort(404)
        flash(f"Guardado: {fil.get('name')}. La pantalla lo recoge en 5 minutos como máximo.")
        return redirect(url_for("pantalla"))

    @app.get("/api/catalogo")
    def api_catalogo():
        """v6.6: catálogo para el ESP32, en texto. Formato en pantalla.catalogo(). Sin token, como /api/cajas."""
        return pt.catalogo(sp.filamentos())[0], 200, {"Content-Type": "text/plain; charset=utf-8"}

    @app.route("/extrusores")
    def extrusores():
        cargas = db.cargas()
        filas = []
        for e in range(1, 5):
            c = cargas.get(e)
            b = sp.bobina(c["bobina_id"]) if c else None
            filas.append({"extrusor": e, "b": resumen(b) if b else None,
                          "fecha": c["fecha"] if c else None})
        retales, aviso = tr.retales_declarados(db, {f["extrusor"]: f["b"] for f in filas if f["b"]})
        return render_template("extrusores.html", filas=filas, retales=retales or [], aviso_retales=aviso,
                               boquillas=bq.resumen(db, cfg["aviso_boquilla_h"]))

    @app.get("/extrusores/<int:e>")
    @requiere_pin
    def elegir_bobina(e):
        """v6.2: elegir la bobina de un extrusor sin pasar por su ficha."""
        if e not in (1, 2, 3, 4):
            abort(404)
        q = (request.args.get("q") or "").strip()
        orden = {u: i for i, u in enumerate(UBICACIONES)}
        c = db.cargas().get(e)
        actual = sp.bobina(c["bobina_id"]) if c else None
        filas = sorted((r for r in filtrar(sp.bobinas(), q) if r["extrusor"] != e),
                       key=lambda r: (orden.get(r["ubicacion"], len(orden)), r["nombre"], r["id"]))
        return render_template("elegir.html", e=e, q=q, filas=filas, actual=resumen(actual) if actual else None)

    @app.route("/extrusores/<int:e>/boquilla", methods=["GET", "POST"])
    def boquilla(e):
        """v6.4: horas y gramos que ha pasado la boquilla, cambio de boquilla, horas previas y revisión."""
        if e not in bq.EXTRUSORES:
            abort(404)
        limite = cfg["aviso_boquilla_h"]
        if request.method == "GET":
            return render_template("boquilla.html", f=bq.resumen(db, limite)[e - 1], limite=limite,
                                   mas=bq.MAS_HORAS_REVISADA)
        if not autorizado():
            return redirect(url_for("pin", siguiente=url_for("boquilla", e=e)))
        if request.form.get("csrf") != session.get("csrf"):
            abort(400)
        que = request.form.get("que")
        if que == "cambiada":
            f = bq.cambiar(db, e, limite)
            flash(f"Hecho: boquilla nueva en E{e}. La anterior duró {formato_h(f['total_h'])} y pasó {formato_kg(f['g'])}.")
        elif que == "deshacer":
            flash(f"Deshecho: E{e} sigue con la boquilla anterior." if bq.deshacer_cambio(db, e)
                  else "No hay ningún cambio que deshacer.")
        elif que == "revisada":
            bq.revisada(db, e, limite)
            flash(f"Hecho: E{e} volverá a avisar dentro de {formato_h(bq.MAS_HORAS_REVISADA)} de uso.")
        elif que == "previas":
            t = (request.form.get("previas") or "").strip().replace(",", ".")
            if not re.fullmatch(r"\d{1,5}(\.\d+)?", t):
                flash("No se ha guardado: escribe las horas con un número, por ejemplo 80.")
            else:
                bq.poner_previas(db, e, float(t))
                flash(f"Hecho: E{e} suma {formato_h(float(t))} de antes del registro.")
        else:
            abort(400)
        return redirect(url_for("boquilla", e=e))

    @app.get("/avisos")
    def avisos():
        """v6.3: qué comprar, retales, posibles errores y taras sin medir. Al final, las bobinas archivadas,
        de la más reciente a la más antigua; las que no tienen fecha, las últimas."""
        a = reunir_avisos()
        q = (request.args.get("q") or "").strip()
        cierres = db.cierres()
        filas = filtrar(a["archivadas"], q)
        for r in filas:
            x = cierres.get(r["id"]) or {}
            r["cierre"] = (x.get("fecha") or "")[:10]
            r["tara_medida"] = x.get("tipo") == "acabada"
        filas.sort(key=lambda r: ((cierres.get(r["id"]) or {}).get("fecha") or "", r["id"]), reverse=True)
        return render_template("avisos.html", a=a, filas=filas, q=q, umbral_retal=cfg["umbral_retal_g"])

    @app.post("/avisos/reponer")
    def reponer():
        """Deja de avisar de que hay que comprar una referencia, o vuelve a avisar."""
        if not autorizado():
            return redirect(url_for("pin", siguiente=url_for("avisos")))
        if request.form.get("csrf") != session.get("csrf"):
            abort(400)
        try:
            ref = int(request.form.get("ref", ""))
        except ValueError:
            abort(400)
        lista = set(db.ajuste("no_reponer") or [])
        if request.form.get("avisar") == "1":
            lista.discard(ref)
            flash("Hecho: volverá a avisar cuando haya que comprarla.")
        else:
            lista.add(ref)
            flash("Hecho: no avisará de comprar esa referencia.")
        db.poner_ajuste("no_reponer", sorted(lista) or None)
        return redirect(url_for("avisos"))

    @app.post("/extrusores/retales")
    def declarar_retales():
        """v6.1: qué extrusores se relevan entre sí en la próxima impresión, aunque sean de referencias distintas."""
        if not autorizado():
            return redirect(url_for("pin", siguiente=url_for("extrusores")))
        if request.form.get("csrf") != session.get("csrf"):
            abort(400)
        if request.form.get("quitar") == "1":
            db.poner_ajuste("retales", None)
            flash("Hecho: ya no hay retales declarados.")
            return redirect(url_for("extrusores"))
        cargas = db.cargas()
        elegidos = sorted({int(e) for e in request.form.getlist("retal") if e in ("1", "2", "3", "4")} & set(cargas))
        if len(elegidos) < 2:
            flash("Elige al menos dos extrusores con bobina cargada.")
            return redirect(url_for("extrusores"))
        bobinas = {e: obtener(cargas[e]["bobina_id"]) for e in elegidos}
        if len({(b["filament"].get("material") or "").upper() for b in bobinas.values()}) > 1:
            flash("No se ha guardado: los retales tienen que ser del mismo material.")
            return redirect(url_for("extrusores"))
        db.poner_ajuste("retales", {"bobinas": {str(e): b["id"] for e, b in bobinas.items()},
                                    "fecha": datetime.now().isoformat(timespec="seconds")})
        flash("Hecho: " + " + ".join(f"E{e}" for e in elegidos) + " se relevan en la próxima impresión.")
        return redirect(url_for("extrusores"))

    # ---------------------------------------------------------------- acciones
    @app.post("/b/<int:id_bobina>/cargar")
    @accion
    def cargar(id_bobina):
        b = obtener(id_bobina)
        try:
            e = int(request.form.get("extrusor", ""))
        except ValueError:
            abort(400)
        if e not in (1, 2, 3, 4):
            abort(400)
        if b.get("archived"):
            flash("No se puede cargar una bobina archivada.")
            return volver(id_bobina)
        cargas = db.cargas()
        anterior_aqui = cargas.get(e, {}).get("bobina_id")
        estaba_en = db.extrusor_de(id_bobina)
        if estaba_en == e:   # doble pulsación: no repetir la purga si la carga es de hace menos de 2 min
            try:
                hace = (datetime.now() - datetime.fromisoformat(cargas[e]["fecha"])).total_seconds()
            except (KeyError, ValueError):
                hace = 9999
            if hace < 120:
                flash(f"Ya estaba registrada en E{e} hace {int(hace)} s: no se repite la purga.")
                return volver(id_bobina)
        purga = cfg["purga_carga_g"]
        antes = {"cargas": {str(k): v["bobina_id"] for k, v in cargas.items()}, "used_weight": b.get("used_weight"),
                 "purga": purga, "extrusor": e, "estaba_en": estaba_en, "anterior_aqui": anterior_aqui}
        if purga > 0:
            sp.usar(id_bobina, purga)        # primero Spoolman: si falla, no se registra nada
        db.cargar(e, id_bobina)
        despues = {"cargas": {str(k): v["bobina_id"] for k, v in db.cargas().items()},
                   "used_weight": round((b.get("used_weight") or 0) + purga, 2)}
        partes = [f"cargada en E{e}", f"purga {formato_g(purga)}"]
        if estaba_en and estaba_en != e:
            partes.append(f"quitada de E{estaba_en}")
        if anterior_aqui and anterior_aqui != id_bobina:
            partes.append(f"sustituye a #{anterior_aqui}")
            db.anotar(anterior_aqui, "sustituida", f"sustituida en E{e} por #{id_bobina}")
        db.anotar(id_bobina, "carga", ", ".join(partes), json.dumps(antes), json.dumps(despues))
        flash(f"Hecho: #{id_bobina} " + ", ".join(partes) + ".")
        return volver(id_bobina)

    @app.post("/b/<int:id_bobina>/descargar")
    @accion
    def descargar(id_bobina):
        obtener(id_bobina)
        e = db.extrusor_de(id_bobina)
        if not e:
            flash("La bobina no estaba cargada.")
        else:
            db.descargar(id_bobina)
            db.anotar(id_bobina, "descarga", f"descargada de E{e}",
                      json.dumps({"extrusor": e}), json.dumps({"extrusor": None}))
            flash(f"Hecho: #{id_bobina} descargada de E{e}.")
        return volver(id_bobina)

    @app.post("/b/<int:id_bobina>/ubicar")
    @accion
    def ubicar(id_bobina):
        b = obtener(id_bobina)
        destino = request.form.get("ubicacion", "")
        if destino not in UBICACIONES:
            abort(400)
        origen = b.get("location") or ""
        if destino == origen:
            flash(f"Ya estaba en {destino}.")
            return redirect(url_for("ficha", id_bobina=id_bobina))
        ocupantes = [o for o in sp.bobinas()
                     if destino != "Bolsa" and o.get("location") == destino and o["id"] != id_bobina]
        if ocupantes and request.form.get("mover_otras") != "1":
            return render_template("caja_ocupada.html", b=resumen(b), destino=destino,
                                   ocupantes=[resumen(o) for o in ocupantes])
        movidas = []
        for o in ocupantes:
            sp.modificar(o["id"], {"location": "Bolsa"})
            db.anotar(o["id"], "ubicación", f"{destino} → Bolsa (la ocupó #{id_bobina})",
                      json.dumps({"location": destino}), json.dumps({"location": "Bolsa"}))
            movidas.append(f"#{o['id']}")
        sp.modificar(id_bobina, {"location": destino})
        detalle = f"{origen or 'sin ubicación'} → {destino}"
        if movidas:
            detalle += f" ({', '.join(movidas)} pasa a Bolsa)"
        db.anotar(id_bobina, "ubicación", detalle, json.dumps({"location": origen}), json.dumps({"location": destino}))
        flash("Hecho: " + detalle + ".")
        return redirect(url_for("ficha", id_bobina=id_bobina))

    @app.get("/b/<int:id_bobina>/bascula")
    @requiere_pin
    def bascula(id_bobina):
        return render_template("bascula.html", b=resumen(obtener(id_bobina)), paso="pedir")

    @app.post("/b/<int:id_bobina>/bascula")
    @accion
    def bascula_post(id_bobina):
        b = obtener(id_bobina)
        r = resumen(b)
        try:
            bruto = leer_peso(request.form.get("bruto", ""))
        except ValueError as x:
            flash(f"{x} Escribe el peso en gramos, por ejemplo 1027,9.")
            return redirect(url_for("bascula", id_bobina=id_bobina))
        tara = b.get("spool_weight") or 0
        nuevo = round(bruto - tara, 2)
        actual = b.get("remaining_weight") or 0
        dif = round(nuevo - actual, 2)
        if request.form.get("confirmar") != "1":
            avisos = []
            if nuevo < 0:
                avisos.append("El peso es menor que la tara: revisa el número o la tara.")
            if abs(dif) > 50:
                avisos.append("La diferencia supera 50 g: comprueba que has pesado sin bolsa ni desecante "
                              "y que es la bobina correcta.")
            return render_template("bascula.html", b=r, paso="confirmar", bruto=bruto, tara=tara,
                                   nuevo=nuevo, actual=actual, dif=dif, avisos=avisos)
        if nuevo < 0:
            flash("No se ha guardado: el restante saldría negativo.")
            return redirect(url_for("bascula", id_bobina=id_bobina))
        inicial = b.get("initial_weight") or 0
        antes = {"used_weight": b.get("used_weight"), "initial_weight": inicial}
        if nuevo <= inicial:
            cambios = {"used_weight": round(inicial - nuevo, 2)}
        else:   # hay más filamento que el inicial registrado: se sube el inicial
            cambios = {"initial_weight": nuevo, "used_weight": 0}
        sp.modificar(id_bobina, cambios)
        detalle = (f"báscula {formato_g(bruto)} − tara {formato_g(tara)} = {formato_g(nuevo)}; "
                   f"diferencia {'+' if dif >= 0 else ''}{formato_g(dif, 2)}")
        db.anotar(id_bobina, "báscula", detalle, json.dumps(antes),
                  json.dumps({**antes, **cambios, "diferencia_g": dif, "bruto_g": bruto}))
        flash("Hecho: " + detalle + ".")
        return redirect(url_for("ficha", id_bobina=id_bobina))

    # ----------------------------------------------------- secado y vacío
    @app.post("/b/<int:id_bobina>/fecha")
    @accion
    def fecha(id_bobina):
        b = obtener(id_bobina)
        cual = request.form.get("cual")
        campos = {"secado": ("fecha_secado", "secado", "Secada"), "vacio": ("fecha_bolsa", "vacío", "Al vacío")}
        if cual not in campos:
            abort(400)
        campo, tipo, texto = campos[cual]
        hoy = date.today().isoformat()
        previo = extra(b, campo)
        escribir_extra(b, {campo: hoy})
        db.anotar(id_bobina, tipo, f"{texto} hoy ({hoy})", json.dumps({"campo": campo, "valor": previo}),
                  json.dumps({"campo": campo, "valor": hoy}))
        flash(f"Hecho: {texto.lower()} hoy.")
        return redirect(url_for("ficha", id_bobina=id_bobina))

    # ------------------------------------------- bobina acabada (tara real)
    def hermanas_provisionales(b):
        grupo = extra(b.get("filament") or {}, "grupo_tara")
        if not grupo:
            return []
        return [o for o in sp.bobinas()
                if o["id"] != b["id"] and extra(o.get("filament") or {}, "grupo_tara") == grupo
                and extra(o, "tara_provisional") in (True, "true")]

    @app.get("/b/<int:id_bobina>/acabada")
    @requiere_pin
    def acabada(id_bobina):
        return render_template("acabada.html", b=resumen(obtener(id_bobina)), paso="pedir")

    @app.post("/b/<int:id_bobina>/acabada")
    @accion
    def acabada_post(id_bobina):
        b = obtener(id_bobina)
        if b.get("archived"):
            flash("La bobina ya está archivada.")
            return redirect(url_for("ficha", id_bobina=id_bobina))
        try:
            vacia = round(leer_peso(request.form.get("vacia", "")), 1)
        except ValueError as x:
            flash(f"{x} Escribe el peso del carrete vacío en gramos, por ejemplo 168,5.")
            return redirect(url_for("acabada", id_bobina=id_bobina))
        tara_antes = b.get("spool_weight") or 0
        provisional = extra(b, "tara_provisional") in (True, "true")
        d = round(vacia - tara_antes, 1)
        hermanas = hermanas_provisionales(b) if provisional else []
        filas = [{"r": resumen(o), "nuevo_restante": round((o.get("remaining_weight") or 0) - (vacia - (o.get("spool_weight") or 0)), 2)}
                 for o in hermanas]
        if request.form.get("confirmar") != "1":
            avisos = []
            if not 50 <= vacia <= 400:
                avisos.append("Ese peso es raro para un carrete vacío (lo normal: 100–350 g). Revisa el número.")
            return render_template("acabada.html", b=resumen(b), paso="confirmar", vacia=vacia,
                                   tara_antes=tara_antes, d=d, provisional=provisional, filas=filas, avisos=avisos)
        if not 50 <= vacia <= 400:
            flash("No se ha guardado: peso del carrete fuera de 50–400 g.")
            return redirect(url_for("acabada", id_bobina=id_bobina))
        # 1. la bobina acabada: 0 g, tara real, archivada, fuera del extrusor
        e = db.extrusor_de(id_bobina)
        antes = {"used_weight": b.get("used_weight"), "initial_weight": b.get("initial_weight"),
                 "spool_weight": tara_antes, "tara_provisional": provisional, "extrusor": e,
                 "restante": b.get("remaining_weight")}
        mezcla = dict(b.get("extra") or {})
        mezcla["tara_provisional"] = json.dumps(False)
        sp.modificar(id_bobina, {"used_weight": b.get("initial_weight") or 0, "spool_weight": vacia,
                                 "archived": True, "extra": mezcla})
        if e:
            db.descargar(id_bobina)
        detalle = (f"acabada: carrete {formato_g(vacia)} (tara antes {formato_g(tara_antes)}); "
                   f"Spoolman decía que quedaban {formato_g(b.get('remaining_weight'), 2)}")
        db.anotar(id_bobina, "acabada", detalle, json.dumps(antes),
                  json.dumps({"used_weight": b.get("initial_weight") or 0, "spool_weight": vacia, "archived": True}))
        # 2. las del mismo grupo con tara provisional: cambia la tara y el filamento real
        aplicadas = []
        if request.form.get("aplicar_grupo") == "1":
            for o in hermanas:
                t0 = o.get("spool_weight") or 0
                ini0 = o.get("initial_weight") or 0
                ini1 = round(ini0 - (vacia - t0), 2)   # el neto del alta se calculó con la tara provisional
                m = dict(o.get("extra") or {})
                m["tara_provisional"] = json.dumps(False)
                sp.modificar(o["id"], {"spool_weight": vacia, "initial_weight": ini1, "extra": m})
                db.anotar(o["id"], "tara de grupo",
                          f"tara {formato_g(t0)} → {formato_g(vacia)} medida en #{id_bobina}; "
                          f"inicial {formato_g(ini0)} → {formato_g(ini1)}",
                          json.dumps({"spool_weight": t0, "initial_weight": ini0, "tara_provisional": True}),
                          json.dumps({"spool_weight": vacia, "initial_weight": ini1, "tara_provisional": False}))
                aplicadas.append(f"#{o['id']}")
        flash("Hecho: bobina acabada y archivada." +
              (f" Tara aplicada a {', '.join(aplicadas)}." if aplicadas else ""))
        return redirect(url_for("ficha", id_bobina=id_bobina))

    # ---------------------------------------------------------- archivar
    @app.post("/b/<int:id_bobina>/archivar")
    @accion
    def archivar(id_bobina):
        b = obtener(id_bobina)
        if request.form.get("confirmar") != "1":
            return render_template("archivar.html", b=resumen(b))
        e = db.extrusor_de(id_bobina)
        sp.modificar(id_bobina, {"archived": True})
        if e:
            db.descargar(id_bobina)
        db.anotar(id_bobina, "archivada", "archivada sin pesar" + (f" (estaba en E{e})" if e else ""),
                  json.dumps({"archived": False, "extrusor": e}), json.dumps({"archived": True}))
        flash("Hecho: bobina archivada.")
        return redirect(url_for("ficha", id_bobina=id_bobina))

    # ---------------------------------------------------------- deshacer
    @app.post("/b/<int:id_bobina>/deshacer")
    @accion
    def deshacer(id_bobina):
        b = obtener(id_bobina)
        a = db.ultima_accion(id_bobina)
        try:
            pedida = int(request.form.get("accion", ""))
        except ValueError:
            abort(400)
        if not a or a["id"] != pedida or a["deshecha"] or a["tipo"] not in DESHACIBLES:
            flash("Esa acción ya no se puede deshacer (no es la última de la bobina).")
            return redirect(url_for("ficha", id_bobina=id_bobina))
        antes, despues, t = json.loads(a["antes"]), json.loads(a["despues"]), a["tipo"]
        hecho = ""
        if t == "carga":
            e = antes["extrusor"]
            if db.extrusor_de(id_bobina) == e:
                db.quitar_extrusor(e)
            if antes.get("anterior_aqui") and antes["anterior_aqui"] != id_bobina \
                    and db.extrusor_de(antes["anterior_aqui"]) is None and e not in db.cargas():
                db.poner_carga(e, antes["anterior_aqui"])
            if antes.get("estaba_en") and antes["estaba_en"] != e and antes["estaba_en"] not in db.cargas():
                db.poner_carga(antes["estaba_en"], id_bobina)
            if antes.get("purga"):
                sp.modificar(id_bobina, {"used_weight": round((b.get("used_weight") or 0) - antes["purga"], 2)})
            hecho = f"carga en E{e} deshecha, purga devuelta"
        elif t == "descarga":
            e = antes["extrusor"]
            if e in db.cargas():
                flash(f"No se puede deshacer: E{e} ya tiene otra bobina.")
                return redirect(url_for("ficha", id_bobina=id_bobina))
            db.poner_carga(e, id_bobina)
            hecho = f"vuelve a E{e}"
        elif t == "ubicación":
            sp.modificar(id_bobina, {"location": antes.get("location") or ""})
            hecho = f"vuelve a {antes.get('location') or 'sin ubicación'}"
        elif t == "báscula":
            cambios = {"used_weight": round((b.get("used_weight") or 0)
                                            - ((despues.get("used_weight") or 0) - (antes.get("used_weight") or 0)), 2)}
            if despues.get("initial_weight") != antes.get("initial_weight"):
                cambios["initial_weight"] = round((b.get("initial_weight") or 0)
                                                  - (despues["initial_weight"] - antes["initial_weight"]), 2)
            sp.modificar(id_bobina, cambios)
            hecho = "corrección de báscula deshecha"
        elif t in ("secado", "vacío"):
            escribir_extra(b, {antes["campo"]: antes["valor"] or ""})
            hecho = f"fecha de {t} restaurada"
        elif t == "acabada":
            m = dict(b.get("extra") or {})
            m["tara_provisional"] = json.dumps(bool(antes.get("tara_provisional")))
            sp.modificar(id_bobina, {"archived": False, "spool_weight": antes["spool_weight"],
                                     "used_weight": antes["used_weight"], "extra": m})
            hecho = "vuelve a estar activa con su tara anterior (las del grupo se deshacen en su ficha)"
        elif t == "tara de grupo":
            m = dict(b.get("extra") or {})
            m["tara_provisional"] = json.dumps(True)
            ini = round((b.get("initial_weight") or 0) + (antes["initial_weight"] - despues["initial_weight"]), 2)
            sp.modificar(id_bobina, {"spool_weight": antes["spool_weight"], "initial_weight": ini, "extra": m})
            hecho = "tara provisional restaurada"
        elif t == "archivada":
            sp.modificar(id_bobina, {"archived": False})
            hecho = "vuelve a estar activa"
        db.marcar_deshecha(a["id"])
        db.anotar(id_bobina, "deshacer", f"{t}: {hecho}")
        flash(f"Deshecho: {hecho}.")
        return redirect(url_for("ficha", id_bobina=id_bobina))

    # ---------------------------------------------------- API (script y puente)
    @app.get("/api/extrusores")
    def api_extrusores():
        """{"1": id_bobina, ...} según las cargas registradas en la página."""
        return {str(e): c["bobina_id"] for e, c in db.cargas().items()}

    @app.get("/api/cajas")
    def api_cajas():
        """Para la pantalla de las cajas (ESP32): una entrada por caja F1…F20, en orden.
        Respuesta compacta (~1 kB) para no parsear en el ESP32 el JSON completo de Spoolman:
          c   número de caja · b id de bobina (0 = sin bobina) · cat id_catalogo del filamento (0 = sin dato)
          g   gramos restantes (entero, null si Spoolman no lo da) · a aviso (AVISO_CAJA)
        Avisos: COMPRAR si el total de la referencia (todas sus bobinas activas) < umbral_compra(filamento);
        si no, RECAMBIO si la bobina de la caja < umbral_bajo_g y queda otra de la misma referencia;
        VARIAS si hay más de una bobina activa con la misma caja (error de ubicación).
        Con ?f=txt responde en texto plano (lo que usa el ESP32, sin biblioteca JSON):
          primera línea "v1;crc" (crc del catálogo, v6.6: si cambia, el ESP32 pide /api/catalogo); después una línea por caja "c;b;cat;g;a" (g = -1 si no hay dato)."""
        bobinas = sp.bobinas()
        por_ref = {}
        for b in bobinas:
            fid = (b.get("filament") or {}).get("id")
            por_ref[fid] = por_ref.get(fid, 0.0) + max(0.0, b.get("remaining_weight") or 0.0)
        cajas = []
        for n in range(1, N_CAJAS + 1):
            aqui = [b for b in bobinas if (b.get("location") or "") == f"Caja F{n}"]
            if not aqui:
                cajas.append({"c": n, "b": 0, "cat": 0, "g": None, "a": 0})
                continue
            b = min(aqui, key=lambda x: x["id"])
            fil = b.get("filament") or {}
            resto = b.get("remaining_weight")
            try:
                cat = int(extra(fil, "id_catalogo") or 0)
            except (TypeError, ValueError):
                cat = 0
            aviso = ""
            if len(aqui) > 1:
                aviso = "VARIAS"
            elif por_ref.get(fil.get("id"), 0.0) < umbral_compra(fil):
                aviso = "COMPRAR"
            elif resto is not None and resto < cfg["umbral_bajo_g"] and \
                    por_ref.get(fil.get("id"), 0.0) - max(0.0, resto) > 0:
                aviso = "RECAMBIO"
            cajas.append({"c": n, "b": b["id"], "cat": cat,
                          "g": None if resto is None else int(round(max(0.0, resto))),
                          "a": AVISO_CAJA[aviso]})
        if request.args.get("f") == "txt":
            try:
                cabecera = "v1;" + pt.catalogo(sp.filamentos())[1]
            except ErrorSpoolman:           # sin catálogo, los gramos salen igual
                cabecera = "v1"
            lineas = [cabecera] + [f"{x['c']};{x['b']};{x['cat']};{-1 if x['g'] is None else x['g']};{x['a']}"
                               for x in cajas]
            return "\n".join(lineas) + "\n", 200, {"Content-Type": "text/plain; charset=utf-8"}
        return {"v": 1, "cajas": cajas}

    @app.post("/api/movimiento")
    def api_movimiento():
        """Anota en el historial de la bobina un descuento hecho por el script o el puente.
        Solo escribe en el historial de la página (no toca Spoolman); se valida la bobina."""
        d = request.get_json(silent=True) or {}
        try:
            id_bobina = int(d["bobina"])
            gramos = float(d["gramos"])
        except (KeyError, TypeError, ValueError):
            return {"error": "faltan 'bobina' y 'gramos'"}, 400
        if sp.bobina(id_bobina) is None:
            return {"error": "no existe la bobina"}, 404
        tipo = "vaciada" if d.get("tipo") == "vaciar" else "impresión"
        if tipo == "vaciada":
            detalle = "vaciada"
        elif gramos < 0:
            detalle = f"+{formato_g(-gramos, 2)} devueltos"
        else:
            detalle = f"−{formato_g(gramos, 2)}"
        for clave, texto in (("extrusor", "E"), ("archivo", ""), ("origen", "")):
            if d.get(clave):
                detalle += f" · {texto}{str(d[clave])[:120]}"
        db.anotar(id_bobina, tipo, detalle, "{}", json.dumps({"gramos": gramos}))
        return {"ok": True}

    # ------------------------------------------------------------ trabajos
    @app.post("/api/laminado")
    def api_laminado():
        """El vigilante envía el .3mf (cuerpo binario). Requiere la cabecera X-Token."""
        if not cfg["token"] or not secrets.compare_digest(request.headers.get("X-Token", ""), cfg["token"]):
            return {"error": "token no válido"}, 403
        datos = request.get_data()
        if not datos or len(datos) > 200 * 1024 * 1024:
            return {"error": "archivo vacío o demasiado grande"}, 400
        try:
            id_t, comp = tr.recibir_laminado(db, sp, app.extensions["pagina"].get("impresora_real"), datos,
                                             request.args.get("nombre", "laminado.3mf"),
                                             cfg.get("reserva_g", 10.0),
                                             cfg["coste"] if "coste" in cfg else leer_coste())
        except ErrorSpoolman:
            raise
        except Exception as e:      # zip dañado, faltan metadatos...
            return {"error": f"no se pudo leer el .3mf: {e}"}, 400
        return {"trabajo": id_t, "bloqueos": comp["bloqueos"], "avisos": comp["avisos"], "info": comp["info"],
                "extrusores": comp.get("extrusores", []), "coste": comp.get("coste")}

    @app.get("/api/huella/<huella>")
    def api_huella(huella):
        """¿Este G-code ya está descontado por el puente? (lo consulta el script antes de aplicar)."""
        return {"aplicado": db.huella_aplicada(huella)}

    @app.get("/trabajos")
    def lista_trabajos():
        return render_template("trabajos.html", trabajos=db.trabajos(50))

    @app.get("/trabajos/<int:id_t>")
    def ver_trabajo(id_t):
        t = db.trabajo(id_t)
        if t is None:
            abort(404)
        return render_template("trabajo.html", t=t)

    def accion_trabajo(vista):
        @wraps(vista)
        def envoltura(id_t):
            if not autorizado():
                return redirect(url_for("pin", siguiente=url_for("ver_trabajo", id_t=id_t)))
            if request.form.get("csrf") != session.get("csrf"):
                abort(400)
            if db.trabajo(id_t) is None:
                abort(404)
            return vista(id_t)
        return envoltura

    @app.post("/trabajos/<int:id_t>/aplicar")
    @accion_trabajo
    def aplicar_trabajo(id_t):
        estado = tr.aplicar(db, sp, id_t, motivo="manual")
        flash("Hecho: descuento aplicado." if estado == "aplicado" else
              "No se ha aplicado del todo: revisa el detalle del trabajo.")
        return redirect(url_for("ver_trabajo", id_t=id_t))

    @app.post("/trabajos/<int:id_t>/descartar")
    @accion_trabajo
    def descartar_trabajo(id_t):
        tr.descartar(db, id_t)
        flash("Hecho: trabajo descartado (no se descuenta nada).")
        return redirect(url_for("ver_trabajo", id_t=id_t))

    @app.post("/trabajos/<int:id_t>/deshacer")
    @accion_trabajo
    def deshacer_trabajo(id_t):
        estado, fallos = tr.deshacer(db, sp, id_t)
        flash("Hecho: descuento deshecho." if estado == "deshecho" else "No se pudo deshacer: " + "; ".join(fallos))
        return redirect(url_for("ver_trabajo", id_t=id_t))

    @app.route("/pin", methods=["GET", "POST"])
    def pin():
        siguiente = request.values.get("siguiente") or url_for("lista")
        if not siguiente.startswith("/") or siguiente.startswith("//"):
            siguiente = url_for("lista")
        error = None
        if request.method == "POST":
            if limitador.bloqueado():
                error = f"Demasiados intentos. Espera {limitador.segundos_restantes()} s."
            elif comprobar_pin(request.form.get("pin", ""), cfg["pin_hash"]):
                limitador.acierto()
                session.permanent = True
                session["autorizado"] = True
                return redirect(siguiente)
            else:
                limitador.fallo()
                error = ("PIN incorrecto." if not limitador.bloqueado()
                         else f"Demasiados intentos. Espera {limitador.segundos_restantes()} s.")
        return render_template("pin.html", error=error, siguiente=siguiente)

    @app.route("/salir")
    def salir():
        session.clear()
        return redirect(url_for("lista"))

    @app.route("/salud")
    def salud():
        return {"ok": True, "hora": datetime.now().isoformat(timespec="seconds")}

    @app.errorhandler(404)
    def no_existe(e):
        return render_template("error.html", mensaje="No existe esa bobina en Spoolman (o esa página)."), 404

    return app


def normalizar(texto):
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def leer_peso(texto):
    """'1181,4', '1.181,4', '1181.4 g' o '1181,4,' → 1181.4. ValueError con el motivo si no es un peso."""
    t = (texto or "").strip()
    limpio = re.sub(r"\s*g?$", "", t, flags=re.I).rstrip(".,").strip()
    if re.fullmatch(r"\d{1,3}(\.\d{3})+,\d+", limpio):      # punto de miles y coma decimal
        limpio = limpio.replace(".", "")
    if not limpio:
        raise ValueError("No has escrito ningún peso.")
    if not re.fullmatch(r"\d+([.,]\d+)?", limpio):
        raise ValueError(f"«{t[:20]}» no es un peso válido.")
    return float(limpio.replace(",", "."))


def formato_h(x):
    """Horas: con un decimal por debajo de 10."""
    return (f"{x:.1f}" if 0.05 <= x < 9.95 else f"{x:.0f}").replace(".", ",") + " h"


def formato_kg(x):
    """Gramos en kg con dos decimales; por debajo de 10 g, en gramos."""
    return (f"{x:.0f} g" if x < 9.5 else f"{x / 1000:.2f} kg").replace(".", ",")


def formato_eur(x, dec=2):
    if x is None:
        return "—"
    return f"{x:,.{dec}f}".replace(",", " ").replace(".", ",") + " €"


def formato_g(x, dec=1):
    if x is None:
        return "—"
    return f"{x:,.{dec}f}".replace(",", " ").replace(".", ",") + " g"


if __name__ == "__main__":
    from waitress import serve
    serve(crear_app(), host="0.0.0.0", port=int(os.environ.get("PUERTO", "7913")))
