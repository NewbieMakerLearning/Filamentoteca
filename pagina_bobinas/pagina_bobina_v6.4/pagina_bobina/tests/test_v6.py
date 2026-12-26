"""v6: aspecto. Datos de presentación (color, barra, POCO) sin tocar el cálculo."""
import unittest

from test_puente import Base, crear_app, hash_pin


class PruebasV6(Base):
    def html(self, ruta, **extra):
        cfg = {"spoolman_url": "x", "spoolman_web": "http://s", "pin_hash": hash_pin("1234"), "clave": "k",
               "dias_sesion": 90, "db": self.dbp, "purga_carga_g": 0.3, "token": "secreto",
               "carpeta_datos": self.tmp.name}
        cfg.update(extra)
        r = crear_app(cfg, self.sp).test_client().get(ruta)
        self.assertEqual(r.status_code, 200)
        return r.get_data(as_text=True)

    def poner(self, resto, peso=1000.0, color="5C3A21", inicial=171.4):
        self.sp.d[27].update(remaining_weight=resto, initial_weight=inicial)
        self.sp.d[27]["filament"].update(weight=peso, color_hex=color)

    def test_barra_sobre_el_peso_nominal(self):
        self.poner(138.9)                      # alta empezada: 81 % del inicial, 14 % del nominal
        h = self.html("/b/27")
        self.assertIn("width:14%", h)
        self.assertIn("14 % de una bobina de", h)
        self.poner(1018.6)
        self.assertIn("width:100%", self.html("/b/27"))
        self.poner(-3.0)
        self.assertIn("width:0%", self.html("/b/27"))

    def test_sin_peso_nominal_o_sin_restante_no_hay_barra(self):
        for resto, peso in ((138.9, None), (138.9, 0), (None, 1000.0)):
            self.poner(resto, peso)
            self.assertNotIn('class="barra"', self.html("/b/27"))
            self.html("/")

    def test_poco_con_texto_y_umbral_de_la_configuracion(self):
        self.poner(149.9)
        self.assertIn("▼ POCO", self.html("/b/27"))
        self.assertIn("▼ POCO", self.html("/"))
        self.assertNotIn("▼ POCO", self.html("/b/27", umbral_bajo_g=100.0))
        self.poner(150.0)
        self.assertNotIn("▼ POCO", self.html("/b/27"))

    def test_color_validado(self):
        self.poner(500.0)
        self.assertIn("background-color:#5C3A21", self.html("/"))
        self.poner(500.0, color="5C3A21FF")
        self.assertIn('background-color:#5C3A21"', self.html("/"))
        for malo in ("red;x:url(//z)", "", None):
            self.poner(500.0, color=malo)
            h = self.html("/")
            self.assertNotIn("url(//z)", h)
            self.assertIn("sin-color", h)

    def test_extrusores_y_pestana_activa(self):
        self.poner(138.9)
        self.cargar(E1=27)
        h = self.html("/extrusores")
        self.assertIn("#27", h)
        self.assertEqual(h.count("sin carga confirmada"), 3)
        self.assertEqual(h.count('aria-current="page"'), 1)
        self.assertIn("En E1", self.html("/"))

    def test_fuentes_en_local(self):
        c = crear_app({"spoolman_url": "x", "spoolman_web": "http://s", "pin_hash": "", "clave": "k", "dias_sesion": 90,
                       "db": self.dbp, "purga_carga_g": 0.3, "carpeta_datos": self.tmp.name}, self.sp).test_client()
        with c.get("/static/estilo.css") as r:
            self.assertNotIn("http", r.get_data(as_text=True))
        for p in (500, 600):
            with c.get(f"/static/oswald-latin-{p}-normal.woff2") as r:
                self.assertEqual(r.status_code, 200)


if __name__ == "__main__":
    unittest.main()
