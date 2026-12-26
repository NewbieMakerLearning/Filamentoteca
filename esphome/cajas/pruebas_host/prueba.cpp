// Prueba en el PC de la lógica de cajas.h (v2), sin ESP32 ni Nextion: alternancia de grupos, bloqueo de toques,
// gramos y avisos de /api/cajas, batería crítica. esphome.h es una imitación mínima de ESPHome.
// Ejecutar (Linux o WSL, desde esta carpeta):
//   cp ../cajas.h ../materiales.h ../referencias.h . && g++ -std=gnu++17 -fsanitize=address,undefined prueba.cpp -o prueba && ./prueba
// Debe terminar con "0 fallos". No se copia al panel ESPHome.
#include "esphome.h"
uint32_t g_millis = 1000;
std::vector<std::string> g_cmds;
#include "cajas.h"
#include <cassert>
#include <algorithm>
using namespace cajas;
static esphome::nextion::Nextion nx;
static esphome::select::Select S[N];
static esphome::text::Text T[N];
static esphome::number::Number baja, crit;
static int fallos = 0;
static bool hay(const std::string &c) { return std::find(g_cmds.begin(), g_cmds.end(), c) != g_cmds.end(); }
#define OK(cond, msg) do { if (!(cond)) { printf("FALLO: %s\n", msg); fallos++; } else printf("ok: %s\n", msg); } while (0)
static void tick(int s) { for (int i = 0; i < s; i++) { g_millis += 1000; procesar(); } }
int main() {
  std::array<esphome::select::Select *, N> sp; std::array<esphome::text::Text *, N> tp; std::array<const char *, N> mp;
  static char macs[N][20];
  for (int i = 0; i < N; i++) { sp[i] = &S[i]; tp[i] = &T[i]; snprintf(macs[i], 20, i < 10 ? "A4:C1:38:00:00:%02d" : "00:00:00:00:00:%02d", i + 1); mp[i] = macs[i]; }
  baja.state = 15; crit.state = 10;
  init(&nx, sp, tp, mp, 900, 30, 90, &baja, &crit);
  S[0].opt = opcion_de(CATALOGO[0]);              // F1 con referencia del catálogo id CATALOGO[0].id
  S[12].opt = opcion_de(CATALOGO[1]);             // F13
  nextion_lista(); on_page(P_MAIN, esphome::ESPTime{});
  bool pedir = procesar();
  OK(pedir, "pide los gramos al arrancar");
  OK(hay("tId0.txt=\"F1\""), "grupo 1 muestra F1");
  OK(hay("tTit.txt=\"F1–F10  ·  1/2\""), "título grupo 1");
  OK(hay("tGr0.txt=\"-- g\""), "sin respuesta de la página: -- g");
  // respuesta de la página
  char body[600]; int id0 = CATALOGO[0].id, id1 = CATALOGO[1].id;
  snprintf(body, sizeof body, "v1\n1;27;%d;845;0\n2;31;5;100;1\n13;40;%d;120;2\n", id0, id1 + 1);
  recibir_pesos(200, body);
  g_cmds.clear(); tick(1);
  OK(hay("tGr0.txt=\"845 g\""), "F1 muestra 845 g");
  OK(hay("tInf1.txt=\"En Spoolman: #31\""), "F2 vacía con bobina en Spoolman -> aviso");
  // alternancia
  g_cmds.clear(); tick(28);
  OK(!hay("tId0.txt=\"F11\""), "no cambia antes de 30 s");
  g_cmds.clear(); tick(1);
  OK(hay("tId0.txt=\"F11\"") && hay("tId2.txt=\"F13\""), "a los 30 s pasa a F11–F20");
  OK(hay("tInf2.txt=\"Ref. no coincide\""), "F13: comprobación cruzada distinta");
  OK(hay("tInf1.txt=\"\"") && hay("tGr0.txt=\"\""), "al cambiar de grupo se borran aviso y gramos del grupo anterior (v2.1)");
  OK(hay("tGr2.txt=\"120 g\""), "F13 gramos");
  // toque en tarjeta justo tras el cambio -> ignorado
  g_cmds.clear(); on_touch(P_MAIN, 9 + 8 * 2, false);
  OK(!hay("page detalle"), "toque < 0,5 s tras el cambio se ignora");
  g_millis += 800; g_cmds.clear(); on_touch(P_MAIN, 9 + 8 * 2, false);
  OK(hay("page detalle") && caja_sel == 12, "toque normal abre F13");
  on_page(P_DETALLE, esphome::ESPTime{});
  bool tmac = false, tgr = false;
  for (auto &c : g_cmds) { if (c.find("tMac.txt=\"Sin sensor") == 0) tmac = true; if (c.find("tGr.txt=\"Spoolman: #40 · 120 g · HAY RECAMBIO · Ref. no coincide\"") == 0) tgr = true; }
  OK(tmac, "detalle F13: MAC pendiente");
  OK(tgr, "detalle F13: línea de Spoolman");
  // volver a main: no cambia enseguida, pausa por toque 60 s
  g_millis += 1000; on_page(P_MAIN, esphome::ESPTime{});
  g_cmds.clear(); tick(40);
  OK(!hay("tId0.txt=\"F1\""), "pausa: no alterna en los 60 s tras tocar");
  g_cmds.clear(); tick(40);
  OK(hay("tId0.txt=\"F1\""), "tras la pausa vuelve a alternar");
  // cabecera
  g_cmds.clear(); on_touch(P_MAIN, 90, false);
  OK(hay("tId0.txt=\"F11\""), "tocar la cabecera cambia de grupo");
  // batería crítica en F1 (grupo oculto ahora) y aviso SECAR que trae su grupo
  g_millis += 2000;
  set_hum(0, 20); set_bat(0, 8);
  tick(1);
  g_cmds.clear(); on_touch(P_MAIN, 90, false); tick(2);
  OK(hay("tInf0.txt=\"Cambiar pila\""), "F1 pila crítica: texto");
  OK(hay("vis pBat0,0") && hay("vis pBat0,1"), "F1 pila crítica: parpadea");
  OK(hay("tBat0.pco=0"), "F1 batería baja: texto invertido");
  // F13 pasa a SECAR estando en grupo 1 -> cambia al grupo 2
  set_hum(12, 30); tick(1);
  set_hum(12, 80); g_cmds.clear(); tick(1);
  OK(hay("tId0.txt=\"F11\"") && hay("tEst2.txt=\"SECAR\""), "aviso de F13 trae su grupo");
  bool titulo = false; for (auto &c : g_cmds) if (c.find("tTit.txt=\"F11–F20  ·  2/2") == 0) titulo = true;
  OK(titulo, "título grupo 2");
  // fallo de la página: datos viejos con ?
  g_millis += 16 * 60 * 1000; set_hum(0, 20); g_cmds.clear(); on_touch(P_MAIN, 90, false); tick(1);
  bool viejo = false; for (auto &c : g_cmds) if (c == "tGr0.txt=\"845 g?\"") viejo = true;
  OK(viejo, "gramos de hace > 15 min con ?");
  recibir_pesos(503, "{}");
  { bool pide = false; for (int i = 0; i < 31 && !pide; i++) { g_millis += 1000; pide = procesar(); }
    OK(pide, "tras un fallo vuelve a pedir los gramos en <= 30 s (v2.2)"); }
  recibir_pesos(200, "v1\nbasura\n");
  printf("\n%d fallos\n", fallos);
  return fallos ? 1 : 0;
}
