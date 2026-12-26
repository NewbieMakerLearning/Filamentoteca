#!/usr/bin/env python3
"""vigilante.py v3.1 - Envía al servidor cada laminado que Flash Studio manda a la impresora.

Va en la carpeta del script (spoolman\\) y usa su config.ini:
  [pagina]  url, token        (token: el de ~/pagina_bobina/data/token_api.txt en el servidor)
  [prueba]  carpeta_slice     (vacío = %LOCALAPPDATA%\\Temp\\orca-flashforge\\slice)

Se arranca solo al iniciar sesión (acceso directo con pythonw.exe en la carpeta Inicio).
Solo hace falta en el momento de enviar: después se puede apagar el PC; el puente del servidor
sigue la impresión. Registro en vigilante.log.

v2 (21-12-2026): el aviso es una ventana propia (tkinter) siempre encima, letra 12, cabecera
azul/roja, nombre del filamento destacado con su color de Spoolman, y gramos en azul si queda
suficiente (al menos el margen, 10 g) o en rojo si no. Con la página v5.3 usa los datos por
extrusor de /api/laminado; con páginas anteriores los saca de las frases de «info».
v3 (21-12-2026): con la página v5.4 añade el coste estimado (filamento por extrusor, luz y desgaste).
v3.1 (22-12-2026): sin consola, todo fallo se ve. Un rechazo del servidor (400/403) da un solo aviso y no
se reenvía sin fin; un error al arrancar abre ventana y queda en vigilante.log; si ya hay otro
vigilante en marcha, la segunda copia lo dice y se cierra.
Ver un aviso de ejemplo sin imprimir:  python vigilante.py --prueba   (o --prueba b)
"""

import base64
import configparser
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

VERSION = "vigilante v3.1"
BASE = Path(__file__).resolve().parent
LOG = BASE / "vigilante.log"
PUERTO_BLOQUEO = 47913       # impide dos vigilantes a la vez
REINTENTOS = 3
MARGEN_G = 10.0              # solo si la página no lo manda (anterior a v5.3); igual que reserva_g

# ------------------------------------------------------------------ aspecto del aviso
LETRA = "Segoe UI"
T_BASE, T_GRANDE = 12, 14    # puntos
AZUL = "#0054A6"             # suficiente / todo correcto
ROJO = "#C41414"             # no hay suficiente / revisa
MARINO = "#141E5A"           # nombre del filamento
GRIS = "#505050"


def log(msg):
    linea = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    try:
        if LOG.exists() and LOG.stat().st_size > 1_000_000:
            LOG.replace(LOG.with_suffix(".log.1"))
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(linea + "\n")
    except OSError:
        pass
    if sys.stdout:
        try:
            print(linea, flush=True)
        except Exception:
            pass


# ------------------------------------------------------------------ datos del aviso
def num(x, dec=1):
    return f"{x:.{dec}f}".replace(".", ",")


def eur(x):
    return "—" if x is None else f"{x:.2f}".replace(".", ",") + " €"


def _float(texto):
    return float(texto.replace(",", "."))


RE_EXTRUSOR = re.compile(r"^E(\d+): #(\d+) (.+) · (-?\d+(?:,\d+)?) g \(quedan (-?\d+(?:,\d+)?) g\)$")
RE_RESERVA = re.compile(r"^E(\d+) \(#\d+\) es la reserva de E(\d+)$")


def extrusores_desde_info(info, margen=MARGEN_G):
    """Páginas anteriores a v5.3: saca los datos de las frases «E1: #5 Nombre · 116,74 g (quedan 536,6 g)».
    Devuelve (extrusores, frases que no son de extrusor)."""
    reservas = {}
    for s in info:
        m = RE_RESERVA.match(s)
        if m:
            reservas[int(m.group(2))] = int(m.group(1))
    ext, resto_info = [], []
    for s in info:
        m = RE_EXTRUSOR.match(s)
        if not m:
            resto_info.append(s)
            continue
        e, usado, resto = int(m.group(1)), _float(m.group(4)), _float(m.group(5))
        ext.append({"extrusor": e, "bobina": int(m.group(2)), "nombre": m.group(3), "color_hex": "",
                    "usado_g": usado, "resto_g": resto, "quedara_g": round(resto - usado, 1),
                    "margen_g": margen, "suficiente": resto - usado >= margen,
                    "reserva": reservas.get(e), "suficiente_con_reserva": None})
    return ext, resto_info


