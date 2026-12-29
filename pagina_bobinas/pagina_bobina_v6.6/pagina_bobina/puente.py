#!/usr/bin/env python3
"""Puente: vigila la impresora y aplica los descuentos en Spoolman sin intervención.

Se ejecuta en el servidor como servicio aparte (docker-compose: servicio 'puente').
Si se reinicia a mitad de una impresión, retoma el trabajo 'imprimiendo' guardado en la base de datos.
"""

import time
from datetime import datetime

import nucleo
import trabajos
from configuracion import cargar_config
from db import BaseDatos
from impresora import ErrorImpresora, Impresora
from spoolman import Spoolman

GUARDAR_CADA_S = 30


def log(msg):
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


class Puente:
    def __init__(self, db, sp, impresora, intervalo=2.0):
        self.db, self.sp, self.imp, self.intervalo = db, sp, impresora, intervalo
        activo = next(iter(db.trabajos(5, "imprimiendo")), None)
        self.id_activo = activo["id"] if activo else None
        self.seg = activo["seguimiento"] if activo else None
        self.t_guardado = 0.0
        self.estado_ant = None
        self.t_sin_activo = None
        if activo:
            log(f"retomo el trabajo #{activo['id']} ({activo['archivo']})")

    def paso(self):
        """Una lectura de la impresora. Devuelve el estado leído o None si no responde."""
        try:
            det = self.imp.detalle()
        except ErrorImpresora as e:
            if self.estado_ant != "error":
                log(f"impresora: {e}")
            self.estado_ant = "error"
            return None
        st = det.get("status")
        if st != self.estado_ant:
            log(f"estado {self.estado_ant} → {st}")
            self.estado_ant = st

        if self.id_activo is None:
            trabajos.caducar_enviados(self.db)
            if st == "printing":     # en 'unzipping' estimatedTime todavía es basura
                self.id_activo = trabajos.empezar(self.db, self.sp, det)
                self.seg = self.db.trabajo(self.id_activo)["seguimiento"]
                t = self.db.trabajo(self.id_activo)
                log(f"empieza el trabajo #{self.id_activo} ({t['origen']}, {det.get('printFileName')})")
            return st

        nuevo = trabajos.adoptar_laminado(self.db, self.id_activo, self.seg, det)      # v6.1
        if nuevo:
            log(f"el laminado llegó tarde: el trabajo #{self.id_activo} pasa a ser el #{nuevo}")
            self.id_activo = nuevo
        hueco = trabajos.seguir(self.seg, det)
        if hueco:
            log(f"hueco de {self.seg['huecos'][-1]['segundos']} s sin lecturas")
        if st in nucleo.ESTADOS_FINALES:
            self.db.actualizar_trabajo(self.id_activo, seguimiento=self.seg)
            id_t, self.id_activo, self.seg, self.t_sin_activo = self.id_activo, None, None, None
            resultado = trabajos.terminar(self.db, self.sp, id_t, det)   # nunca se repite
            log(f"trabajo #{id_t} terminado ({st}): {resultado}")
            return st
        if st not in nucleo.ESTADOS_ACTIVOS:
            # p. ej. 'ready' sin pasar por completed/cancel (reinicio de la impresora)
            self.t_sin_activo = self.t_sin_activo or time.time()
            if time.time() - self.t_sin_activo > 300:
                self.db.actualizar_trabajo(self.id_activo, seguimiento=self.seg)
                trabajos.terminar(self.db, self.sp, self.id_activo, None)
                log(f"trabajo #{self.id_activo} perdido (estado {st}): queda pendiente")
                self.id_activo, self.seg, self.t_sin_activo = None, None, None
            return st
        self.t_sin_activo = None
        if time.time() - self.t_guardado > GUARDAR_CADA_S:
            self.db.actualizar_trabajo(self.id_activo, seguimiento=self.seg)
            self.t_guardado = time.time()
        return st

    def bucle(self):
        while True:
            try:
                self.paso()
            except Exception as e:   # Spoolman caído, etc.: no parar el puente
                log(f"error: {e}")
            time.sleep(self.intervalo)


def main():
    cfg = cargar_config()
    while not (cfg["impresora_ip"] and cfg["impresora_serie"] and cfg["impresora_codigo"]):
        log("falta [impresora] ip, numero_serie y codigo en config_pagina.ini; reintento en 60 s")
        time.sleep(60)
        cfg = cargar_config()
    db = BaseDatos(cfg["db"])
    puente = Puente(db, Spoolman(cfg["spoolman_url"]),
                    Impresora(cfg["impresora_ip"], cfg["impresora_serie"], cfg["impresora_codigo"]),
                    cfg["intervalo_s"])
    log(f"puente en marcha (cada {cfg['intervalo_s']} s)")
    puente.bucle()


if __name__ == "__main__":
    main()
