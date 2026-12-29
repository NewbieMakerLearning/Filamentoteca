// Prueba en el PC de la lógica de cajas.h (v3), sin ESP32 ni Nextion: alternancia de grupos, bloqueo de toques,
// gramos y avisos de /api/cajas, batería crítica,
// catálogo de la página y asignaciones por id. esphome.h es una imitación mínima de ESPHome.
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
// Los select como los deja ESPHome al arrancar: la lista compilada y la posición guardada.
static std::vector<std::string> compiladas;
static void arrancar_selects() {
  compiladas = {"Sin bobina"};
  for (auto &r : CATALOGO) compiladas.push_back(std::to_string(r.id) + " · " + r.completo);
  for (auto f : FAM_NOMBRE) compiladas.push_back(std::string("Otro · ") + f);
  for (int i = 0; i < N; i++) {
    S[i].on_value = [i] { asignacion_cambiada(i); };
    S[i].traits.o.clear();
    for (auto &o : compiladas) S[i].traits.o.push_back(o.c_str());
  }
}
static std::string cat(const std::string &cuerpo, int n) {
  char c[40]; snprintf(c, sizeof c, "v1;%08x;%d\n", (unsigned) crc32(cuerpo.data(), cuerpo.size()), n); return c + cuerpo;
}
int main() {
  arrancar_selects();
  std::array<esphome::select::Select *, N> sp; std::array<esphome::text::Text *, N> tp; std::array<const char *, N> mp;
  static char macs[N][20];
  for (int i = 0; i < N; i++) { sp[i] = &S[i]; tp[i] = &T[i]; snprintf(macs[i], 20, i < 10 ? "A4:C1:38:00:00:%02d" : "00:00:00:00:00:%02d", i + 1); mp[i] = macs[i]; }
  baja.state = 15; crit.state = 10;
  S[0].indice = 1;                                // F1 con la referencia CATALOGO[0], guardada por la v2.2
  S[12].indice = 2;                               // F13: CATALOGO[1]
  S[19].indice = 1 + N_CATALOGO;                  // F20: «Otro · PLA», la opción que se desplazaba
  init(&nx, sp, tp, mp, 900, 30, 90, &baja, &crit);
  OK(asig.c[0].tipo == A_REF && asig.c[0].id == CATALOGO[0].id && asig.c[12].id == CATALOGO[1].id, "v3: convierte a id lo guardado por la v2.2");
  OK(asig.c[19].tipo == A_OTRO && asig.c[19].fam == FAM_PLA && asig.c[5].tipo == A_VACIA, "v3: convierte «Otro» y vacías");
  OK(g_escrituras == 1, "v3: una sola escritura al convertir");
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

  // ------------------------------------------------ catálogo de la página (v3)
  OK(crc32("123456789", 9) == 0xCBF43926, "crc32 igual que zlib");
  OK(!quiere_catalogo(), "página antigua (sin crc): no pide catálogo");
  std::string c1 = "1;PLA;30;40;50;6;1;FF Blanco;Flashforge blanco\n2;PLA;30;40;50;6;1;FF Negro;Flashforge negro\n"
                   "32;PETG;15;25;65;7;0;eSUN|blanco;eSUN ePETG-Lite blanco\n";
  std::string r1 = cat(c1, 3);
  std::string crc1 = r1.substr(3, 8);
  recibir_pesos(200, "v1;" + crc1 + "\n1;27;1;845;0\n");
  pagina = P_REFERENCIA;
  OK(!quiere_catalogo(), "no cambia la lista mientras se elige referencia");
  pagina = P_MAIN;
  OK(quiere_catalogo() && !quiere_catalogo(), "crc distinto: pide el catálogo una vez");
  int esc = g_escrituras;
  size_t n0 = catalogo.size();
  recibir_catalogo(200, r1.substr(0, r1.size() - 20));
  recibir_catalogo(200, r1.substr(0, r1.find('\n') + 1));
  recibir_catalogo(503, "{}"); recibir_catalogo(200, "");
  recibir_catalogo(200, cat("1;NYLON;30;40;50;6;1;a;b\n", 1)); recibir_catalogo(200, cat("1;PLA;40;30;50;6;1;a;b\n", 1));
  recibir_catalogo(200, cat("1;PLA;30;40;50;6;1;a;b\n1;PLA;30;40;50;6;1;a;b\n", 2));
  OK(catalogo.size() == n0 && g_escrituras == esc, "cortado, vacío, con error o repetido: se queda el anterior");
  recibir_catalogo(200, r1);
  OK(catalogo.size() == 3 && buscar_ref(32) && buscar_ref(32)->mat.azul_max == 25, "catálogo nuevo con la referencia 32 y sus umbrales");
  OK(g_escrituras == esc + 1, "una escritura en flash: las cajas no cambian");
  OK(S[0].current_option() == "1 · Flashforge blanco" && S[19].current_option() == "Otro · PLA", "cada caja conserva lo suyo con otra lista");
  recibir_pesos(200, "v1;" + crc1 + "\n1;27;1;845;0\n");
  OK(!quiere_catalogo(), "mismo crc: no vuelve a descargar");
  // elegir la 32 en la pantalla
  caja_sel = 3; on_page(P_FAMILIA, esphome::ESPTime{}); g_millis += 1000; on_touch(P_FAMILIA, ID_BFAM0 + FAM_PETG, false);
  g_cmds.clear(); on_page(P_REFERENCIA, esphome::ESPTime{});
  OK(hay("bRef0.txt=\"eSUN\\rblanco\"") && hay("vis bRef1,0"), "la 32 sale en el botón PETG");
  g_millis += 1000; on_touch(P_REFERENCIA, ID_BREF0, false);
  OK(asig.c[3].id == 32 && S[3].current_option() == "32 · eSUN ePETG-Lite blanco", "F4 = 32, también en la web");
  set_hum(3, 27); procesar();
  OK(caja[3].estado == E_SECAR, "F4 usa los umbrales de la 32 (SECAR > 25)");
  // la 32 desaparece de Spoolman: la caja la conserva; F13 (2) también
  recibir_catalogo(200, cat("1;PLA;30;40;50;6;1;FF Blanco;Flashforge blanco\n", 1));
  OK(asignacion(3).tipo == A_REF && material(asignacion(3))->azul_max == 25 && asignacion(12).tipo == A_REF, "referencia borrada pero en uso: conserva nombre y umbrales");
  // reinicio sin red
  auto reiniciar = [&] { catalogo.clear(); crc_catalogo = 0; asig = AsigFlash{}; iniciado = false; opciones.clear(); arrancar_selects(); init(&nx, sp, tp, mp, 900, 30, 90, &baja, &crit); };
  esc = g_escrituras; reiniciar();
  OK(crc_catalogo != 0 && asignacion(3).id == 32 && asignacion(3).tipo == A_REF && asignacion(0).id == 1 && asignacion(19).tipo == A_OTRO, "tras reiniciar sin red: mismo catálogo y mismas cajas");
  OK(g_escrituras == esc, "arrancar no escribe en flash");
  // copia del catálogo dañada: vuelve al compilado sin perder las cajas
  g_flash[CLAVE_CAT][40] ^= 1; reiniciar();
  OK((int) catalogo.size() == N_CATALOGO && crc_catalogo == 0 && asig.c[3].id == 32, "copia dañada: catálogo compilado y cajas intactas");
  OK(S[3].current_option() == "32 · (desconocida)" && nombre_corto(3, asignacion(3)) == "Ref. desconocida\\r(ID 32)", "sin catálogo, la 32 sale como desconocida");
  recibir_catalogo(200, r1);
  OK(asignacion(3).tipo == A_REF, "y se recupera al llegar el catálogo");
  // desde la web
  S[4].make_call().perform(); { auto c = S[5].make_call(); c.set_option("2 · Flashforge negro"); c.perform(); }
  OK(asig.c[5].id == 2, "elegir desde la web guarda el id");
  g_errores--;   // la opción vacía de S[4] es un error buscado
  OK(g_errores == 0, "ningún select recibe una opción que no existe");
  printf("\n%d fallos\n", fallos);
  return fallos ? 1 : 0;
}
