"""Instala en el servidor una versión de la página de bobina, desde este PC.

v2 (25-12-2026): busca las versiones en pagina_bobinas/ y en pagina_bobinas/historico/.

Uso (en esta carpeta, spoolman):
    python instalar_pagina.py          -> pregunta la versión (Intro = la más alta que haya)
    python instalar_pagina.py 6.5      -> instala esa versión

Qué hace, en este orden:
    1. Comprueba la carpeta pagina_bobina_vX del PC (en pagina_bobinas o en su historico) y la envía al servidor.
    2. Comprueba que no hay ninguna impresión en marcha. Si la hay, no instala.
    3. Construye y prueba la imagen con la página todavía funcionando.
    4. Para los servicios y hace la copia ~/backup_FECHA_HORA_pagina_vX.tar.gz. Si falla, no instala.
    5. Instala, arranca y comprueba. Si algo va mal, ofrece volver a la versión anterior.

No toca config_pagina.ini ni borra copias antiguas. No guarda contraseñas: las piden ssh y sudo.
Usuario, IP y puerto del servidor: instalar_pagina.ini (si no existe, los pregunta y lo crea).
Solo usa la biblioteca estándar de Python y los programas ssh y scp de Windows.
"""
import configparser
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

CARPETA = Path(__file__).resolve().parent
PAGINAS = CARPETA.parent / "pagina_bobinas"
DONDE = (PAGINAS / "historico", PAGINAS)      # si una versión está en los dos sitios, vale la de PAGINAS
INI = CARPETA / "instalar_pagina.ini"

NECESARIOS = ("Dockerfile", "docker-compose.yml", "requirements.txt", "app.py", "puente.py",
              "templates/base.html", "static/estilo.css")
NO_ENVIAR = {"data", "tests", "__pycache__", "config_pagina.ini", "config.ini"}
VERSION_MINIMA = (5,)      # de la v4 a la v5 cambia la instalación (ver LEEME.md de la página)

