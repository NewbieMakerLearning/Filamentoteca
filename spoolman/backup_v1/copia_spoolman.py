#!/usr/bin/env python3
"""Copia de seguridad diaria de Spoolman y de la página de bobina (v1.1).

Se ejecuta en el servidor con el temporizador copia-spoolman.timer.
1. Vuelca en caliente cada base SQLite con la API de copia de SQLite
   (equivale a `sqlite3 ... ".backup"`); nunca copia el .db tal cual.
2. Comprueba cada volcado con PRAGMA integrity_check y cuenta las filas.
3. Copia el resto de archivos de las carpetas de datos y la configuración.
4. Empaqueta todo en copia_spoolman_AAAA-MM-DD_HHMM.tar.gz + .sha256.
5. Conserva las N últimas copias en local. El NAS las trae con rsync.

Si algo falla no se crea copia y el script sale con código 1; el NAS
avisa por correo cuando no encuentra una copia reciente.
Solo biblioteca estándar. Configuración opcional: copia.ini junto al script.
"""
import argparse
import configparser
import datetime as dt
import fcntl
import hashlib
import json
import os
import shutil
import socket
import sqlite3
import sys
import tarfile
import tempfile
from pathlib import Path

VERSION = "v1.1"
PREFIJO = "copia_spoolman_"
CABECERA_SQLITE = b"SQLite format 3\x00"
OMITIR_SUFIJOS = ("-wal", "-shm", "-journal")
# backups: copias internas de Spoolman; cache: catálogo SpoolmanDB (se vuelve a descargar);
# laminados: .3mf archivados por la página (sus datos ya están en pagina.db) — 30 MB o más cada uno
OMITIR_CARPETAS = "backups, cache, laminados"
DEFECTO = {
    "origen": {"spoolman": "~/spoolman", "pagina": "~/pagina_bobina"},
    "destino": {"carpeta": "~/copias/spoolman", "conservar": "14"},
    "omitir": {"carpetas": OMITIR_CARPETAS},
}


def log(msg):
    print(msg, flush=True)


def leer_config(ruta):
    cp = configparser.ConfigParser()
    cp.read_dict(DEFECTO)
    if ruta.exists():
        cp.read(ruta, encoding="utf-8")
    return cp


def sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def es_sqlite(ruta):
    with open(ruta, "rb") as f:
        return f.read(16) == CABECERA_SQLITE


def volcar_sqlite(origen, destino):
    """Copia en caliente con la API backup de SQLite y comprueba el resultado."""
    src = sqlite3.connect(str(origen), timeout=30)
    dst = sqlite3.connect(str(destino))
    try:
        with dst:
            src.backup(dst)
    finally:
        src.close()
    try:
        dst.execute("PRAGMA journal_mode=DELETE")  # la copia queda en un solo archivo
        integridad = dst.execute("PRAGMA integrity_check").fetchone()[0]
        tablas = [r[0] for r in dst.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        filas = {t: dst.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tablas}
    finally:
        dst.close()
    if integridad != "ok":
        raise RuntimeError(f"integrity_check de {origen}: {integridad}")
    return {"integridad": integridad, "filas": filas}


def copiar_carpeta(base, nombre_datos, prefijo, staging, bases, omitir):
    """Copia base/nombre_datos en staging/prefijo/nombre_datos. Devuelve nº de bases SQLite."""
    datos = base / nombre_datos
    if not datos.is_dir():
        raise RuntimeError(f"No existe la carpeta de datos {datos}")
    n_sqlite = 0
    for raiz, carpetas, archivos in os.walk(datos):
        carpetas[:] = sorted(c for c in carpetas if c not in omitir)
        for nombre in sorted(archivos):
            if nombre.endswith(OMITIR_SUFIJOS):
                continue
            src = Path(raiz) / nombre
            rel = Path(prefijo) / src.relative_to(base)
            dst = staging / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if es_sqlite(src):
                bases[rel.as_posix()] = volcar_sqlite(src, dst)
                n_sqlite += 1
                log(f"  SQLite {rel.as_posix()}: OK, {sum(bases[rel.as_posix()]['filas'].values())} filas")
            else:
                shutil.copy2(src, dst)
    return n_sqlite


def copiar_sueltos(base, nombres, prefijo, staging):
    for nombre in nombres:
        src = base / nombre
        if src.is_file():
            dst = staging / prefijo / nombre
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)


