#pragma once
#include <cstdint>
#include <cstdio>
#include <cstdarg>
#include <string>
#include <vector>
#include <cmath>
#include <cstring>
#include <functional>
#include <map>
extern uint32_t g_millis;
extern std::vector<std::string> g_cmds;
inline std::map<uint32_t, std::string> g_flash;
inline int g_escrituras = 0, g_errores = 0;
#define ESP_LOGW(tag, ...) do { printf("[W] " __VA_ARGS__); printf("\n"); } while (0)
#define ESP_LOGI(tag, ...) do { printf("[I] " __VA_ARGS__); printf("\n"); } while (0)
namespace esphome {
inline uint32_t millis() { return g_millis; }
struct ESPTime { bool is_valid() const { return true; } std::string strftime(const char *) const { return "12:00"; } };
namespace nextion {
struct Nextion {
  void send_command_printf(const char *f, ...) { char b[300]; va_list ap; va_start(ap, f); vsnprintf(b, sizeof b, f, ap); va_end(ap); g_cmds.push_back(b); }
  void sleep(bool s) { g_cmds.push_back(s ? "sleep=1" : "sleep=0"); }
};
}
// Imitación de la flash: guarda por clave; g_flash sobrevive a un "reinicio" de la prueba.
struct ESPPreferenceObject {
  uint32_t clave = 0;
  template<typename T> bool save(const T *p) { const char *b = reinterpret_cast<const char *>(p); g_flash[clave] = std::string(b, sizeof(T)); g_escrituras++; return true; }
  template<typename T> bool load(T *p) { auto i = g_flash.find(clave); if (i == g_flash.end() || i->second.size() != sizeof(T)) return false; memcpy(p, i->second.data(), sizeof(T)); return true; }
};
struct Preferences { template<typename T> ESPPreferenceObject make_preference(uint32_t c) { return {c}; } bool sync() { return true; } };
inline Preferences prefs_, *global_preferences = &prefs_;
template<typename T> struct FixedVector : std::vector<T> { void init(size_t n) { this->reserve(n); } };
namespace select {
struct Select;
struct SelectCall { Select *s; std::string o; void set_option(const std::string &x) { o = x; } void perform(); };
struct Traits { std::vector<const char *> o; void set_options(const FixedVector<const char *> &p) { o.assign(p.begin(), p.end()); } };
// Como el select template de ESPHome: guarda la posición, no el texto, y avisa al publicar.
struct Select {
  Traits traits; size_t indice = 0; std::function<void()> on_value;
  std::string current_option() const { return indice < traits.o.size() ? traits.o[indice] : ""; }
  void publish_state(const std::string &x) { for (size_t i = 0; i < traits.o.size(); i++) if (x == traits.o[i]) { indice = i; if (on_value) on_value(); return; } printf("[E] opción no válida: %s\n", x.c_str()); g_errores++; }
  SelectCall make_call() { return SelectCall{this, ""}; }
};
inline void SelectCall::perform() { s->publish_state(o); }
}
namespace text {
struct Text;
struct TextCall { Text *t; std::string v; void set_value(const std::string &x) { v = x; } void perform(); };
struct Text { std::string state; TextCall make_call() { return TextCall{this, ""}; } };
inline void TextCall::perform() { t->state = v; }
}
namespace number { struct Number { float state = NAN; }; }
}