# Se ejecuta en el servidor. $1 = versión que se instala; los dos archivos enviados están en ~
REMOTO = r'''#!/bin/bash
set -u -o pipefail
export TZ=Europe/Madrid
V="$1"
PAG="$HOME/pagina_bobina"
SPO="$HOME/spoolman"
TMP="$HOME/.instalar_pagina"
LOG="$HOME/instalar_pagina.log"
PARCIAL="$HOME/.instalar_pagina_copia.tar.gz"      # solo pasa a llamarse backup_… cuando está comprobada
IMG=pagina-bobina
FASE=previa          # previa -> parado -> copiando -> hecho
ANTES="?"

di()    { echo "$*"; echo "[$(date '+%F %T')] $*" >>"$LOG"; }
corre() { "$@" </dev/null >>"$LOG" 2>&1; }
no_sigo() { di "✖ $1"; exit "${2:-2}"; }
pregunta() {         # pregunta TEXTO DEFECTO(s/n) -> 0 si es que sí
    local r=""
    read -r -p "$1 " r || r=""
    r="${r:-$2}"
    [[ "$r" == [sSyY]* ]]
}
version_de() { sed -n 's/^VERSION = "\(v[0-9.]*\)".*/\1/p' "$1/app.py" 2>/dev/null | head -1; }

volver() {           # deja el programa y la imagen anteriores
    di "→ Vuelvo a la $ANTES…"
    (cd "$PAG" && corre docker compose stop)
    corre tar xzf "$TMP/codigo_anterior.tar.gz" -C "$PAG" \
        && corre docker tag "$IMG:anterior" "$IMG:latest" \
        && (cd "$PAG" && corre docker compose up -d --no-build --force-recreate) \
        && comprobar "$ANTES"
}

limpiar() { rm -rf "$TMP"; rm -f "$PARCIAL" "$HOME/instalar_pagina_$V.tar.gz" "$HOME/instalar_pagina_$V.sh"; }

al_salir() {         # también si se corta la conexión o se pulsa Ctrl+C
    local cod=$?
    trap - EXIT; trap '' HUP INT TERM
    case "$FASE" in
        parado)
            di "→ No se ha instalado nada. Arranco otra vez los servicios…"
            (cd "$SPO" && corre docker compose start) || di "✖ Spoolman no arranca: mira $LOG"
            (cd "$PAG" && corre docker compose start) || di "✖ La página no arranca: mira $LOG"
            if comprobar "$ANTES"; then di "✔ La $ANTES sigue funcionando."
            else di "✖ La $ANTES no responde bien: mira $LOG"; cod=4; fi ;;
        copiando)
            if volver; then di "✔ La $ANTES vuelve a funcionar."; [ "$cod" -eq 0 ] || cod=3
            else di "✖ La $ANTES tampoco arranca bien: mira $LOG"; cod=4; fi ;;
    esac
    limpiar
    exit "$cod"
}
trap al_salir EXIT
trap 'exit 130' HUP INT TERM

impresion() {        # escribe: libre | ocupada … | duda …
    local c
    for c in puente-filamentos pagina-bobina; do
        [ "$(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null)" = true ] || continue
        docker exec -i "$c" python - 2>>"$LOG" <<'PY' && return
from configuracion import cargar_config
from db import BaseDatos
from impresora import ErrorImpresora, Impresora
cfg = cargar_config()
t = BaseDatos(cfg["db"]).trabajos(5, "imprimiendo")
try:
    st = Impresora(cfg["impresora_ip"], cfg["impresora_serie"], cfg["impresora_codigo"]).detalle().get("status")
except ErrorImpresora:
    st = None
if t:
    print(f"ocupada: el trabajo #{t[0]['id']} está en marcha (impresora: {st or 'no responde'})")
elif st in ("ready", "completed", "cancel"):
    print("libre")
elif st in ("unzipping", "printing", "pausing", "pause", "paused", "canceling"):
    print(f"ocupada: la impresora está en «{st}»")
elif st is None:
    print("duda: la impresora no responde (¿apagada?)")
else:
    print(f"duda: la impresora está en «{st}»")
PY
    done
    echo "duda: la página no está en marcha y no puedo preguntar a la impresora"
}
comprobar_impresion() {
    local r; r="$(impresion)"
    case "$r" in
        libre)    return 0 ;;
        ocupada*) no_sigo "No instalo: ${r#ocupada: }. Espera a que termine." ;;
        *)        [ "$r" = "${DUDA_ACEPTADA:-}" ] && return 0
                  di "! ${r#duda: }."
                  pregunta "  ¿Seguro que no hay ninguna impresión en marcha? (s/N)" n \
                      || no_sigo "No instalo."
                  DUDA_ACEPTADA="$r" ;;
    esac
}

comprobar() {        # comprobar VERSION: espera hasta 90 s a que todo responda
    local quiero="$1" i pie="" motivo=""
    for i in $(seq 1 45); do
        sleep 2
        motivo=""
        pie="$(docker exec pagina-bobina python -c '
import re, urllib.request
h = urllib.request.urlopen("http://127.0.0.1:7913/", timeout=10).read().decode()
print(re.search(r"Página de bobina (v[0-9.]+)", h).group(1))' 2>>"$LOG")" || pie=""
        [ "$pie" = "$quiero" ] || motivo="la página no muestra la $quiero (pie: ${pie:-no responde})"
        if [ -z "$motivo" ]; then
            [ "$(docker inspect -f '{{.State.Running}} {{.RestartCount}}' puente-filamentos 2>/dev/null)" = "true 0" ] \
                || motivo="el puente no se mantiene en marcha"
        fi
        if [ -z "$motivo" ]; then
            docker logs --since "$(docker inspect -f '{{.State.StartedAt}}' puente-filamentos)" \
                puente-filamentos 2>&1 | grep "puente en marcha" >/dev/null || motivo="el puente no ha arrancado"
        fi
        [ -z "$motivo" ] && return 0
    done
    di "✖ $motivo"
    return 1
}

# ---- 1. Preparar ----
echo "=== $(date '+%F %T') instalar $V ===" >>"$LOG"
docker info >/dev/null 2>&1 || no_sigo "No puedo usar Docker con este usuario."
[ -f "$PAG/docker-compose.yml" ] && [ -f "$PAG/config_pagina.ini" ] || no_sigo "No encuentro la página instalada en $PAG."
[ -d "$SPO/data" ] || no_sigo "No encuentro $SPO/data."
rm -rf "$TMP"; mkdir -p "$TMP/pagina" || no_sigo "No puedo crear $TMP."
corre tar xzf "$HOME/instalar_pagina_$V.tar.gz" -C "$TMP/pagina" || no_sigo "El envío ha llegado mal."
[ "$(version_de "$TMP/pagina")" = "$V" ] || no_sigo "Lo recibido no es la $V."
ANTES="$(version_de "$PAG")"
di "Instalada: ${ANTES:-desconocida}. Se va a instalar: $V."
mayor="$(printf '%s\n%s\n' "$ANTES" "$V" | sort -V | tail -1)"
if [ "$ANTES" = "$V" ]; then
    pregunta "! Ya está instalada la $V. ¿Reinstalarla? (s/N)" n || no_sigo "No instalo."
elif [ "$mayor" != "$V" ]; then
    pregunta "! La $V es anterior a la instalada. ¿Seguir? (s/N)" n || no_sigo "No instalo."
fi

# ---- 2. Impresión en marcha ----
comprobar_impresion
di "✔ Ninguna impresión en marcha"

# ---- 3. Construir y probar con la página funcionando ----
di "→ Construyo la $V (la página sigue funcionando)…"
corre docker build -t "$IMG:candidata" "$TMP/pagina" || no_sigo "La imagen no se construye: mira $LOG."
corre docker run --rm "$IMG:candidata" python -c "import app, puente" || no_sigo "La $V no arranca: mira $LOG."
di "✔ Imagen construida y probada"

# ---- 4. Copia de seguridad ----
echo "  La copia necesita permisos de administrador del servidor:"
sudo -v || no_sigo "Sin sudo no puedo hacer la copia."
ocupa="$(sudo du -sk "$SPO/data" "$PAG" | awk '{s+=$1} END {print s}')"
libre="$(df -Pk "$HOME" | awk 'NR==2 {print $4}')"
[ "$libre" -gt $((ocupa + 512000)) ] || no_sigo "Poco espacio: quedan $((libre / 1024)) MB libres."
# El código anterior aparte, para poder volver sin tocar los datos
corre tar czf "$TMP/codigo_anterior.tar.gz" --exclude=./data --exclude=./config_pagina.ini -C "$PAG" . \
    || no_sigo "No puedo guardar el programa anterior."
corre docker tag "$IMG:latest" "$IMG:anterior" || no_sigo "No encuentro la imagen instalada."
comprobar_impresion      # la construcción puede haber tardado minutos

COPIA="$HOME/backup_$(date +%F_%H%M)_pagina_$V.tar.gz"
[ -e "$COPIA" ] && no_sigo "Ya existe $COPIA. Espera un minuto y repite."
di "→ Paro los servicios y hago la copia de seguridad…"
FASE=parado
(cd "$PAG" && corre docker compose stop) || no_sigo "No puedo parar la página."
(cd "$SPO" && corre docker compose stop) || no_sigo "No puedo parar Spoolman."
if ! { (umask 077; sudo tar czf "$PARCIAL" -C "$HOME" spoolman/data pagina_bobina 2>>"$LOG") \
       && sudo chown "$(id -u):$(id -g)" "$PARCIAL" && chmod 600 "$PARCIAL" \
       && tar tzf "$PARCIAL" >"$TMP/lista" 2>>"$LOG" \
       && grep -qx "pagina_bobina/data/pagina.db" "$TMP/lista" \
       && grep -q "^spoolman/data/.*\.db$" "$TMP/lista" \
       && mv "$PARCIAL" "$COPIA"; }; then
    no_sigo "La copia ha fallado o está incompleta: mira $LOG."
fi
di "✔ Copia: $COPIA ($(du -h "$COPIA" | cut -f1))"
(cd "$SPO" && corre docker compose start) || no_sigo "Spoolman no arranca."

# ---- 5. Instalar y comprobar ----
di "→ Instalo la $V…"
FASE=copiando
corre cp -r "$TMP/pagina/." "$PAG/" || no_sigo "No puedo copiar los archivos." 3
corre docker tag "$IMG:candidata" "$IMG:latest" || no_sigo "No puedo activar la imagen." 3
(cd "$PAG" && corre docker compose up -d --no-build) || di "✖ Docker no arranca los servicios."
if comprobar "$V"; then
    FASE=hecho
    di "✔ Página $V en marcha, con el puente funcionando"
else
    { echo "--- puente ---"; docker logs --tail 15 puente-filamentos; echo "--- página ---"
      docker logs --tail 15 pagina-bobina; } 2>&1 | tee -a "$LOG"
    if pregunta "¿Volver a la $ANTES? (S/n)" s; then exit 3; fi
    FASE=hecho
    no_sigo "Se queda la $V sin funcionar bien. Registro: $LOG" 4
fi
shopt -s nullglob
copias=("$HOME"/backup_*_pagina_*.tar.gz)
di "Copias de la página en el servidor: ${#copias[@]} ($(du -ch "${copias[@]}" | tail -1 | cut -f1)). No borro ninguna."
exit 0
'''