def crear_copia(cfg, ahora):
    destino = Path(cfg["destino"]["carpeta"]).expanduser()
    spoolman = Path(cfg["origen"]["spoolman"]).expanduser()
    pagina = Path(cfg["origen"]["pagina"]).expanduser()
    destino.mkdir(parents=True, exist_ok=True)
    nombre = f"{PREFIJO}{ahora:%Y-%m-%d_%H%M}.tar.gz"
    if (destino / nombre).exists():
        raise RuntimeError(f"Ya existe {nombre}")

    omitir = {c.strip() for c in cfg["omitir"]["carpetas"].split(",") if c.strip()}
    bases = {}
    with tempfile.TemporaryDirectory(prefix=".tmp_", dir=destino) as tmp:
        staging = Path(tmp) / "contenido"
        staging.mkdir()
        log(f"Spoolman: {spoolman}")
        if copiar_carpeta(spoolman, "data", "spoolman", staging, bases, omitir) == 0:
            raise RuntimeError(f"No hay ninguna base SQLite en {spoolman / 'data'}")
        copiar_sueltos(spoolman, ["docker-compose.yml", ".env"], "spoolman", staging)
        log(f"Página de bobina: {pagina}")
        copiar_carpeta(pagina, "data", "pagina_bobina", staging, bases, omitir)
        copiar_sueltos(pagina, ["config_pagina.ini", "docker-compose.yml"], "pagina_bobina", staging)

        archivos = {}
        for p in sorted(staging.rglob("*")):
            if p.is_file():
                archivos[p.relative_to(staging).as_posix()] = {"bytes": p.stat().st_size, "sha256": sha256(p)}
        manifiesto = {
            "version_script": VERSION,
            "carpetas_omitidas": sorted(omitir),
            "fecha": ahora.isoformat(timespec="seconds"),
            "equipo": socket.gethostname(),
            "bases_sqlite": bases,
            "archivos": archivos,
        }
        (staging / "manifiesto.json").write_text(json.dumps(manifiesto, indent=2, ensure_ascii=False), encoding="utf-8")

        parcial = Path(tmp) / nombre
        with tarfile.open(parcial, "w:gz") as tar:
            for p in sorted(staging.iterdir()):
                tar.add(p, arcname=p.name)
        huella = sha256(parcial)
        # Primero el .sha256 y luego la copia: el NAS solo procesa copias completas.
        (destino / f"{nombre}.sha256").write_text(f"{huella}  {nombre}\n", encoding="utf-8")
        os.replace(parcial, destino / nombre)
    return destino / nombre, huella, bases


def rotar(destino, conservar):
    copias = sorted(destino.glob(f"{PREFIJO}*.tar.gz"))
    for viejo in copias[:-conservar] if conservar > 0 else []:
        viejo.unlink()
        Path(f"{viejo}.sha256").unlink(missing_ok=True)
        log(f"Borrada copia local antigua: {viejo.name}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", type=Path, default=Path(__file__).with_name("copia.ini"))
    args = ap.parse_args()
    os.umask(0o077)  # la copia lleva config_pagina.ini: solo legible por el usuario

    cfg = leer_config(args.config)
    destino = Path(cfg["destino"]["carpeta"]).expanduser()
    destino.mkdir(parents=True, exist_ok=True)
    with open(destino / ".bloqueo", "w") as cerrojo:
        try:
            fcntl.flock(cerrojo, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log("ERROR: ya hay otra copia en marcha")
            return 1
        ahora = dt.datetime.now().astimezone()
        try:
            ruta, huella, bases = crear_copia(cfg, ahora)
        except Exception as e:  # cualquier fallo: sin copia y código 1
            log(f"ERROR: {e}")
            return 1
        tam = ruta.stat().st_size
        log(f"Copia creada: {ruta.name} ({tam / 1024:.1f} KiB, sha256 {huella[:12]}…)")
        rotar(destino, cfg.getint("destino", "conservar"))
        (destino / ".ultima_copia_ok").write_text(json.dumps({
            "fecha": ahora.isoformat(timespec="seconds"), "archivo": ruta.name, "bytes": tam,
            "sha256": huella, "bases": {k: v["filas"] for k, v in bases.items()},
        }, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
