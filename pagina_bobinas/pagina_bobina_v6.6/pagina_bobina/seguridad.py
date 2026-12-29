"""PIN: hash PBKDF2 y límite de intentos (en memoria)."""

import hashlib
import hmac
import secrets
import time

ITERACIONES = 200_000
MAX_INTENTOS = 5
BLOQUEO_S = 5 * 60


def hash_pin(pin, sal=None):
    sal = sal or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(sal), ITERACIONES).hex()
    return f"pbkdf2_sha256${ITERACIONES}${sal}${h}"


def comprobar_pin(pin, guardado):
    try:
        _, iteraciones, sal, h = guardado.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(sal), int(iteraciones)).hex()
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(calc, h)


class Limitador:
    """Cuenta fallos globales (es una red doméstica con un solo usuario)."""

    def __init__(self):
        self.fallos = 0
        self.hasta = 0.0

    def bloqueado(self):
        return time.time() < self.hasta

    def segundos_restantes(self):
        return max(0, int(self.hasta - time.time()))

    def fallo(self):
        self.fallos += 1
        if self.fallos >= MAX_INTENTOS:
            self.fallos = 0
            self.hasta = time.time() + BLOQUEO_S

    def acierto(self):
        self.fallos = 0