def salir(msg):
    print(f"✖ {msg}")
    sys.exit(1)


def numero(version):
    return tuple(int(x) for x in version.lstrip("v").split("."))


def versiones_en_pc():
    """{'v6.5': carpeta}, de menor a mayor."""
    res = {}
    for sitio in DONDE:
        for c in sitio.glob("pagina_bobina_v*"):
            v = c.name[len("pagina_bobina_"):]
            if re.fullmatch(r"v\d+(\.\d+)*", v) and numero(v) >= VERSION_MINIMA and (c / "pagina_bobina").is_dir():
                res[v] = c / "pagina_bobina"
    return dict(sorted(res.items(), key=lambda x: numero(x[0])))


def elegir_version(versiones, pedida=None):
    ultima = list(versiones)[-1]
    if pedida is None:
        print("Versiones en el PC: " + ", ".join(versiones))
        pedida = input(f"¿Qué versión instalo? (Intro = {ultima}) ").strip() or ultima
    v = "v" + pedida.strip().lower().lstrip("v")
    if v not in versiones:
        salir(f"No existe la carpeta pagina_bobina_{v}. Hay: {', '.join(versiones)}")
    return v


def comprobar_carpeta(carpeta, version):
    faltan = [n for n in NECESARIOS if not (carpeta / n).is_file()]
    if faltan:
        salir(f"A {carpeta} le faltan archivos: {', '.join(faltan)}")
    m = re.search(r'^VERSION = "(v[\d.]+)"', (carpeta / "app.py").read_text(encoding="utf-8"), re.M)
    if not m or m.group(1) != version:
        salir(f"La carpeta es {version}, pero app.py dice {m.group(1) if m else 'nada'}.")
    for f in carpeta.glob("*.py"):
        try:
            compile(f.read_text(encoding="utf-8"), f.name, "exec")
        except (SyntaxError, ValueError) as e:
            salir(f"{f.name} está dañado: {e}")


