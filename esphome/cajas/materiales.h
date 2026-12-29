// Tabla de materiales: umbrales de humedad y secado.
// Fuente: Diseno_sistema.md §6.1. Si cambia allí, cambiar aquí.
#pragma once
#include <cstdint>

namespace cajas {

enum Familia : uint8_t { FAM_PLA = 0, FAM_PETG, FAM_ASA, FAM_ASACF, FAM_TPU, N_FAM };
// Los nombres deben coincidir con la columna "familia" de catalogo.csv.
static const char *const FAM_NOMBRE[N_FAM] = {"PLA", "PETG", "ASA", "ASA-CF", "TPU"};

struct Material {
  float verde_max;     // HR < verde_max            -> OK
  float azul_max;      // HR > azul_max             -> SECAR (entre ambos: VIGILAR)
  uint8_t secado_c;    // temperatura de secado (°C)
  uint8_t secado_h;    // horas de secado (0 = sin dato)
  bool confirmado;     // false = valor genérico pendiente de confirmar (⚠️ en el documento)
};

// La clave (sin "MAT_") es la que se usa en la columna "material" de catalogo.csv.
enum MaterialId : uint8_t {
  MAT_FF_PLA_BASIC,
  MAT_FF_PLA_PRO,
  MAT_FF_PLA_HS,
  MAT_FF_HS_PLA_PLUS,
  MAT_SUNLU_PLA,
  MAT_SUNLU_PLA_PLUS,
  MAT_SUNLU_PLA_PLUS2,
  MAT_SUNLU_PLA_MATTE,
  MAT_SM3D_PLA_MATTE,
  MAT_ESUN_EPETG_LITE,
  MAT_SUNLU_PETG,
  MAT_FF_ASA_BASIC,
  MAT_SM3D_ASA,
  MAT_INNOVATEFIL_ASA_CF,
  MAT_SMARTFIL_FLEX_93A,
  // Genéricos por familia, para "Otro…"
  MAT_GEN_PLA,
  MAT_GEN_PETG,
  MAT_GEN_ASA,
  MAT_GEN_ASACF,
  MAT_GEN_TPU,
  N_MAT
};

static const Material MATERIALES[N_MAT] = {
    {30, 40, 50, 6, true},   // FF_PLA_BASIC
    {30, 40, 50, 6, true},   // FF_PLA_PRO
    {30, 40, 50, 6, true},   // FF_PLA_HS
    {30, 40, 50, 6, true},   // FF_HS_PLA_PLUS
    {30, 40, 50, 6, true},   // SUNLU_PLA
    {30, 40, 50, 6, true},   // SUNLU_PLA_PLUS
    {30, 40, 50, 6, true},   // SUNLU_PLA_PLUS2
    {30, 40, 50, 6, true},   // SUNLU_PLA_MATTE
    {30, 40, 50, 6, true},   // SM3D_PLA_MATTE
    {20, 30, 60, 6, true},   // ESUN_EPETG_LITE (secado por criterio propio)
    {20, 30, 60, 6, true},   // SUNLU_PETG (secado por criterio propio)
    {20, 30, 80, 0, true},   // FF_ASA_BASIC (fabricante: 80 °C, sin horas)
    {20, 30, 80, 4, false},  // SM3D_ASA ⚠️
    {20, 30, 80, 5, false},  // INNOVATEFIL_ASA_CF ⚠️
    {20, 30, 50, 4, true},   // SMARTFIL_FLEX_93A (fabricante: 50 °C, 4 h; 12-12-2026)
    {30, 40, 50, 6, false},  // GEN_PLA
    {20, 30, 60, 6, false},  // GEN_PETG
    {20, 30, 80, 4, false},  // GEN_ASA
    {20, 30, 80, 5, false},  // GEN_ASACF
    {20, 30, 50, 6, false},  // GEN_TPU
};

static const MaterialId MAT_GENERICO[N_FAM] = {MAT_GEN_PLA, MAT_GEN_PETG, MAT_GEN_ASA, MAT_GEN_ASACF, MAT_GEN_TPU};

// Referencia compilada (catálogo de fábrica). Desde la v3 el catálogo en uso llega de la página de bobina.
struct Referencia {
  uint16_t id;
  Familia fam;
  MaterialId mat;
  const char *corto;     // "|" = salto de línea
  const char *completo;
};

}  // namespace cajas
