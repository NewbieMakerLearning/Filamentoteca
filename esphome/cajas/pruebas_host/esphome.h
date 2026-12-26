#pragma once
#include <cstdint>
#include <cstdio>
#include <cstdarg>
#include <string>
#include <vector>
#include <cmath>
extern uint32_t g_millis;
extern std::vector<std::string> g_cmds;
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
namespace select {
struct Select;
struct SelectCall { Select *s; std::string o; void set_option(const std::string &x) { o = x; } void perform(); };
struct Select { std::string opt = "Sin bobina"; std::string current_option() const { return opt; } SelectCall make_call() { return SelectCall{this, ""}; } };
inline void SelectCall::perform() { s->opt = o; }
}
namespace text {
struct Text;
struct TextCall { Text *t; std::string v; void set_value(const std::string &x) { v = x; } void perform(); };
struct Text { std::string state; TextCall make_call() { return TextCall{this, ""}; } };
inline void TextCall::perform() { t->state = v; }
}
namespace number { struct Number { float state = NAN; }; }
}