def leer_ajustes():
    cp = configparser.ConfigParser()
    if not INI.exists():
        print(f"Primera vez: datos del servidor (se guardan en {INI.name}, sin contraseña).")
        cp["chuwi"] = {"usuario": input("  Usuario: ").strip(), "ip": input("  IP: ").strip(),
                       "puerto": input("  Puerto SSH (Intro = 22): ").strip() or "22"}
    else:
        cp.read(INI, encoding="utf-8")
    try:
        u, ip, p = (cp["chuwi"][k].strip() for k in ("usuario", "ip", "puerto"))
    except KeyError as e:
        salir(f"En {INI.name} falta {e}.")
    if not (re.fullmatch(r"[A-Za-z_][\w.-]*", u) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", ip) and p.isdigit()):
        salir(f"Usuario, IP o puerto no válidos ({INI.name}).")
    if not INI.exists():
        with open(INI, "w", encoding="utf-8") as f:
            cp.write(f)
    return u, ip, p


def filtro(info):
    """Fuera datos, pruebas y configuración; permisos normales (en Windows salen todos ejecutables)."""
    partes = Path(info.name).parts
    if any(p in NO_ENVIAR for p in partes) or info.name.endswith(".pyc"):
        return None
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    info.mode = 0o755 if info.isdir() else 0o644
    return info


def main():
    if len(sys.argv) > 2:
        salir("Uso: python instalar_pagina.py [versión]")
    for programa in ("ssh", "scp"):
        if not shutil.which(programa):
            salir(f"No encuentro {programa} en este PC.")
    versiones = versiones_en_pc()
    if not versiones:
        salir(f"No hay carpetas pagina_bobina_vX en {PAGINAS} ni en su historico")
    v = elegir_version(versiones, sys.argv[1] if len(sys.argv) == 2 else None)
    comprobar_carpeta(versiones[v], v)
    print(f"✔ Carpeta correcta: {versiones[v]}")
    usuario, ip, puerto = leer_ajustes()
    destino = f"{usuario}@{ip}"

    with tempfile.TemporaryDirectory() as tmp:
        nombre = f"instalar_pagina_{v}"
        paquete, guion = Path(tmp) / f"{nombre}.tar.gz", Path(tmp) / f"{nombre}.sh"
        with tarfile.open(paquete, "w:gz") as t:
            t.add(versiones[v], arcname=".", filter=filtro)
        guion.write_bytes(REMOTO.encode("utf-8"))      # en bytes: Windows pondría finales de línea CRLF
        print(f"→ Envío la {v} al servidor (contraseña del servidor)…")
        # rutas relativas: scp confundiría «C:» con el nombre de un servidor
        if subprocess.run(["scp", "-q", "-P", puerto, paquete.name, guion.name, f"{destino}:"], cwd=tmp).returncode:
            salir("No se ha podido enviar. No se ha cambiado nada en el servidor.")
    print("→ Instalo (otra vez la contraseña del servidor)…")
    cod = subprocess.run(["ssh", "-t", "-p", puerto, destino, f"bash ~/{nombre}.sh {v}"]).returncode
    print({0: f"\n✔ Página {v} instalada: http://{ip}:7913",
           2: "\nNo se ha instalado nada; sigue la versión que había.",
           3: f"\n✖ La {v} ha fallado y se ha vuelto a la versión anterior.",
           4: f"\n✖ La página no funciona bien. En el servidor: tail -50 ~/instalar_pagina.log"}.get(
        cod, f"\n✖ Conexión cortada o interrumpida (código {cod}). El servidor deshace solo lo que estuviera a medias;\n"
             f"  espera dos minutos y mira el pie de http://{ip}:7913. Registro: ~/instalar_pagina.log"))
    sys.exit(cod)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nCancelado.")
        sys.exit(130)
