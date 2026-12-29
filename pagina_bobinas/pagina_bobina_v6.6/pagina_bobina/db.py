"""Base de datos propia (SQLite): cargas por extrusor e historial de acciones."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime

ESQUEMA = """
CREATE TABLE IF NOT EXISTS cargas (
    extrusor   INTEGER PRIMARY KEY CHECK (extrusor BETWEEN 1 AND 4),
    bobina_id  INTEGER NOT NULL,
    fecha      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS acciones (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha      TEXT NOT NULL,
    bobina_id  INTEGER NOT NULL,
    tipo       TEXT NOT NULL,
    detalle    TEXT NOT NULL DEFAULT '',
    antes      TEXT NOT NULL DEFAULT '{}',
    despues    TEXT NOT NULL DEFAULT '{}',
    deshecha   INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS acciones_bobina ON acciones (bobina_id, id);
CREATE TABLE IF NOT EXISTS trabajos (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    creado       TEXT NOT NULL,
    actualizado  TEXT NOT NULL,
    estado       TEXT NOT NULL,
    origen       TEXT NOT NULL,
    nombre       TEXT NOT NULL DEFAULT '',
    archivo      TEXT NOT NULL DEFAULT '',
    huella       TEXT NOT NULL DEFAULT '',
    laminado     TEXT NOT NULL DEFAULT '{}',
    bobinas      TEXT NOT NULL DEFAULT '{}',
    comprobacion TEXT NOT NULL DEFAULT '{}',
    seguimiento  TEXT NOT NULL DEFAULT '{}',
    resultado    TEXT NOT NULL DEFAULT '{}',
    aplicacion   TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS ajustes (
    clave  TEXT PRIMARY KEY,
    valor  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS altas (
    clave         TEXT PRIMARY KEY,
    fecha         TEXT NOT NULL,
    desde_id      INTEGER NOT NULL,
    id_catalogo   INTEGER,
    filamento_id  INTEGER,
    bobina_id     INTEGER
);
CREATE INDEX IF NOT EXISTS trabajos_estado ON trabajos (estado, id);
"""

JSON_TRABAJO = ("laminado", "bobinas", "comprobacion", "seguimiento", "resultado", "aplicacion")


class BaseDatos:
    def __init__(self, ruta):
        self.ruta = ruta
        with self._con() as c:
            c.executescript(ESQUEMA)

    @contextmanager
    def _con(self):
        """Conexión que confirma los cambios y se cierra siempre."""
        c = sqlite3.connect(self.ruta, timeout=10)
        c.row_factory = sqlite3.Row
        try:
            with c:
                yield c
        finally:
            c.close()

    def cargas(self):
        """{extrusor: {"bobina_id": id, "fecha": ...}}"""
        with self._con() as c:
            return {r["extrusor"]: dict(r) for r in c.execute("SELECT * FROM cargas ORDER BY extrusor")}

    def extrusor_de(self, bobina_id):
        with self._con() as c:
            r = c.execute("SELECT extrusor FROM cargas WHERE bobina_id = ?", (bobina_id,)).fetchone()
            return r["extrusor"] if r else None

    def cargar(self, extrusor, bobina_id):
        """Registra la bobina en el extrusor; la quita de cualquier otro."""
        with self._con() as c:
            c.execute("DELETE FROM cargas WHERE bobina_id = ? OR extrusor = ?", (bobina_id, extrusor))
            c.execute("INSERT INTO cargas VALUES (?, ?, ?)",
                      (extrusor, bobina_id, datetime.now().isoformat(timespec="seconds")))

    def descargar(self, bobina_id):
        with self._con() as c:
            c.execute("DELETE FROM cargas WHERE bobina_id = ?", (bobina_id,))

    def poner_carga(self, extrusor, bobina_id, fecha=None):
        """Restaura una carga concreta (para deshacer) sin tocar otros extrusores."""
        with self._con() as c:
            c.execute("INSERT OR REPLACE INTO cargas VALUES (?, ?, ?)",
                      (extrusor, bobina_id, fecha or datetime.now().isoformat(timespec="seconds")))

    def quitar_extrusor(self, extrusor):
        with self._con() as c:
            c.execute("DELETE FROM cargas WHERE extrusor = ?", (extrusor,))

    def accion(self, id_accion):
        with self._con() as c:
            r = c.execute("SELECT * FROM acciones WHERE id = ?", (id_accion,)).fetchone()
            return dict(r) if r else None

    def ultima_accion(self, bobina_id):
        """Última acción de la bobina que no sea un 'deshacer'."""
        with self._con() as c:
            r = c.execute("SELECT * FROM acciones WHERE bobina_id = ? AND tipo != 'deshacer' "
                          "ORDER BY id DESC LIMIT 1", (bobina_id,)).fetchone()
            return dict(r) if r else None

    def marcar_deshecha(self, id_accion):
        with self._con() as c:
            c.execute("UPDATE acciones SET deshecha = 1 WHERE id = ?", (id_accion,))

    def acciones(self, bobina_id, limite=10):
        with self._con() as c:
            return [dict(r) for r in c.execute(
                "SELECT * FROM acciones WHERE bobina_id = ? ORDER BY id DESC LIMIT ?", (bobina_id, limite))]

    def cierres(self):
        """{bobina_id: última acción que la archivó}: acabada, archivada sin pesar o vaciada en un relevo."""
        with self._con() as c:
            return {r["bobina_id"]: dict(r) for r in c.execute(
                "SELECT * FROM acciones WHERE deshecha = 0 AND (tipo IN ('acabada', 'archivada', 'vaciada') "
                "OR (tipo = 'impresión' AND detalle LIKE 'vaciada%')) ORDER BY id")}

    def anotar(self, bobina_id, tipo, detalle="", antes="{}", despues="{}"):
        with self._con() as c:
            return c.execute("INSERT INTO acciones (fecha, bobina_id, tipo, detalle, antes, despues) VALUES (?,?,?,?,?,?)",
                      (datetime.now().isoformat(timespec="seconds"), bobina_id, tipo, detalle, antes, despues))

    # -------------------------------------------------------------- ajustes
    def ajuste(self, clave):
        with self._con() as c:
            r = c.execute("SELECT valor FROM ajustes WHERE clave = ?", (clave,)).fetchone()
            return json.loads(r["valor"]) if r else None

    def poner_ajuste(self, clave, valor):
        """valor None = borrar."""
        with self._con() as c:
            if valor is None:
                c.execute("DELETE FROM ajustes WHERE clave = ?", (clave,))
            else:
                c.execute("INSERT OR REPLACE INTO ajustes VALUES (?, ?)", (clave, json.dumps(valor, ensure_ascii=False)))

    # ---------------------------------------------------------------- altas
    def alta(self, clave):
        """v6.5: intento de alta. bobina_id vacío = se empezó y no se sabe si Spoolman la guardó."""
        with self._con() as c:
            r = c.execute("SELECT * FROM altas WHERE clave = ?", (clave,)).fetchone()
            return dict(r) if r else None

    def empezar_alta(self, clave, desde_id):
        """desde_id: la bobina más alta que había en Spoolman antes de intentarlo."""
        with self._con() as c:
            c.execute("INSERT INTO altas (clave, fecha, desde_id) VALUES (?, ?, ?)",
                      (clave, datetime.now().isoformat(timespec="seconds"), desde_id))

    def completar_alta(self, clave, id_catalogo=None, filamento_id=None, bobina_id=None):
        """Anota lo que se va consiguiendo; lo que no se indica no cambia."""
        with self._con() as c:
            c.execute("UPDATE altas SET id_catalogo = COALESCE(?, id_catalogo), filamento_id = COALESCE(?, filamento_id), "
                      "bobina_id = COALESCE(?, bobina_id) WHERE clave = ?", (id_catalogo, filamento_id, bobina_id, clave))

    # ------------------------------------------------------------- trabajos
    @staticmethod
    def _trabajo(r):
        if not r:
            return None
        t = dict(r)
        for k in JSON_TRABAJO:
            t[k] = json.loads(t[k] or "{}")
        return t

    def crear_trabajo(self, estado, origen, **campos):
        ahora = datetime.now().isoformat(timespec="seconds")
        datos = {k: (json.dumps(v, ensure_ascii=False) if k in JSON_TRABAJO else v) for k, v in campos.items()}
        cols = ["creado", "actualizado", "estado", "origen"] + list(datos)
        with self._con() as c:
            cur = c.execute(f"INSERT INTO trabajos ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                            [ahora, ahora, estado, origen] + list(datos.values()))
            return cur.lastrowid

    def actualizar_trabajo(self, id_trabajo, **campos):
        datos = {k: (json.dumps(v, ensure_ascii=False) if k in JSON_TRABAJO else v) for k, v in campos.items()}
        datos["actualizado"] = datetime.now().isoformat(timespec="seconds")
        with self._con() as c:
            c.execute(f"UPDATE trabajos SET {', '.join(k + ' = ?' for k in datos)} WHERE id = ?",
                      list(datos.values()) + [id_trabajo])

    def trabajo(self, id_trabajo):
        with self._con() as c:
            return self._trabajo(c.execute("SELECT * FROM trabajos WHERE id = ?", (id_trabajo,)).fetchone())

    def trabajos(self, limite=30, estado=None):
        with self._con() as c:
            if estado:
                filas = c.execute("SELECT * FROM trabajos WHERE estado = ? ORDER BY id DESC LIMIT ?", (estado, limite))
            else:
                filas = c.execute("SELECT * FROM trabajos ORDER BY id DESC LIMIT ?", (limite,))
            return [self._trabajo(r) for r in filas]

    def trabajos_seguimiento(self):
        """v6.4: id, bobinas y seguimiento de todos los trabajos que llegaron a imprimir (uso de las boquillas)."""
        with self._con() as c:
            return [{"id": r["id"], "bobinas": json.loads(r["bobinas"] or "{}"), "seguimiento": json.loads(r["seguimiento"])}
                    for r in c.execute("SELECT id, bobinas, seguimiento FROM trabajos WHERE seguimiento != '{}' ORDER BY id")]

    def huella_aplicada(self, huella):
        if not huella:
            return False
        with self._con() as c:
            return c.execute("SELECT 1 FROM trabajos WHERE huella = ? AND estado = 'aplicado' LIMIT 1",
                             (huella,)).fetchone() is not None

    def relevo_retales_validado(self):
        """¿Ya se aplicó algún trabajo con relevo entre retales?"""
        with self._con() as c:
            return any(json.loads(r["resultado"]).get("relevo_retales") for r in
                       c.execute("SELECT resultado FROM trabajos WHERE estado = 'aplicado'"))

    def contar_pendientes(self):
        with self._con() as c:
            return c.execute("SELECT COUNT(*) FROM trabajos WHERE estado = 'pendiente'").fetchone()[0]