def preparar_aviso(r):
    """Respuesta de /api/laminado → datos de la ventana."""
    bloqueos, avisos, info = r.get("bloqueos", []), r.get("avisos", []), r.get("info", [])
    ext = r.get("extrusores")
    if ext:
        _, resto_info = extrusores_desde_info(info)     # quita las frases que ya van en los bloques
    else:
        ext, resto_info = extrusores_desde_info(info)
    falta = any(not x.get("suficiente", True) for x in ext)
    problema = bool(bloqueos or avisos or falta)
    return {"tipo": "trabajo", "problema": problema, "trabajo": r.get("trabajo"),
            "bloqueos": bloqueos, "avisos": avisos, "info": resto_info, "extrusores": ext,
            "coste": r.get("coste")}


def texto_coste(k):
    """(línea principal, detalle) del coste estimado (página v5.4 o posterior)."""
    total = f"Coste estimado: {eur(k.get('total_eur'))}" + (" (incompleto)" if k.get("incompleto") else "")
    partes = [f"filamento {eur(k.get('filamento_eur'))}"]
    partes.append("luz pendiente de medir" if k.get("luz_pendiente") else f"luz {eur(k.get('luz_eur'))}")
    partes.append(f"desgaste {eur(k.get('desgaste_eur'))}")
    detalle = " · ".join(partes)
    if k.get("sin_precio"):
        detalle += " · sin precio: " + ", ".join(f"E{e}" for e in k["sin_precio"])
    return total, detalle


def texto_gramos(x, k):
    t = f"{num(x['usado_g'], 2)} g · quedan {num(x['resto_g'])} g → quedarán {num(x['quedara_g'])} g"
    if k:
        v = (k.get("extrusores") or {}).get(str(x["extrusor"]))
        t += f" · {eur(v)}" if v is not None else " · sin precio"
    return t


def texto_plano(d):
    """Mismo contenido en texto, para el registro y para el MessageBox de reserva."""
    if d.get("tipo") != "trabajo":
        return d.get("texto", "")
    lineas = [f"Trabajo #{d['trabajo']}"]
    lineas += ["BLOQUEO: " + x for x in d["bloqueos"]]
    lineas += ["AVISO: " + x for x in d["avisos"]]
    for x in d["extrusores"]:
        lineas.append(f"E{x['extrusor']}: #{x['bobina']} {x['nombre']} · {texto_gramos(x, d.get('coste'))}"
                      f" · {estado(x)[0]}")
    if d.get("coste"):
        lineas += list(texto_coste(d["coste"]))
    lineas += d["info"]
    return "\n".join(lineas)


def estado(x):
    """(texto, color) de la línea de estado de un extrusor."""
    margen = num(x.get("margen_g", MARGEN_G), 0)
    if x.get("suficiente", True):
        return "✔ suficiente", AZUL
    r = x.get("reserva")
    if r is None:
        nota = f"margen {margen} g, sin reserva"
    elif x.get("suficiente_con_reserva") is False:
        nota = f"ni con la reserva E{r}"
    else:
        nota = f"margen {margen} g; si se acaba, relevo a E{r}"
    return f"✖ no hay suficiente  ({nota})", ROJO


# ------------------------------------------------------------------ ventana
def ventana(titulo, texto, aviso=False):
    """Aviso de texto (errores del vigilante)."""
    mostrar({"tipo": "texto", "titulo": titulo, "texto": texto, "problema": aviso})


def mostrar(d):
    """Abre el aviso en un proceso aparte (si la ventana falla, el vigilante sigue). Solo Windows."""
    if os.name != "nt":
        return
    try:
        cod = base64.urlsafe_b64encode(json.dumps(d, ensure_ascii=False).encode("utf-8")).decode("ascii")
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--aviso", cod],
                         creationflags=0x08000000, close_fds=True)          # CREATE_NO_WINDOW
    except Exception as e:
        log(f"no se pudo abrir la ventana del aviso: {e}")
        _messagebox(d)


def _messagebox(d):
    def _m():
        try:
            import ctypes
            titulo = d.get("titulo") or ("Control filamentos: REVISA" if d.get("problema") else "Control filamentos: OK")
            icono = 0x30 if d.get("problema") else 0x40
            ctypes.windll.user32.MessageBoxW(0, texto_plano(d), titulo, icono | 0x40000 | 0x10000)  # encima, foco
        except Exception:
            pass
    threading.Thread(target=_m, daemon=True).start()


