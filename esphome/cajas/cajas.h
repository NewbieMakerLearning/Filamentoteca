// Lógica de las cajas de filamento: estados, pantalla Nextion y navegación.
// Especificación: Interfaz_Nextion.md. Ids de páginas y componentes: §10 de ese documento.
// v3 (29-12-2026): el catálogo llega de la página de bobina (/api/catalogo) y se guarda en flash; umbrales y
// secado por referencia; cada caja guarda el id de su referencia, no la posición en la lista.
// v2.2 (22-12-2026): reintento de los gramos cada 30 s si no hay datos. v2.1: limpieza al cambiar de grupo.
// v2 (17-12-2026): 20 cajas en 2 grupos de 10 que alternan en main; gramos, avisos y comprobación
// cruzada desde la página de bobina (/api/cajas?f=txt); batería con icono de 4 niveles.
#pragma once
#include "esphome.h"
#include "materiales.h"
#include "referencias.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <string>
#include <vector>

namespace cajas {

// ---------------------------------------------------------------- Parámetros
static const int N = 20;                                  // número de cajas (F1–F20)
static const int POR_GRUPO = 10;                          // tarjetas en main (2 filas × 5)
static const int N_GRUPOS = (N + POR_GRUPO - 1) / POR_GRUPO;
static const uint32_t PAUSA_TOQUE_MS = 60UL * 1000UL;     // sin alternar durante 60 s tras tocar main
static const uint32_t BLOQUEO_CAMBIO_MS = 500UL;          // tras cambiar de grupo se ignoran las tarjetas
static const uint32_t PESO_VIEJO_MS = 15UL * 60UL * 1000UL;  // gramos sin actualizar > 15 min -> "?"
static const uint32_t SIN_DATOS_MS = 15UL * 60UL * 1000UL;  // 15 min sin anuncio -> SIN DATOS
static const uint32_t ATENUAR_MS = 5UL * 60UL * 1000UL;     // 5 min sin tocar -> brillo bajo
static const int BRILLO_ALTO = 100, BRILLO_BAJO = 20;
static const float HISTERESIS = 1.0f;                     // puntos de HR
static const int REFS_POR_PAGINA = 8;

// ---------------------------------------------------------------- Estados
enum Estado : int8_t { E_NINGUNO = -1, E_OK = 0, E_VIGILAR = 1, E_SECAR = 2, E_SINDATOS = 3, E_VACIA = 4 };
static const uint16_t COLOR_FONDO[5] = {800, 497, 36864, 23243, 10597};
static const uint8_t BORDE[5] = {1, 3, 6, 1, 1};
static const uint8_t ICONO[5] = {0, 1, 2, 3, 4};
static const char *const TEXTO_ESTADO[5] = {"OK", "VIGILAR", "SECAR", "SIN DATOS", "VACÍA"};
// Iconos de batería: 4 niveles por forma (0 vacía+!, 1 una barra, 2 dos, 3 tres) con el fondo de cada estado.
// Imágenes 5–24 del HMI: id = PIC_BAT0 + estado * 4 + nivel (generadas por Nextion/interfaz_hmi/iconos/generar_iconos_bateria.py).
static const uint8_t PIC_BAT0 = 5;
static const uint16_t BLANCO = 65535, NEGRO = 0;
enum Aviso : uint8_t { AV_NADA = 0, AV_COMPRAR = 1, AV_RECAMBIO = 2, AV_VARIAS = 3 };

// ---------------------------------------------------------------- Ids Nextion
enum Pagina : uint8_t { P_MAIN = 0, P_DETALLE = 1, P_FAMILIA = 2, P_REFERENCIA = 3, P_OTRO = 4, P_TECLADO = 5 };
static const uint8_t ID_MT_PRIMERO = 9, ID_MT_PASO = 8;  // mT0=9, mT1=17 ... mT9=81
// mGrp (zona táctil de la cabecera): su id lo da el editor; llega desde el YAML (id_mgrp).
static const uint8_t ID_BVACIA = 12;
static const uint8_t ID_BFAM0 = 2;                        // bFam0..4 = 2..6
static const uint8_t ID_BREF0 = 2;                        // bRef0..7 = 2..9
static const uint8_t ID_BANT = 10, ID_BSIG = 11;
static const uint8_t ID_BGUARDAR = 4;              // página otro

// ---------------------------------------------------------------- Datos
struct Caja {
  float hum = NAN, temp = NAN, bat = NAN, volt = NAN, rssi = NAN;
  uint32_t ultima = 0;
  bool recibido = false;
  bool sucia = true;
  int8_t estado = E_NINGUNO;
};

// Lo que dice la página de bobina (Spoolman) de cada caja.
struct Peso {
  bool valido = false;      // ha llegado al menos una respuesta con esta caja
  int bobina = 0;           // id de bobina en Spoolman (0 = ninguna en esa caja)
  int cat = 0;              // id_catalogo del filamento (0 = sin dato)
  int g = -1;               // gramos restantes (-1 = sin dato)
  uint8_t aviso = AV_NADA;
};

// Referencia del catálogo en uso.
struct Ref {
  uint16_t id = 0;
  Familia fam = FAM_PLA;
  Material mat{};
  std::string corto, completo;   // corto: "|" = salto de línea
};

enum TipoAsig : uint8_t { A_VACIA = 0, A_REF = 1, A_OTRO = 2, A_DESCONOCIDA = 3 };
struct Asignacion {
  TipoAsig tipo = A_VACIA;
  const Ref *ref = nullptr;
  int id = 0;
  Familia fam = FAM_PLA;
};

static esphome::nextion::Nextion *disp = nullptr;
static std::array<esphome::select::Select *, N> sel{};
static std::array<esphome::text::Text *, N> txt{};
static std::array<const char *, N> mac{};
static Caja caja[N];
static Peso peso[N];
static esphome::number::Number *num_bat_baja = nullptr, *num_bat_crit = nullptr;

static uint8_t pagina = P_MAIN, pagina_ant = P_MAIN;
static int caja_sel = 0, fam_sel = 0, pag_ref = 0;
static uint32_t ultimo_toque = 0;
static bool atenuado = false;
static bool dormida = false;             // la Nextion está en reposo (pantalla apagada)
static bool por_aviso = false;           // encendida por un aviso (no por un toque)
static uint32_t apagado_ms = 900000UL;   // tiempo sin tocar hasta apagar (apagado_s del YAML)
static bool lista = false;               // la Nextion ha respondido
enum Hueco : uint8_t { K_ESTADO, K_REF, K_HUM, K_ID, K_BAT, K_GR, K_INF, K_ICOBAT, N_HUECOS };
static std::string cache[POR_GRUPO][N_HUECOS];   // lo último enviado a cada tarjeta de main
static std::string cache_tit;
// Valor de caché "no enviado": distinto de cualquier texto real, también de "" (un texto vacío también hay que
// enviarlo para borrar lo que mostraba la tarjeta en el otro grupo; v2.1, 22-12-2026).
static const char *const SIN_ENVIAR = "\x01";

// Grupos de main (F1–F10, F11–F20) que alternan solos
static int grupo = 0;
static uint32_t rotacion_ms = 30000UL;   // rotacion_s del YAML (0 = no alterna)
static uint8_t id_mgrp = 0xFF;           // id de la zona táctil de la cabecera (id_mgrp del YAML)
static uint32_t t_grupo = 0;             // último cambio de grupo
static uint32_t t_toque_main = 0;        // último toque en main
static bool hubo_toque_main = false;
static uint32_t bloqueo_hasta = 0;
static bool parpadeo = false;            // fase del parpadeo de batería crítica
static bool pedir_pesos = true;          // el YAML lanza la petición a la página cuando vale true
static uint32_t t_pesos = 0;             // última respuesta buena de la página
static bool pesos_alguna = false;
static uint32_t fallos_pesos = 0;
static uint32_t t_peticion = 0;          // última vez que se pidió (para reintentar)
static const uint32_t REINTENTO_MS = 30UL * 1000UL;  // sin datos o con fallo: reintentar cada 30 s (v2.2)

static const char *const OPC_VACIA = "Sin bobina";
static const char *const OPC_OTRO = "Otro · ";  // + nombre de familia

// ---------------------------------------------------------------- Utilidades
static std::string fmt(const char *f, ...) {
  char b[160];
  va_list ap;
  va_start(ap, f);
  vsnprintf(b, sizeof(b), f, ap);
  va_end(ap);
  return std::string(b);
}

static void cmd(const std::string &c) {
  if (disp != nullptr && lista && !dormida)
    disp->send_command_printf("%s", c.c_str());
}

// "|" -> salto de línea de la Nextion; las comillas romperían la orden.
static std::string para_nextion(const std::string &s) {
  std::string o;
  for (char ch : s) {
    if (ch == '|')
      o += "\\r";
    else if (ch == '"')
      o += '\'';
    else if (ch == '\\')
      o += '/';
    else
      o += ch;
  }
  return o;
}

static void set_txt(const std::string &comp, const std::string &valor) { cmd(comp + ".txt=\"" + valor + "\""); }

static std::string coma(std::string s) {
  for (auto &ch : s)
    if (ch == '.')
      ch = ',';
  return s;
}

static std::string opcion(int n) { return sel[n] != nullptr ? std::string(sel[n]->current_option()) : std::string(OPC_VACIA); }
static std::string texto_otro(int n) { return txt[n] != nullptr ? txt[n]->state : std::string(); }

// ---------------------------------------------------------------- Catálogo y asignaciones (v3)
// El catálogo en uso: el de la página; si nunca ha llegado, el compilado en referencias.h.
static std::vector<Ref> catalogo;
static uint32_t crc_catalogo = 0;        // crc que dio la página (0 = catálogo compilado)
static bool pedir_catalogo = false;      // la página anuncia otro crc: hay que descargarlo
static std::vector<std::string> opciones, opciones_ant;  // los select guardan punteros a estos textos

// Lo que hay en cada caja. Se guarda por id: ESPHome guarda la posición en la lista y la lista cambia.
struct AsigGuardada {
  uint16_t id;
  uint8_t tipo;   // TipoAsig (sin A_DESCONOCIDA)
  uint8_t fam;
};
struct AsigFlash {
  uint32_t marca;
  AsigGuardada c[N];
};
static AsigFlash asig{};
static bool iniciado = false;            // hasta init() se ignora lo que publiquen los select al arrancar
static bool sincronizando = false;       // cambio hecho por el programa, no por el usuario

static const size_t MAX_CATALOGO = 12288;
struct CatFlash {
  uint32_t marca, crc_pagina, crc_texto, largo;
  char texto[MAX_CATALOGO];
};
static const uint32_t MARCA_ASIG = 0x33475341, MARCA_CAT = 0x33544143;
static const uint32_t CLAVE_ASIG = 0xCA7A0301, CLAVE_CAT = 0xCA7A0302;
static esphome::ESPPreferenceObject pref_asig, pref_cat;

static uint32_t crc32(const char *d, size_t largo) {   // el mismo CRC-32 que zlib.crc32 en la página
  uint32_t c = 0xFFFFFFFFUL;
  for (size_t i = 0; i < largo; i++) {
    c ^= (uint8_t) d[i];
    for (int k = 0; k < 8; k++)
      c = (c >> 1) ^ (0xEDB88320UL & (0UL - (c & 1UL)));
  }
  return c ^ 0xFFFFFFFFUL;
}

static const Ref *buscar_en(const std::vector<Ref> &v, int id) {
  for (auto &r : v)
    if (r.id == id)
      return &r;
  return nullptr;
}
static const Ref *buscar_ref(int id) { return buscar_en(catalogo, id); }

static std::string opcion_de(const Ref &r) { return std::to_string(r.id) + " · " + r.completo; }

// Una línea "id;familia;ok;secar;°C;h;confirmado;corto;completo".
static bool leer_ref(const std::string &l, Ref &r) {
  std::array<std::string, 9> c;
  size_t ini = 0;
  for (int i = 0; i < 9; i++) {
    size_t fin = i < 8 ? l.find(';', ini) : l.size();
    if (fin == std::string::npos)
      return false;
    c[i] = l.substr(ini, fin - ini);
    ini = fin + 1;
  }
  int id = atoi(c[0].c_str()), ok = atoi(c[2].c_str()), secar = atoi(c[3].c_str());
  int temp = atoi(c[4].c_str()), horas = atoi(c[5].c_str());
  if (id < 1 || id > 65535 || ok < 1 || secar <= ok || secar > 99 || temp < 1 || temp > 255 || horas < 0 ||
      horas > 255 || c[7].empty() || c[8].empty())
    return false;
  for (int i = 0; i < N_FAM; i++)
    if (c[1] == FAM_NOMBRE[i]) {
      r.id = id;
      r.fam = (Familia) i;
      r.mat = {(float) ok, (float) secar, (uint8_t) temp, (uint8_t) horas, c[6] == "1"};
      r.corto = c[7];
      r.completo = c[8];
      return true;
    }
  return false;
}

static std::string linea_ref(const Ref &r) {
  return std::to_string(r.id) + ";" + FAM_NOMBRE[r.fam] + ";" + std::to_string((int) r.mat.verde_max) + ";" +
         std::to_string((int) r.mat.azul_max) + ";" + std::to_string(r.mat.secado_c) + ";" +
         std::to_string(r.mat.secado_h) + (r.mat.confirmado ? ";1;" : ";0;") + r.corto + ";" + r.completo + "\n";
}

// Todas las líneas o ninguna: con una sola mala no se cambia el catálogo.
static bool leer_refs(const std::string &texto, std::vector<Ref> &v) {
  size_t ini = 0;
  while (ini < texto.size()) {
    size_t fin = texto.find('\n', ini);
    if (fin == std::string::npos)
      return false;
    Ref r;
    if (!leer_ref(texto.substr(ini, fin - ini), r) || buscar_en(v, r.id) != nullptr)
      return false;
    v.push_back(std::move(r));
    ini = fin + 1;
  }
  return !v.empty();
}

static void catalogo_de_fabrica() {
  catalogo.clear();
  for (int i = 0; i < N_CATALOGO; i++)
    catalogo.push_back({CATALOGO[i].id, CATALOGO[i].fam, MATERIALES[CATALOGO[i].mat], CATALOGO[i].corto, CATALOGO[i].completo});
}

static bool cargar_catalogo() {
  auto g = std::make_unique<CatFlash>();   // 12 kB: nunca en la pila
  if (!pref_cat.load(g.get()) || g->marca != MARCA_CAT || g->largo > MAX_CATALOGO ||
      crc32(g->texto, g->largo) != g->crc_texto)
    return false;
  std::vector<Ref> v;
  if (!leer_refs(std::string(g->texto, g->largo), v))
    return false;
  catalogo = std::move(v);
  crc_catalogo = g->crc_pagina;
  return true;
}

static void guardar_catalogo() {
  std::string t;
  for (auto &r : catalogo)
    t += linea_ref(r);
  if (t.size() > MAX_CATALOGO) {
    ESP_LOGW("cajas", "Catálogo de %u B: no cabe en flash, se volverá a pedir al reiniciar", (unsigned) t.size());
    return;
  }
  auto g = std::make_unique<CatFlash>();
  g->marca = MARCA_CAT;
  g->crc_pagina = crc_catalogo;
  g->crc_texto = crc32(t.data(), t.size());
  g->largo = t.size();
  memcpy(g->texto, t.data(), t.size());
  if (!pref_cat.save(g.get()) || !esphome::global_preferences->sync())
    ESP_LOGW("cajas", "No se ha podido guardar el catálogo en flash");
}

static void guardar_asignaciones() {
  asig.marca = MARCA_ASIG;
  if (!pref_asig.save(&asig) || !esphome::global_preferences->sync())
    ESP_LOGW("cajas", "No se han podido guardar las asignaciones en flash");
}

static std::string opcion_guardada(int n) {
  const AsigGuardada &g = asig.c[n];
  if (g.tipo == A_OTRO && g.fam < N_FAM)
    return std::string(OPC_OTRO) + FAM_NOMBRE[g.fam];
  if (g.tipo == A_REF) {
    const Ref *r = buscar_ref(g.id);
    return r != nullptr ? opcion_de(*r) : std::to_string(g.id) + " · (desconocida)";
  }
  return OPC_VACIA;
}

// Rehace la lista de los 20 select (web) y vuelve a poner en cada uno lo que tiene su caja.
static void rehacer_opciones() {
  std::vector<std::string> v{OPC_VACIA};
  for (auto &r : catalogo)
    v.push_back(opcion_de(r));
  for (auto &g : asig.c)
    if (g.tipo == A_REF && buscar_ref(g.id) == nullptr) {
      std::string o = std::to_string(g.id) + " · (desconocida)";
      if (std::find(v.begin(), v.end(), o) == v.end())
        v.push_back(o);
    }
  for (int i = 0; i < N_FAM; i++)
    v.push_back(std::string(OPC_OTRO) + FAM_NOMBRE[i]);
  opciones_ant = std::move(opciones);   // los textos viejos siguen vivos hasta el próximo cambio
  opciones = std::move(v);
  esphome::FixedVector<const char *> p;
  p.init(opciones.size());
  for (auto &o : opciones)
    p.push_back(o.c_str());
  sincronizando = true;
  for (int n = 0; n < N; n++)
    if (sel[n] != nullptr) {
      sel[n]->traits.set_options(p);
      sel[n]->publish_state(opcion_guardada(n));
    }
  sincronizando = false;
}

// Interpreta el texto de una opción: "Sin bobina" | "<id> · <completo>" | "Otro · <familia>".
static AsigGuardada leer_opcion(const std::string &op) {
  if (op.rfind(OPC_OTRO, 0) == 0) {
    std::string f = op.substr(strlen(OPC_OTRO));
    for (int i = 0; i < N_FAM; i++)
      if (f == FAM_NOMBRE[i])
        return {0, A_OTRO, (uint8_t) i};
  }
  int id = atoi(op.c_str());
  if (id > 0 && id <= 65535)
    return {(uint16_t) id, A_REF, 0};
  return {0, A_VACIA, 0};
}

static Asignacion asignacion(int n) {
  Asignacion a;
  const AsigGuardada &g = asig.c[n];
  if (g.tipo == A_OTRO && g.fam < N_FAM) {
    a.tipo = A_OTRO;
    a.fam = (Familia) g.fam;
  } else if (g.tipo == A_REF) {
    a.id = g.id;
    a.ref = buscar_ref(g.id);
    a.tipo = a.ref != nullptr ? A_REF : A_DESCONOCIDA;
    if (a.ref != nullptr)
      a.fam = a.ref->fam;
  }
  return a;
}

static const Material *material(const Asignacion &a) {
  if (a.tipo == A_REF)
    return &a.ref->mat;
  if (a.tipo == A_OTRO)
    return &MATERIALES[MAT_GENERICO[a.fam]];
  return nullptr;
}

// ---------------------------------------------------------------- Estado
static int8_t clasificar(float h, const Material *m) {
  if (h < m->verde_max)
    return E_OK;
  if (h > m->azul_max)
    return E_SECAR;
  return E_VIGILAR;
}

static int8_t calcular_estado(int n) {
  Caja &c = caja[n];
  Asignacion a = asignacion(n);
  // Sin bobina no hay nada que vigilar: VACÍA manda sobre SIN DATOS (no avisa ni enciende la pantalla).
  if (a.tipo == A_VACIA)
    return E_VACIA;
  if (!c.recibido || std::isnan(c.hum) || esphome::millis() - c.ultima > SIN_DATOS_MS)
    return E_SINDATOS;
  const Material *m = material(a);
  if (m == nullptr)
    return E_VIGILAR;  // referencia desconocida: sin umbrales
  int8_t prev = c.estado;
  if (prev < E_OK || prev > E_SECAR)
    return clasificar(c.hum, m);
  // Histéresis: para empeorar hay que superar el límite en 1 punto; para mejorar, bajar 1 punto por debajo.
  int8_t peor = clasificar(c.hum - HISTERESIS, m);
  int8_t mejor = clasificar(c.hum + HISTERESIS, m);
  if (peor > prev)
    return peor;
  if (mejor < prev)
    return mejor;
  return prev;
}

// ---------------------------------------------------------------- Textos
static std::string antiguedad(const Caja &c) {
  if (!c.recibido)
    return "sin lecturas";
  uint32_t min = (esphome::millis() - c.ultima) / 60000UL;
  if (min == 0)
    return "ahora";
  if (min < 60)
    return fmt("hace %u min", (unsigned) min);
  return fmt("hace %u h", (unsigned) (min / 60));
}

static std::string humedad(const Caja &c) {
  return (!c.recibido || std::isnan(c.hum)) ? std::string("--%") : fmt("%d%%", (int) lroundf(c.hum));
}

static std::string secado(const Material *m, bool marcar_dudoso) {
  std::string s = m->secado_h ? fmt("%u °C, %u h", m->secado_c, m->secado_h) : fmt("%u °C", m->secado_c);
  if (marcar_dudoso && !m->confirmado)
    s += " (?)";
  return s;
}

static std::string nombre_corto(int n, const Asignacion &a) {
  switch (a.tipo) {
    case A_VACIA:
      return "Sin bobina";
    case A_REF:
      return para_nextion(a.ref->corto);
    case A_OTRO: {
      std::string t = texto_otro(n);
      return t.empty() ? fmt("Otro %s", FAM_NOMBRE[a.fam]) : para_nextion(t);
    }
    default:
      return fmt("Ref. desconocida\\r(ID %d)", a.id);
  }
}

static std::string nombre_completo(int n, const Asignacion &a) {
  switch (a.tipo) {
    case A_VACIA:
      return "Sin bobina";
    case A_REF:
      return para_nextion(a.ref->completo);
    case A_OTRO: {
      std::string t = texto_otro(n);
      return (t.empty() ? std::string("Otra referencia") : para_nextion(t)) + " (" + FAM_NOMBRE[a.fam] + ")";
    }
    default:
      return fmt("Ref. desconocida (ID %d)", a.id);
  }
}

// MAC aún no configurada (cajas nuevas): secrets.yaml lleva 00:00:00:00:00:xx hasta flashear el sensor.
static bool mac_pendiente(int n) { return mac[n] == nullptr || strncmp(mac[n], "00:00:00:00:00", 14) == 0; }

// ---------------------------------------------------------------- Batería
static float umbral(esphome::number::Number *num, float defecto) {
  return (num != nullptr && !std::isnan(num->state)) ? num->state : defecto;
}
static float bat_baja() { return umbral(num_bat_baja, 15.0f); }
static float bat_critica() { return umbral(num_bat_crit, 10.0f); }
static bool hay_bat(const Caja &c) { return c.recibido && !std::isnan(c.bat); }
static bool bat_es_baja(const Caja &c) { return hay_bat(c) && c.bat <= bat_baja(); }
static bool bat_es_critica(const Caja &c) { return hay_bat(c) && c.bat <= bat_critica(); }
static int nivel_bat(const Caja &c) {
  if (c.bat <= bat_baja())
    return 0;
  if (c.bat <= 35.0f)
    return 1;
  if (c.bat <= 60.0f)
    return 2;
  return 3;
}

// ---------------------------------------------------------------- Peso (página de bobina)
static bool peso_viejo() { return !pesos_alguna || esphome::millis() - t_pesos > PESO_VIEJO_MS; }

static std::string gramos(int n) {
  const Peso &p = peso[n];
  if (!p.valido)
    return pesos_alguna ? std::string("") : std::string("-- g");
  if (p.bobina == 0 || p.g < 0)
    return "";
  return fmt("%d g", p.g) + (peso_viejo() ? "?" : "");
}

// Comprobación cruzada pantalla ↔ Spoolman. Devuelve "" si no hay nada que decir.
static std::string cruce(int n, const Asignacion &a) {
  const Peso &p = peso[n];
  if (!p.valido)
    return "";
  if (p.aviso == AV_VARIAS)
    return "VARIAS BOBINAS";
  if (a.tipo == A_VACIA)
    return p.bobina ? fmt("En Spoolman: #%d", p.bobina) : std::string("");
  if (p.bobina == 0)
    return "No en Spoolman";
  if (a.tipo == A_REF && p.cat > 0 && p.cat != a.id)
    return "Ref. no coincide";   // f0 no tiene el signo ≠
  return "";
}

static std::string texto_aviso(uint8_t av) {
  switch (av) {
    case AV_COMPRAR:
      return "COMPRAR";
    case AV_RECAMBIO:
      return "HAY RECAMBIO";
    default:
      return "";
  }
}

// ---------------------------------------------------------------- Pantalla: main
static void olvidar_cache() {
  for (auto &fila : cache)
    for (auto &s : fila)
      s = SIN_ENVIAR;
  cache_tit = SIN_ENVIAR;
}

static bool visible(int n) { return pagina == P_MAIN && n / POR_GRUPO == grupo; }

// Avisos (SECAR, SIN DATOS) de las cajas que no se ven; los de VACÍA no cuentan.
static int avisos_grupo(int g) {
  int k = 0;
  for (int n = g * POR_GRUPO; n < N && n < (g + 1) * POR_GRUPO; n++)
    if (caja[n].estado == E_SECAR || caja[n].estado == E_SINDATOS)
      k++;
  return k;
}

static void render_titulo() {
  if (pagina != P_MAIN)
    return;
  int ini = grupo * POR_GRUPO + 1, fin = std::min(N, (grupo + 1) * POR_GRUPO);
  std::string v = fmt("F%d–F%d", ini, fin);
  if (N_GRUPOS > 1) {
    v += fmt("  ·  %d/%d", grupo + 1, N_GRUPOS);
    for (int g = 0; g < N_GRUPOS; g++) {
      int k = g == grupo ? 0 : avisos_grupo(g);
      if (k > 0)
        v += fmt("  ·  F%d–F%d: %d aviso%s", g * POR_GRUPO + 1, std::min(N, (g + 1) * POR_GRUPO), k, k > 1 ? "s" : "");
    }
  }
  if (cache_tit != v) {
    cache_tit = v;
    set_txt("tTit", v);
  }
}

static void render_tarjeta(int n) {
  if (!visible(n))
    return;
  int k = n % POR_GRUPO;               // hueco de la tarjeta en pantalla (tF0…tF9)
  Caja &c = caja[n];
  int8_t e = c.estado < 0 ? (int8_t) E_SINDATOS : c.estado;
  Asignacion a = asignacion(n);
  std::string i = std::to_string(k);
  auto &ca = cache[k];

  // Estado (colores, borde, icono, texto). El fondo primero; luego los componentes que van encima.
  std::string v = std::to_string(e);
  if (ca[K_ESTADO] != v) {
    ca[K_ESTADO] = v;
    uint16_t col = COLOR_FONDO[e];
    cmd(fmt("tF%d.bco=%u", k, col));
    cmd(fmt("tF%d.borderw=%u", k, BORDE[e]));
    for (const char *p : {"tId", "tEst", "tRef", "tHum", "tInf", "tGr"})
      cmd(fmt("%s%d.bco=%u", p, k, col));
    cmd(fmt("pIco%d.pic=%u", k, ICONO[e]));
    set_txt("tEst" + i, TEXTO_ESTADO[e]);
    for (int h = 0; h < N_HUECOS; h++)
      if (h != K_ESTADO)
        ca[h] = SIN_ENVIAR;  // al cambiar el fondo, se reenvía todo lo de encima
  }
  // Número de caja (cambia con el grupo)
  v = fmt("F%d", n + 1);
  if (ca[K_ID] != v) {
    ca[K_ID] = v;
    set_txt("tId" + i, v);
  }
  // Referencia
  v = nombre_corto(n, a);
  if (ca[K_REF] != v) {
    ca[K_REF] = v;
    set_txt("tRef" + i, v);
  }
  // Humedad (en SIN DATOS no se muestra un valor viejo como si fuera actual)
  bool reciente = c.recibido && esphome::millis() - c.ultima <= SIN_DATOS_MS;
  v = (e == E_SINDATOS || !reciente) ? std::string("--%") : humedad(c);
  if (ca[K_HUM] != v) {
    ca[K_HUM] = v;
    set_txt("tHum" + i, v);
  }
  // Batería: icono por forma + número; baja = texto invertido; crítica = parpadeo (procesar)
  bool hay = hay_bat(c) && reciente;
  v = hay ? std::to_string(PIC_BAT0 + e * 4 + nivel_bat(c)) : std::string("-");
  if (ca[K_ICOBAT] != v) {
    ca[K_ICOBAT] = v;
    if (hay) {
      cmd(fmt("pBat%d.pic=%s", k, v.c_str()));
      cmd(fmt("vis pBat%d,1", k));
    } else {
      cmd(fmt("vis pBat%d,0", k));
    }
  }
  bool baja = hay && bat_es_baja(c);
  v = (hay ? fmt("%d%%", (int) lroundf(c.bat)) : std::string("--%")) + (baja ? "#" : "");
  if (ca[K_BAT] != v) {
    ca[K_BAT] = v;
    cmd(fmt("tBat%d.bco=%u", k, baja ? BLANCO : COLOR_FONDO[e]));
    cmd(fmt("tBat%d.pco=%u", k, baja ? NEGRO : BLANCO));
    set_txt("tBat" + i, hay ? fmt("%d%%", (int) lroundf(c.bat)) : std::string("--%"));
  }
  // Gramos
  v = a.tipo == A_VACIA && peso[n].bobina == 0 ? std::string("") : gramos(n);
  if (ca[K_GR] != v) {
    ca[K_GR] = v;
    set_txt("tGr" + i, v);
  }
  // Línea inferior: secado > pila > comprobación cruzada > COMPRAR / HAY RECAMBIO
  const Material *m = material(a);
  std::string x = cruce(n, a);
  if (e == E_SECAR && m != nullptr)
    v = "Secar " + secado(m, false);
  else if (hay && bat_es_critica(c))
    v = "Cambiar pila";
  else if (!x.empty())
    v = x;
  else if (a.tipo != A_VACIA && peso[n].valido)
    v = texto_aviso(peso[n].aviso);
  else
    v = "";
  if (ca[K_INF] != v) {
    ca[K_INF] = v;
    set_txt("tInf" + i, v);
  }
}

static void render_main() {
  for (int n = grupo * POR_GRUPO; n < N && n < (grupo + 1) * POR_GRUPO; n++)
    render_tarjeta(n);
  render_titulo();
}

static void cambiar_grupo(int g) {
  if (N_GRUPOS < 2)
    return;
  grupo = ((g % N_GRUPOS) + N_GRUPOS) % N_GRUPOS;
  uint32_t ahora = esphome::millis();
  t_grupo = ahora;
  bloqueo_hasta = ahora + BLOQUEO_CAMBIO_MS;
  parpadeo = false;
  olvidar_cache();
  render_main();
}

static void render_reloj(esphome::ESPTime ahora) {
  if (pagina == P_MAIN && ahora.is_valid())
    set_txt("tHora", ahora.strftime("%H:%M"));
}

// ---------------------------------------------------------------- Pantalla: resto de páginas
static void render_detalle() {
  if (pagina != P_DETALLE)
    return;
  int n = caja_sel;
  Caja &c = caja[n];
  Asignacion a = asignacion(n);
  const Material *m = material(a);
  set_txt("tTit", fmt("Caja F%d", n + 1));
  set_txt("tRef", nombre_completo(n, a));
  set_txt("tHum", humedad(c));
  set_txt("tTem", std::isnan(c.temp) ? std::string("--°C") : coma(fmt("%.1f°C", c.temp)));
  if (std::isnan(c.bat))
    set_txt("tBat", "Batería --");
  else if (std::isnan(c.volt))
    set_txt("tBat", fmt("Batería %d %%", (int) lroundf(c.bat)));
  else
    set_txt("tBat", coma(fmt("Batería %d %% · %.2f V", (int) lroundf(c.bat), c.volt)));
  set_txt("tUlt", "Última lectura: " + antiguedad(c));
  set_txt("tRssi", std::isnan(c.rssi) ? std::string("RSSI --") : fmt("RSSI %d dBm", (int) c.rssi));
  set_txt("tMac", mac_pendiente(n) ? std::string("Sin sensor (MAC pendiente)") : std::string("MAC ") + mac[n]);
  // Spoolman (página de bobina): bobina, gramos reales, avisos y comprobación cruzada
  const Peso &p = peso[n];
  std::string gr;
  if (!p.valido)
    gr = pesos_alguna ? "Spoolman: sin dato de esta caja" : "Spoolman: sin conexión con la página";
  else if (p.bobina == 0)
    gr = fmt("Spoolman: ninguna bobina en F%d", n + 1);
  else {
    gr = fmt("Spoolman: #%d · ", p.bobina) + (p.g >= 0 ? fmt("%d g", p.g) : std::string("-- g"));
    std::string av = texto_aviso(p.aviso);
    if (!av.empty())
      gr += " · " + av;
  }
  std::string x = cruce(n, a);
  if (!x.empty() && p.aviso != AV_VARIAS)
    gr += " · " + x;
  else if (p.aviso == AV_VARIAS)
    gr += " · VARIAS BOBINAS";
  if (pesos_alguna && peso_viejo())
    gr += fmt(" (dato de hace %u min)", (unsigned) ((esphome::millis() - t_pesos) / 60000UL));
  set_txt("tGr", gr);
  if (m != nullptr) {
    set_txt("tUmb", fmt("OK < %.0f %% · VIGILAR %.0f–%.0f %% · SECAR > %.0f %%", m->verde_max, m->verde_max,
                        m->azul_max, m->azul_max));
    set_txt("tSec", "Secado: " + secado(m, true));
  } else {
    set_txt("tUmb", a.tipo == A_VACIA ? "Caja sin bobina" : "Sin umbrales");
    set_txt("tSec", "");
  }
}

static void render_familia() {
  if (pagina == P_FAMILIA)
    set_txt("tTit", fmt("Caja F%d · elige tipo", caja_sel + 1));
}

static std::vector<int> refs_de_familia(int fam) {
  std::vector<int> v;
  for (int i = 0; i < (int) catalogo.size(); i++)
    if (catalogo[i].fam == fam)
      v.push_back(i);
  return v;
}

static void render_referencia() {
  if (pagina != P_REFERENCIA)
    return;
  std::vector<int> refs = refs_de_familia(fam_sel);
  int paginas = refs.empty() ? 1 : (int) ((refs.size() + REFS_POR_PAGINA - 1) / REFS_POR_PAGINA);
  if (pag_ref >= paginas)
    pag_ref = paginas - 1;
  if (pag_ref < 0)
    pag_ref = 0;
  set_txt("tTit", fmt("Caja F%d · %s (%d/%d)", caja_sel + 1, FAM_NOMBRE[fam_sel], pag_ref + 1, paginas));
  for (int k = 0; k < REFS_POR_PAGINA; k++) {
    size_t idx = (size_t) (pag_ref * REFS_POR_PAGINA + k);
    if (idx < refs.size()) {
      set_txt(fmt("bRef%d", k), para_nextion(catalogo[refs[idx]].corto));
      cmd(fmt("vis bRef%d,1", k));
    } else {
      cmd(fmt("vis bRef%d,0", k));
    }
  }
  cmd(fmt("vis bAnt,%d", pag_ref > 0 ? 1 : 0));
  cmd(fmt("vis bSig,%d", pag_ref < paginas - 1 ? 1 : 0));
}

static void render_otro() {
  if (pagina != P_OTRO)
    return;
  set_txt("tTit", fmt("Caja F%d · %s · otra referencia", caja_sel + 1, FAM_NOMBRE[fam_sel]));
  if (pagina_ant == P_REFERENCIA)  // entrada nueva; al volver del teclado se conserva lo escrito
    set_txt("tTxt", "");
}

// ---------------------------------------------------------------- Brillo
static void refrescar_pagina();

// Encender (si está en reposo) y subir el brillo.
static void despertar() {
  ultimo_toque = esphome::millis();
  if (dormida && disp != nullptr) {
    disp->sleep(false);  // sleep=0
    dormida = false;
    por_aviso = true;    // la Nextion no vuelve a apagarse sola tras sleep=0: lo hará procesar()
    atenuado = true;     // fuerza dim=100 a continuación
    refrescar_pagina();  // lo enviado durante el reposo se perdió
  }
  if (atenuado) {
    cmd(fmt("dim=%d", BRILLO_ALTO));
    atenuado = false;
  }
}

// ---------------------------------------------------------------- Asignaciones
static void asignar(int n, const std::string &op) {
  if (sel[n] == nullptr)
    return;
  auto call = sel[n]->make_call();
  call.set_option(op);
  call.perform();  // dispara on_value -> asignacion_cambiada()
}

// ================================================================ API llamada desde el YAML
static void init(esphome::nextion::Nextion *d, std::array<esphome::select::Select *, N> s,
                 std::array<esphome::text::Text *, N> t, std::array<const char *, N> m, uint32_t apagado_s,
                 uint32_t rotacion_s, int mgrp, esphome::number::Number *baja, esphome::number::Number *crit) {
  apagado_ms = apagado_s * 1000UL;
  rotacion_ms = rotacion_s * 1000UL;
  id_mgrp = mgrp >= 0 && mgrp < 255 ? (uint8_t) mgrp : 0xFF;
  num_bat_baja = baja;
  num_bat_crit = crit;
  disp = d;
  sel = s;
  txt = t;
  mac = m;
  ultimo_toque = esphome::millis();
  olvidar_cache();
  // v3: catálogo y asignaciones
  pref_asig = esphome::global_preferences->make_preference<AsigFlash>(CLAVE_ASIG);
  pref_cat = esphome::global_preferences->make_preference<CatFlash>(CLAVE_CAT);
  if (!cargar_catalogo())
    catalogo_de_fabrica();
  if (!pref_asig.load(&asig) || asig.marca != MARCA_ASIG) {
    // Primer arranque con la v3: los select aún llevan la lista compilada, la misma que en la v2.2.
    asig = AsigFlash{};
    for (int k = 0; k < N; k++)
      asig.c[k] = leer_opcion(opcion(k));
    guardar_asignaciones();
    ESP_LOGI("cajas", "Asignaciones de la v2 convertidas a id");
  }
  rehacer_opciones();
  iniciado = true;
}

static void marcar_lectura(int n) {
  caja[n].recibido = true;
  caja[n].ultima = esphome::millis();
  caja[n].sucia = true;
}
static void set_hum(int n, float x) { caja[n].hum = x; marcar_lectura(n); }
static void set_temp(int n, float x) { caja[n].temp = x; marcar_lectura(n); }
static void set_bat(int n, float x) { caja[n].bat = x; marcar_lectura(n); }
static void set_volt(int n, float x) { caja[n].volt = x; marcar_lectura(n); }
static void set_rssi(int n, float x) { caja[n].rssi = x; marcar_lectura(n); }

static void asignacion_cambiada(int n) {
  if (!iniciado || sincronizando)
    return;
  AsigGuardada g = leer_opcion(opcion(n)), &antes = asig.c[n];
  if (g.id != antes.id || g.tipo != antes.tipo || g.fam != antes.fam) {
    antes = g;
    guardar_asignaciones();
  }
  caja[n].estado = E_NINGUNO;  // recalcular sin histéresis con los nuevos umbrales
  caja[n].sucia = true;
  pedir_pesos = true;          // comprobación cruzada con lo último de Spoolman
}

// Respuesta de GET /api/cajas?f=txt: "v1;crc del catálogo" (página v6.6; antes solo "v1") y una línea
// "c;b;cat;g;a" por caja.
static void recibir_pesos(int status, const std::string &body) {
  if (status != 200 || body.rfind("v1", 0) != 0) {
    fallos_pesos++;
    ESP_LOGW("cajas", "Página de bobina: respuesta %d no válida (fallos seguidos: %u)", status, (unsigned) fallos_pesos);
    return;
  }
  unsigned long crc = 0;
  if (sscanf(body.c_str(), "v1;%8lx", &crc) == 1 && (uint32_t) crc != crc_catalogo)
    pedir_catalogo = true;
  size_t ini = 0;
  int leidas = 0;
  while (ini < body.size()) {
    size_t fin = body.find('\n', ini);
    if (fin == std::string::npos)
      fin = body.size();
    std::string l = body.substr(ini, fin - ini);
    ini = fin + 1;
    int c, b, cat, g, av;
    if (sscanf(l.c_str(), "%d;%d;%d;%d;%d", &c, &b, &cat, &g, &av) != 5 || c < 1 || c > N)
      continue;
    Peso &p = peso[c - 1];
    Peso nuevo{true, b, cat, g, (uint8_t) (av >= 0 && av <= AV_VARIAS ? av : AV_NADA)};
    if (!p.valido || p.bobina != nuevo.bobina || p.cat != nuevo.cat || p.g != nuevo.g || p.aviso != nuevo.aviso)
      caja[c - 1].sucia = true;
    p = nuevo;
    leidas++;
  }
  if (leidas == 0) {
    fallos_pesos++;
    ESP_LOGW("cajas", "Página de bobina: respuesta sin cajas");
    return;
  }
  bool primera = !pesos_alguna;
  pesos_alguna = true;
  t_pesos = esphome::millis();
  fallos_pesos = 0;
  if (primera)
    for (auto &c : caja)
      c.sucia = true;
  ESP_LOGI("cajas", "Página de bobina: %d cajas leídas", leidas);
}

static void error_pesos() {
  fallos_pesos++;
  ESP_LOGW("cajas", "Página de bobina sin respuesta (fallos seguidos: %u)", (unsigned) fallos_pesos);
}

// El YAML lo mira cada segundo. No se cambia el catálogo mientras se elige una referencia en la pantalla.
static bool quiere_catalogo() {
  if (!pedir_catalogo || (pagina == P_REFERENCIA && !dormida))
    return false;
  pedir_catalogo = false;
  return true;
}

// Respuesta de GET /api/catalogo: "v1;crc;n" y n líneas (ver leer_ref). Si algo no cuadra se queda el que había;
// se vuelve a pedir con la siguiente consulta de gramos.
static void recibir_catalogo(int status, const std::string &body) {
  unsigned long crc = 0;
  unsigned n = 0;
  size_t fin = body.find('\n');
  if (status != 200 || fin == std::string::npos || sscanf(body.c_str(), "v1;%8lx;%u", &crc, &n) != 2) {
    ESP_LOGW("cajas", "Catálogo: respuesta %d no válida", status);
    return;
  }
  std::string texto = body.substr(fin + 1);
  std::vector<Ref> v;
  if (crc32(texto.data(), texto.size()) != (uint32_t) crc || !leer_refs(texto, v) || v.size() != n) {
    ESP_LOGW("cajas", "Catálogo descartado: incompleto o con errores (%u B)", (unsigned) body.size());
    return;
  }
  // Una referencia borrada en Spoolman pero puesta en una caja conserva su nombre y sus umbrales.
  for (auto &g : asig.c)
    if (g.tipo == A_REF && buscar_en(v, g.id) == nullptr) {
      const Ref *r = buscar_ref(g.id);
      if (r != nullptr)
        v.push_back(*r);
    }
  catalogo = std::move(v);
  crc_catalogo = crc;
  guardar_catalogo();
  rehacer_opciones();
  for (auto &c : caja)
    c.sucia = true;
  ESP_LOGI("cajas", "Catálogo actualizado: %u referencias", n);
}

static void marcar_todas() {
  for (auto &c : caja)
    c.sucia = true;
}

// Cada segundo: recalcula las cajas pendientes y actualiza lo que haya cambiado.
// Devuelve true si hay que pedir los gramos a la página de bobina (la petición la hace el YAML).
static bool procesar() {
  bool hubo = false;
  for (int n = 0; n < N; n++) {
    if (!caja[n].sucia)
      continue;
    caja[n].sucia = false;
    hubo = true;
    int8_t antes = caja[n].estado;
    int8_t ahora = calcular_estado(n);
    caja[n].estado = ahora;
    if (ahora != antes && antes != E_NINGUNO && (ahora == E_SECAR || ahora == E_SINDATOS)) {
      despertar();  // aviso: brillo al máximo
      if (pagina == P_MAIN && n / POR_GRUPO != grupo)
        cambiar_grupo(n / POR_GRUPO);  // mostrar primero el grupo de la caja que avisa
    }
    render_tarjeta(n);
    if (n == caja_sel)
      render_detalle();
  }
  if (hubo)
    render_titulo();  // avisos del otro grupo
  uint32_t t = esphome::millis();
  // Alternancia de grupos: solo en main, encendida y sin toques recientes
  if (N_GRUPOS > 1 && rotacion_ms > 0 && pagina == P_MAIN && !dormida && lista && t - t_grupo >= rotacion_ms &&
      (!hubo_toque_main || t - t_toque_main >= PAUSA_TOQUE_MS))
    cambiar_grupo(grupo + 1);
  // Parpadeo de batería crítica (icono y número), 1 Hz, solo en las tarjetas visibles
  if (pagina == P_MAIN && !dormida) {
    parpadeo = !parpadeo;
    for (int n = grupo * POR_GRUPO; n < N && n < (grupo + 1) * POR_GRUPO; n++) {
      int k = n % POR_GRUPO;
      bool crit = caja[n].estado != E_VACIA && caja[n].estado != E_SINDATOS && bat_es_critica(caja[n]);
      if (crit) {
        cmd(fmt("vis pBat%d,%d", k, parpadeo ? 1 : 0));
        cmd(fmt("vis tBat%d,%d", k, parpadeo ? 1 : 0));
        cache[k][K_ICOBAT] = "parpadeo";   // al dejar de ser crítica se vuelve a mostrar
      } else if (cache[k][K_ICOBAT] == "parpadeo") {
        cache[k][K_ICOBAT] = SIN_ENVIAR;
        cmd(fmt("vis tBat%d,1", k));
        render_tarjeta(n);
      }
    }
  }
  if (!dormida && !atenuado && esphome::millis() - ultimo_toque > ATENUAR_MS) {
    cmd(fmt("dim=%d", BRILLO_BAJO));
    atenuado = true;
  }
  // Tras encenderse por un aviso, la Nextion no se apaga sola (comprobado 30-11-2026): la apaga el ESP32.
  if (por_aviso && !dormida && disp != nullptr && esphome::millis() - ultimo_toque > apagado_ms) {
    disp->sleep(true);  // sleep=1
    dormida = true;
    por_aviso = false;
  }
  // v2.2: al arrancar la WiFi aún no está conectada y la primera petición se perdía hasta 5 min.
  // Sin datos todavía o tras un fallo, se reintenta cada 30 s.
  if ((!pesos_alguna || fallos_pesos > 0) && t - t_peticion >= REINTENTO_MS)
    pedir_pesos = true;
  bool p = pedir_pesos;
  pedir_pesos = false;
  if (p)
    t_peticion = t;
  return p;
}

// Cada 5 min (YAML) y al despertar la pantalla.
static void pedir_pesos_ya() { pedir_pesos = true; }

static void latido() { cmd("hb=30"); }

static void cada_30s(esphome::ESPTime ahora) {
  marcar_todas();  // antigüedades y detección de SIN DATOS
  render_reloj(ahora);
}

static void nextion_lista() {
  lista = true;
  dormida = false;
  olvidar_cache();
  cmd("hb=30");
  cmd(fmt("dim=%d", BRILLO_ALTO));
  atenuado = false;
  ultimo_toque = esphome::millis();
  marcar_todas();
}

static void on_page(uint8_t p, esphome::ESPTime ahora) {
  lista = true;
  pagina_ant = pagina;
  pagina = p;
  switch (p) {
    case P_MAIN:
      olvidar_cache();
      cmd("hb=30");
      t_grupo = esphome::millis();   // al volver de otra página no cambia de grupo enseguida
      render_main();
      render_reloj(ahora);
      break;
    case P_DETALLE:
      render_detalle();
      break;
    case P_FAMILIA:
      render_familia();
      break;
    case P_REFERENCIA:
      render_referencia();
      break;
    case P_OTRO:
      render_otro();
      break;
    default:
      break;
  }
}

// Redibuja la página actual sin tratarla como una entrada nueva (tras despertar).
static void refrescar_pagina() {
  if (dormida)
    return;
  cmd("hb=30");
  switch (pagina) {
    case P_MAIN:
      olvidar_cache();
      marcar_todas();  // procesar() redibuja las tarjetas en el siguiente segundo
      break;
    case P_DETALLE:
      render_detalle();
      break;
    case P_FAMILIA:
      render_familia();
      break;
    case P_REFERENCIA:
      render_referencia();
      break;
    case P_OTRO:
      set_txt("tTit", fmt("Caja F%d · %s · otra referencia", caja_sel + 1, FAM_NOMBRE[fam_sel]));
      break;
    default:
      break;
  }
}

// La Nextion entra en reposo (touch_sleep_timeout) o despierta (toque o sleep=0).
static void on_sleep() {
  dormida = true;
  por_aviso = false;
}

static void on_wake() {
  dormida = false;
  atenuado = true;  // fuerza dim=100
  ultimo_toque = esphome::millis();
  t_grupo = ultimo_toque;        // el primer cambio de grupo, a los rotacion_s de encenderse
  pedir_pesos = true;
  refrescar_pagina();
  cmd(fmt("dim=%d", BRILLO_ALTO));
  atenuado = false;
}

// Toques. Se acepta el evento al pulsar o al soltar (según cómo esté marcado "Send Component ID" en el HMI)
// y se ignora el segundo evento del mismo componente si llega en menos de 700 ms.
// Devuelve true si hay que leer otro.tTxt (bGuardar); la lectura la lanza el YAML.
static uint8_t toque_p = 0xFF, toque_c = 0xFF;
static uint32_t toque_t = 0;

static bool on_touch(uint8_t p, uint8_t comp, bool pulsado) {
  (void) pulsado;
  despertar();
  por_aviso = false;  // con un toque, vuelve a mandar el apagado propio de la Nextion
  uint32_t ahora = esphome::millis();
  if (p == toque_p && comp == toque_c && ahora - toque_t < 700)
    return false;
  toque_p = p;
  toque_c = comp;
  toque_t = ahora;
  switch (p) {
    case P_MAIN:
      t_toque_main = ahora;
      hubo_toque_main = true;
      if (comp == id_mgrp) {
        cambiar_grupo(grupo + 1);
      } else if (comp >= ID_MT_PRIMERO && (comp - ID_MT_PRIMERO) % ID_MT_PASO == 0) {
        if ((int32_t) (ahora - bloqueo_hasta) < 0)
          break;  // la pantalla acaba de cambiar de grupo: el toque iba a la tarjeta anterior
        int k = (comp - ID_MT_PRIMERO) / ID_MT_PASO;
        int n = grupo * POR_GRUPO + k;
        if (k < POR_GRUPO && n < N) {
          caja_sel = n;
          cmd("page detalle");
        }
      }
      break;
    case P_DETALLE:
      if (comp == ID_BVACIA) {
        asignar(caja_sel, OPC_VACIA);
        cmd("page main");
      }
      break;
    case P_FAMILIA:
      if (comp >= ID_BFAM0 && comp < ID_BFAM0 + N_FAM) {
        fam_sel = comp - ID_BFAM0;
        pag_ref = 0;
        cmd("page referencia");
      }
      break;
    case P_REFERENCIA:
      if (comp >= ID_BREF0 && comp < ID_BREF0 + REFS_POR_PAGINA) {
        std::vector<int> refs = refs_de_familia(fam_sel);
        size_t idx = (size_t) (pag_ref * REFS_POR_PAGINA + (comp - ID_BREF0));
        if (idx < refs.size()) {
          asignar(caja_sel, opcion_de(catalogo[refs[idx]]));
          cmd("page main");
        }
      } else if (comp == ID_BANT) {
        pag_ref--;
        render_referencia();
      } else if (comp == ID_BSIG) {
        pag_ref++;
        render_referencia();
      }
      break;
    case P_OTRO:
      if (comp == ID_BGUARDAR)
        return true;
      break;
    default:
      break;
  }
  return false;
}

// Texto leído de otro.tTxt tras pulsar Guardar.
static void guardar_otro(const std::string &x) {
  std::string t = x.substr(0, 40);
  if (txt[caja_sel] != nullptr) {
    auto call = txt[caja_sel]->make_call();
    call.set_value(t);
    call.perform();
  }
  asignar(caja_sel, std::string(OPC_OTRO) + FAM_NOMBRE[fam_sel]);
  cmd("page main");
}

}  // namespace cajas