def ventana_tk(d):
    """La ventana en sí (proceso hijo). Siempre encima; se cierra con Aceptar, Intro o Esc."""
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)     # letra nítida con escalado de Windows
        except Exception:
            pass
    import tkinter as tk
    from tkinter import font as tkfont

    problema = bool(d.get("problema"))
    raiz = tk.Tk()
    raiz.title(d.get("titulo") or ("Control filamentos: REVISA" if problema else "Control filamentos: OK"))
    raiz.configure(bg="white")
    raiz.resizable(False, False)
    disponibles = set(tkfont.families(raiz))
    letra = LETRA if LETRA in disponibles else "TkDefaultFont"
    f_base = (letra, T_BASE)
    f_neg = (letra, T_BASE, "bold")
    f_gr = (letra, T_GRANDE, "bold")
    ancho = 600

    color = ROJO if problema else AZUL
    cab = "⚠  REVISA antes de que caliente" if problema else "✔  Todo correcto"
    if d.get("tipo") != "trabajo":
        cab = "⚠  Control filamentos" if problema else "Control filamentos"
    tk.Label(raiz, text=cab, bg=color, fg="white", font=f_gr, anchor="w", padx=20, pady=8).pack(fill="x")
    cuerpo = tk.Frame(raiz, bg="white", padx=20, pady=12)
    cuerpo.pack(fill="both")

    def etiqueta(padre, texto, fuente=f_base, fg="black", **kw):
        return tk.Label(padre, text=texto, font=fuente, fg=fg, bg="white", anchor="w", justify="left",
                        wraplength=ancho, **kw)

    if d.get("tipo") != "trabajo":
        etiqueta(cuerpo, d.get("texto", "")).pack(fill="x")
    else:
        etiqueta(cuerpo, f"Trabajo #{d.get('trabajo')}", f_gr).pack(fill="x", pady=(0, 8))
        for x in d.get("bloqueos", []):
            etiqueta(cuerpo, "✖ BLOQUEO: " + x, f_neg, ROJO).pack(fill="x", pady=2)
        for x in d.get("avisos", []):
            etiqueta(cuerpo, "⚠ AVISO: " + x, f_neg, ROJO).pack(fill="x", pady=2)
        for x in d.get("extrusores", []):
            fila = tk.Frame(cuerpo, bg="white")
            fila.pack(fill="x", pady=(10, 0))
            tk.Label(fila, text=f"E{x['extrusor']}:", font=f_gr, bg="white").pack(side="left")
            hexc = x.get("color_hex") or ""
            muestra = tk.Canvas(fila, width=22, height=22, bg="white", highlightthickness=0)
            muestra.pack(side="left", padx=(8, 8))
            if hexc:
                muestra.create_rectangle(1, 1, 21, 21, fill="#" + hexc[:6], outline="#787878", width=1)
            else:                                   # sin color en Spoolman
                muestra.create_rectangle(1, 1, 21, 21, fill="white", outline="#787878", dash=(2, 2))
                muestra.create_text(11, 11, text="?", fill=GRIS)
            tk.Label(fila, text=f"#{x['bobina']} {x['nombre']}", font=f_gr, fg=MARINO, bg="white",
                     anchor="w", justify="left", wraplength=ancho - 90).pack(side="left", fill="x")
            texto, col = estado(x)
            sangria = tk.Frame(cuerpo, bg="white", padx=48)
            sangria.pack(fill="x")
            etiqueta(sangria, texto_gramos(x, d.get("coste")), f_base, col).pack(fill="x", pady=(2, 0))
            etiqueta(sangria, texto, f_neg, col).pack(fill="x")
        if d.get("coste"):
            total, detalle = texto_coste(d["coste"])
            tk.Frame(cuerpo, bg="#D0D0D0", height=1).pack(fill="x", pady=(12, 6))
            etiqueta(cuerpo, total, f_gr, "black").pack(fill="x")
            etiqueta(cuerpo, detalle, f_base, GRIS).pack(fill="x")
        if d.get("info"):
            for x in d["info"]:
                etiqueta(cuerpo, x, f_base, GRIS).pack(fill="x", pady=(8, 0))
        if problema:
            etiqueta(cuerpo, "Si algo está mal, cancela durante el calentamiento.", f_base, "black") \
                .pack(fill="x", pady=(12, 0))

    pie = tk.Frame(raiz, bg="#F0F0F0", padx=20, pady=12)
    pie.pack(fill="x")
    boton = tk.Button(pie, text="Aceptar", font=f_base, width=10, command=raiz.destroy, default="active")
    boton.pack(side="right")
    for tecla in ("<Return>", "<KP_Enter>", "<Escape>"):
        raiz.bind(tecla, lambda _e: raiz.destroy())

    raiz.update_idletasks()
    w, h = raiz.winfo_reqwidth(), raiz.winfo_reqheight()
    x0 = max(0, (raiz.winfo_screenwidth() - w) // 2)
    y0 = max(0, (raiz.winfo_screenheight() - h) // 3)
    raiz.geometry(f"+{x0}+{y0}")
    raiz.attributes("-topmost", True)               # por encima de cualquier ventana
    raiz.lift()

    def al_frente():
        raiz.attributes("-topmost", True)
        raiz.lift()
        raiz.focus_force()
        boton.focus_set()
    raiz.after(100, al_frente)
    raiz.after(1000, al_frente)                     # por si otra ventana se puso encima al abrir
    if os.name == "nt":
        try:
            import winsound
            winsound.MessageBeep(0x30 if problema else 0x40)
        except Exception:
            pass
    raiz.mainloop()


def proceso_aviso(cod):
    d = json.loads(base64.urlsafe_b64decode(cod.encode("ascii")).decode("utf-8"))
    try:
        ventana_tk(d)
    except Exception as e:
        log(f"ventana tkinter falló ({e}): uso MessageBox")
        if os.name == "nt":
            import ctypes
            titulo = d.get("titulo") or ("Control filamentos: REVISA" if d.get("problema") else "Control filamentos: OK")
            ctypes.windll.user32.MessageBoxW(0, texto_plano(d), titulo,
                                             (0x30 if d.get("problema") else 0x40) | 0x40000 | 0x10000)


EJEMPLOS = {
    "a": {"trabajo": 30, "bloqueos": [], "avisos": [], "info": [
        "E1: #5 SUNLU PLA Matte Black · 116,74 g (quedan 536,6 g)",
        "E2: #30 SUNLU PETG transparente · 3,68 g (quedan 935,4 g)"]},
    "b": {"trabajo": 30, "bloqueos": [], "avisos": ["FALTA FILAMENTO en E1: quedarían -18,5 g y no hay reserva"],
          "info": ["E1: #5 SUNLU PLA Matte Black · 116,74 g (quedan 98,2 g)",
                   "E2: #30 SUNLU PETG transparente · 3,68 g (quedan 935,4 g)"]},
}
COLORES_EJEMPLO = {5: "1C1C1C", 30: "E8EEF0"}
COSTE_EJEMPLO = {"horas": 5.2, "extrusores": {"1": 1.8678, "2": 0.0736}, "sin_precio": [],     # precios inventados
                 "filamento_eur": 1.9414, "luz_eur": None, "luz_pendiente": True, "desgaste_eur": 0.0,
                 "total_eur": 1.9414, "incompleto": True}


def ejemplo(caso):
    d = preparar_aviso(EJEMPLOS[caso])
    for x in d["extrusores"]:
        x["color_hex"] = COLORES_EJEMPLO.get(x["bobina"], "")
    d["coste"] = COSTE_EJEMPLO
    return d


# ------------------------------------------------------------------ vigilancia
def cargar_config(ruta=BASE / "config.ini"):
    cp = configparser.ConfigParser()
    if not cp.read(ruta, encoding="utf-8"):
        raise SystemExit(f"No existe {ruta}")
    url = cp.get("pagina", "url", fallback="").strip().rstrip("/")
    token = cp.get("pagina", "token", fallback="").strip()
    carpeta = cp.get("prueba", "carpeta_slice", fallback="").strip() or \
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "Temp" / "orca-flashforge" / "slice")
    if not url or not token:
        raise SystemExit("Falta [pagina] url y token en config.ini")
    return {"url": url, "token": token, "carpeta": Path(carpeta)}


def enviar(cfg, ruta):
    datos = ruta.read_bytes()
    url = f"{cfg['url']}/api/laminado?nombre={urllib.parse.quote(ruta.name)}"
    req = urllib.request.Request(url, data=datos, method="POST",
                                 headers={"Content-Type": "application/octet-stream", "X-Token": cfg["token"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def esperar_estable(ruta):
    """Espera a que Flash Studio termine de escribir el archivo y sea un zip válido."""
    tam = -1
    for _ in range(60):
        time.sleep(1)
        try:
            t = ruta.stat().st_size
            if t == tam and t > 0:
                with zipfile.ZipFile(ruta) as z:
                    z.testzip()
                return True
            tam = t
        except (OSError, zipfile.BadZipFile):
            tam = -1
    return False


def procesar(cfg, ruta):
    if not esperar_estable(ruta):
        log(f"{ruta.name}: no se pudo leer (sigue cambiando o está dañado)")
        return
    r = ultimo = None
    for intento in range(1, REINTENTOS + 1):
        try:
            r = enviar(cfg, ruta)
            break
        except urllib.error.HTTPError as e:
            ultimo = f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:200]}"
            if e.code in (400, 403):
                break
        except Exception as e:
            ultimo = str(e)
        time.sleep(3 * intento)
    if r is None:
        log(f"{ruta.name}: NO enviado ({ultimo})")
        ventana("Control filamentos", f"No se ha podido enviar el laminado al servidor:\n{ultimo}\n\n"
                "La impresión no se ve afectada. El puente la verá sin laminado y la dejará pendiente.", aviso=True)
        return
    d = preparar_aviso(r)
    log(f"{ruta.name}: enviado → " + texto_plano(d).replace("\n", " | "))
    mostrar(d)


def bucle(cfg, pausa=1.0, vueltas=None):
    vistos = {}
    if cfg["carpeta"].is_dir():
        for p in cfg["carpeta"].glob("*.3mf"):      # lo anterior no se envía
            try:
                vistos[p] = p.stat().st_mtime
            except OSError:
                pass                                # borrado mientras se listaba
    log(f"{VERSION} vigilando {cfg['carpeta']} → {cfg['url']}")
    n = 0
    while vueltas is None or n < vueltas:
        n += 1
        try:
            if cfg["carpeta"].is_dir():
                for p in cfg["carpeta"].glob("*.3mf"):
                    mt = p.stat().st_mtime
                    if vistos.get(p) != mt:
                        try:
                            procesar(cfg, p)
                        except Exception as e:      # se da por visto igualmente: nunca reenviar sin fin
                            log(f"{p.name}: error al procesarlo ({type(e).__name__}: {e})")
                            ventana("Control filamentos", f"Error al procesar {p.name}:\n{type(e).__name__}: {e}\n\n"
                                    "La impresión no se ve afectada. Comprueba el trabajo en la página.", aviso=True)
                        try:
                            vistos[p] = p.stat().st_mtime
                        except OSError:
                            vistos[p] = mt
        except Exception as e:
            log(f"error: {e}")
        time.sleep(pausa)


def texto_error(e):
    """Texto del error sin copiar líneas de config.ini, que contiene credenciales."""
    if isinstance(e, configparser.Error):
        n = getattr(e, "lineno", None)
        if n is None and getattr(e, "errors", None):
            n = e.errors[0][0]
        return f"config.ini está mal escrito ({type(e).__name__}" + (f", línea {n})" if n else ")")
    if isinstance(e, SystemExit):
        return str(e)
    return f"{type(e).__name__}: {e}"


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--aviso":
        proceso_aviso(sys.argv[2])
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "--prueba":
        caso = (sys.argv[2] if len(sys.argv) >= 3 else "a").lower()
        ventana_tk(ejemplo(caso if caso in EJEMPLOS else "a"))
        return
    bloqueo = socket.socket()
    try:
        bloqueo.bind(("127.0.0.1", PUERTO_BLOQUEO))
    except OSError as e:
        log(f"ya hay otro vigilante en marcha: salgo (puerto {PUERTO_BLOQUEO}: {e})")
        ventana("Control filamentos", "Ya hay un vigilante en marcha; esta segunda copia se cierra.\n\n"
                "Si acabas de cambiar vigilante.py, cierra antes el pythonw.exe antiguo en el "
                "Administrador de tareas y vuelve a lanzarlo.", aviso=True)
        return
    try:
        bucle(cargar_config())
    except (Exception, SystemExit) as e:
        t = texto_error(e)
        log(f"el vigilante se ha parado: {t}")
        ventana("Control filamentos", f"El vigilante no está en marcha:\n{t}\n\n"
                "Hasta que se corrija y se vuelva a lanzar, no se envían los laminados.", aviso=True)


if __name__ == "__main__":
    main()
