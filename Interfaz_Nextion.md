# **ESPECIFICACIÓN DE LA INTERFAZ NEXTION**

## **ESTE DOCUMENTO DEFINE PÁGINAS, COMPONENTES, ALMACENAMIENTO Y PROTOCOLO ESP32 ↔ NEXTION.**

![Página principal, grupo F1–F10](img/foto_nextion_v2_F1-F10.jpg)

![Página principal, grupo F11–F20](img/foto_nextion_v2_F11-F20.jpg)

*Página principal: los dos grupos que se alternan. En la segunda foto, las cajas no tienen sensor. «No en Spoolman» = la caja tiene referencia asignada en la pantalla, pero en Spoolman no hay ninguna bobina en ella.*

---

## **1. PRINCIPIOS**

- **La Nextion es una vista "tonta"**: no guarda datos ni decide estados. Toda la lógica (estados, paginación, asignaciones) vive en el ESP32. Una sola fuente de verdad; cambiar el HMI no pierde configuración.
- **Todo legible sin color**: estado en texto + icono + grosor de borde; el color de fondo es solo apoyo.
- El ESP32 envía datos **solo cuando cambian** y refresca la página completa al entrar en ella.

---

## **2. PROYECTO NEXTION**

| Parámetro | Valor |
|---|---|
| Modelo | NX8048P070-011C-Y, 800×480, horizontal |
| Codificación | UTF-8 (necesaria para á, í, ñ, °) |
| Program.s | `int hb=30` (declarado tras `int sys0…`; las declaraciones deben ir antes de cualquier orden) · `baud=115200` (se usa `baud` y no `bauds` para no escribir la EEPROM en cada arranque) |
| Envío de eventos | "Send Component ID" activado en todo componente táctil |

**Fuentes** (mínimas, para ahorrar flash y trabajo):

| **Id** | **Tamaño** | **Uso** | **Juego de caracteres** |
|---|---|---|---|
| f0 | 16 px | Referencias, información | 139 caracteres especificados (ASCII + acentos, ñ, ü, ç, °, …) |
| f1 | 22 px negrita | ID de caja, estado, títulos, botones | Igual que f0 |
| f2 | 48 px negrita | Humedad | Igual que f0 |

Las fotos son con Bahnschrift. Cualquier fuente proporcional sirve si los textos caben; usa una con licencia libre si vas a compartir el resultado. Se generan en el editor (*Tools → Font Generator*), en utf-8.

**Iconos** (imágenes 24×24, fondo transparente): `ok` ✓ · `vigilar` ! · `secar` gota · `sindatos` ? · `vacia` (caja vacía).

---

## **3. ESTADOS DE UNA CAJA**

Prioridad de arriba abajo (se muestra el primero que se cumpla):

| **Estado** | **Condición** | **Texto** | **Icono** | **Borde** | **Fondo** (apoyo) |
|---|---|---|---|---|---|
| VACÍA | Caja marcada "sin bobina" (manda sobre SIN DATOS: sin bobina no hay nada que vigilar) | `VACÍA` | caja | 1 px | Gris oscuro |
| SIN DATOS | Caja **con bobina** y > 15 min sin anuncio | `SIN DATOS` | ? | 1 px | Gris |
| SECAR | HR > límite rojo del material | `SECAR` | gota | 6 px | Rojo |
| VIGILAR | HR entre límites | `VIGILAR` | ! | 3 px | Azul |
| OK | HR < límite verde | `OK` | ✓ | 1 px | Verde |

- **Histéresis de 1 punto** de HR en cada límite, para que el estado no oscile con una lectura en el borde.
- Caja VACÍA: se sigue mostrando la HR si el sensor emite (sirve para ver el estado de la silica); `--%` si no hay lecturas recientes.
- **Batería baja** (< 2,5 V, estimación a validar): no cambia el estado; la línea de batería pasa a `BAT BAJA` en texto invertido.
- Referencia con ID inexistente en el catálogo (p. ej. tras borrarla): texto `Ref. desconocida (ID n)` y sin umbrales → se trata como VIGILAR.

---

## **4. PÁGINAS**

### **4.0 `main` — 10 TARJETAS, 2 GRUPOS (V2)**

> [!IMPORTANT]
> **v2:** 20 cajas con las mismas 10 tarjetas. El grupo visible (F1–F10 o F11–F20) **alterna cada 30 s** (`rotacion_s` del YAML) solo en `main` con la pantalla encendida. Tocar la **cabecera** (`mGrp`, 0,0,800,40) cambia de grupo. Cualquier toque en `main` para la alternancia **60 s**. Tras cada cambio de grupo se ignoran las tarjetas **0,5 s** (evita abrir la caja equivocada). Si la pantalla se enciende por un aviso, muestra primero el grupo de esa caja. `tTit` = `F1–F10  ·  1/2` y, si el otro grupo tiene cajas en SECAR o SIN DATOS, `  ·  F11–F20: 2 avisos`. El sufijo `i` de los componentes es el **hueco** (0–9); la caja es `grupo × 10 + i`. `tId i` lo escribe el ESP32.

**Cabecera** (y 0–40): `tTit` "Cajas de filamento" (f1, izquierda) · `tHora` HH:MM por SNTP (f1, derecha).

**Tarjetas**: 2 filas × 5, 152×211 px, separación 6 px.
- Caja i (0–9): columna c = i mod 5, fila r = i div 5.
- Origen: x = 8 + 158·c ; y = 46 + 217·r.
- **Nombres:** el sufijo `i` es el número de caja menos 1. F1 = `tF0`, `tId0`, `pIco0`, `tEst0`, `tRef0`, `tHum0`, `tInf0`, `mT0`; F10 = `tF9` … `mT9`. `tTit` es solo el título de la cabecera; no hay `tTit0`….

| **Caja** (i) | **Origen x, y** | **Caja** (i) | **Origen x, y** |
|---|---|---|---|
| F1 (0) | 8, 46 | F6 (5) | 8, 263 |
| F2 (1) | 166, 46 | F7 (6) | 166, 263 |
| F3 (2) | 324, 46 | F8 (7) | 324, 263 |
| F4 (3) | 482, 46 | F9 (8) | 482, 263 |
| F5 (4) | 640, 46 | F10 (9) | 640, 263 |

Componentes de cada tarjeta, numerados de arriba abajo. Coordenadas relativas al origen de la tarjeta:

| **Nº** | **Componente (F1 … F10)** | **x, y, w, h** | **Fuente** | **Contenido** |
|---|---|---|---|---|
| 1 | `tF0` … `tF9` (fondo + borde) | 0, 0, 152, 211 | — | Color y `borderw` según estado |
| 2 | `tId0` … `tId9` | 6, 4, 60, 28 | f1 | `F1` … `F10` |
| 3 | `pIco0` … `pIco9` | 122, 6, 24, 24 | — | Icono del estado |
| 4 | `tEst0` … `tEst9` | 6, 34, 140, 26 | f1 | `OK` / `VIGILAR` / `SECAR` / `SIN DATOS` / `VACÍA` |
| 5 | `tRef0` … `tRef9` | 6, 62, 140, 54 | f0 | Nombre corto de la referencia, hasta 3 líneas. La Nextion corta palabras al ajustar la línea, por eso el salto se marca en el catálogo con `|` y el ESP32 lo sustituye por `\r` |
| 6 | `tHum0` … `tHum9` | 6, 118, 140, 52 | f2 | `23 %` (`-- %` sin datos) |
| 7 | `tInf0` … `tInf9` | **v2:** 6, 190, 140, 18 (v1: 6, 172, 140, 36) | f0 | **v2**, una línea, por prioridad: `Secar 50 °C, 6 h` · `Cambiar pila` · comprobación cruzada (`VARIAS BOBINAS`, `En Spoolman: #27` si la caja está VACÍA en pantalla, `No en Spoolman`, `Ref. no coincide`) · `COMPRAR` · `HAY RECAMBIO` · vacío. «hace X min» pasa a `detalle` (`tUlt`) |
| 7b | `pBat0` … `pBat9` (v2) | 6, 173, 16, 16 | — | Icono de batería por forma: 0 vacía con aspa (≤ umbral baja), 1–3 barras (≤ 35 %, ≤ 60 %, > 60 %). Imagen = 5 + estado × 4 + nivel |
| 7c | `tBat0` … `tBat9` (v2) | 24, 172, 52, 18 | f0 | `87%`. Baja (≤ 15 %): texto invertido (fondo blanco). Crítica (≤ 10 %): icono y número parpadean a 1 Hz. Umbrales editables en la web (`Batería baja (%)`, `Batería crítica (%)`) |
| 7d | `tGr0` … `tGr9` (v2) | 78, 172, 68, 18 | f0, derecha | Gramos restantes de Spoolman (`845 g`; `845 g?` si el dato tiene > 15 min; `-- g` si la página nunca respondió; vacío si no hay bobina) |
| 8 | `mT0` … `mT9` | 0, 0, 152, 211 | — | Zona táctil de toda la tarjeta → página `detalle` |

Posición absoluta en pantalla = origen de la tarjeta + posición relativa. Ejemplo: `tEst7` (F8) = (324 + 6, 263 + 34) = (330, 297).

v2: 90 componentes de datos + 10 zonas táctiles + `mGrp`: muy por debajo del límite de la Nextion.

**Aviso de receptor caído**: `tSinCon` (texto grande a pantalla completa, oculto). Temporizador `tmHb` (1 s): `hb--`; si `hb<=0` → `vis tSinCon,1`. El ESP32 escribe `hb=30` cada 10 s. Si el ESP32 se cuelga, la pantalla deja de mostrar datos viejos como si fueran buenos.

### **4.1 `detalle` — UNA CAJA**

| **Componente** | **Contenido** |
|---|---|
| `tTit` | `Caja F3` |
| `tRef` | Referencia completa |
| `tHum`, `tTem` | HR y temperatura |
| `tBat` | `87 % · 2,95 V` |
| `tUlt` | Última lectura: `hace 3 min` |
| `tRssi` | `RSSI -78 dBm` (cobertura) |
| `tMac` | MAC del sensor (comprobar que la caja física coincide); `Sin sensor (MAC pendiente)` en F11–F20 hasta flashearlos |
| `tGr` (v2) | `Spoolman: #27 · 845 g · HAY RECAMBIO` + comprobación cruzada + `(dato de hace X min)` si es viejo |
| `tUmb` | `OK < 20 % · VIGILAR 20–30 % · SECAR > 30 %` |
| `tSec` | `Secado: 50 °C, 6 h` |
| `bCambiar` | → página `familia` |
| `bVacia` | Marca la caja como VACÍA |
| `bVolver` | → `main` |

### **4.2 `familia` — PASO 1**

- `tTit`: `Caja F3 · elige tipo`
- Botones `bFam0`–`bFam4` (2 columnas, 370×80): PLA · PETG · ASA · ASA-CF · TPU
- `bCancelar` → `main`

### **4.3 `referencia` — PASO 2**

- `tTit`: `Caja F3 · PLA (1/3)`
- Botones `bRef0`–`bRef7` (2 columnas × 4 filas, 380×70, f0, 2 líneas): nombre corto de cada referencia. Los botones sobrantes de la última página se ocultan.
- `bAnt` `<` · `bSig` `>` · `bOtro` `Otro…` · `bCancelar`
- PLA ≈ 23 referencias → 3 páginas; el resto, 1 página.

### **4.4 `otro` — REFERENCIA EN TEXTO LIBRE**

- `tTxt` (máx. 40 caracteres) con el teclado propio de la Nextion (propiedad `key`; el editor añade la página del teclado).
- `bGuardar` · `bCancelar`.
- Usa los umbrales de la familia elegida en el paso 1.

**Vuelta automática**: las páginas 1–4 vuelven a `main` tras 60 s sin tocar (120 s en `otro`).

---

## **5. ALMACENAMIENTO EN EL ESP32**

| **Dato** | **Dónde** | **Motivo** |
|---|---|---|
| Umbrales y secado | En cada referencia del catálogo; `materiales.h`, compilado, solo para «Otro…» y el catálogo de fábrica | Un material nuevo no pide OTA |
| Catálogo de referencias | Flash; se descarga de la página de bobinas (`GET /api/catalogo`) cuando cambia. `referencias.h`, compilado, hasta la primera descarga o si no usas la página | Spoolman es la fuente |
| MAC → caja (F1–F20) | Sustituciones del YAML (`!secret mac_fN`) | Fijo |
| Referencia asignada a cada caja | Flash, por id. Los 20 `select` de la web son solo la vista | Persistente aunque cambie la lista |
| Texto de "Otro…" de cada caja | 20 entidades `text` (template) con `restore_value`, máx. 40 | Editable también desde la web |
| Gramos y avisos (v2) | RAM; se piden a la página de bobina cada 5 min, al despertar y al cambiar una asignación | Spoolman es la fuente |

**Formato del catálogo** (firmware v3 y página v6.6 o posteriores): primera línea `v1;crc;n`; después, una línea por referencia. El CRC-32 es de todo lo que va tras la primera línea. Una descarga incompleta se descarta y sigue el catálogo anterior.

```
id;familia;ok;secar;°C;horas;confirmado;corto;completo
1;PLA;30;40;50;6;1;FF PLA Basic|blanco;Flashforge PLA Basic blanco
```

- `|` en el nombre corto = salto de línea en la tarjeta (máx. 3 líneas de 15 caracteres). Se edita en la página, «Pantalla de las cajas».
- Cada caja guarda el **id**, no la posición en la lista. Un id no se reutiliza nunca.
- Tope: 12 000 B, unas 170 referencias.
- Escrituras en flash solo al cambiar una asignación o el catálogo: desgaste despreciable.

> [!IMPORTANT]
> **Alta de referencias:** en la página de bobinas, sin OTA. Sin la página, con `catalogo.csv` y OTA. Detalle en [esphome/cajas/README.md](esphome/cajas/README.md).
> - **Material fuera de las cinco familias:** hay que indicar en la página su humedad, su secado y en qué botón sale. Un botón más exigiría cambiar la interfaz.
> - **Web del ESP32:** asigna una referencia a cada caja y escribe «Otro…», como respaldo de la pantalla.

---

## **6. PROTOCOLO ESP32 ↔ NEXTION**

UART1, GPIO17 (TX) / GPIO18 (RX), 115200 baudios. Componente `nextion` de ESPHome.

**ESP32 → Nextion**

| **Cuándo** | **Qué** |
|---|---|
| La Nextion arranca o se reinicia (mensaje de "lista") | Refresco completo de la página actual |
| Entrada en una página (`sendme` en su evento de inicio → id de página) | Refresco completo de esa página |
| Cambia HR (entera), batería, estado o referencia de una caja | Solo los componentes de esa tarjeta, si `main` está visible; si no, se marca para el siguiente refresco |
| Cada 10 s | `hb=30` |
| Cada 60 s | Hora y "hace X min" |
| Cada 30 s (v2) | Cambio de grupo en `main`: redibujado completo ≈ 1,5 kB ≈ 0,13 s [cálculo] |
| Cada 1 s (v2), solo con batería crítica visible | `vis pBat i` / `vis tBat i` (parpadeo; < 50 B/s) |

Refresco completo de `main`: unos 1,5 kB → ~0,13 s a 115200 baudios (cálculo).

**Nextion → ESP32**

- Solo eventos de toque (id de página + componente) y cambios de página. Toda la reacción la decide el ESP32 (caja seleccionada, familia, página de la lista).
- "Otro…": al pulsar `bGuardar`, el ESP32 lee `tTxt.txt` .

**Subida del HMI**: `.tft` por WiFi con `upload_tft` de ESPHome; sin tarjeta SD.

---

## **7. BRILLO**

Motivo: pantalla encendida 24/7 → desgaste de la retroiluminación y consumo innecesario.
- 100 % al tocar; bajar al 20 % tras 5 min sin tocar.
- Volver al 100 % automáticamente si alguna caja pasa a SECAR o SIN DATOS.
- **Apagado (reposo) tras 15 min sin tocar** (`touch_sleep_timeout`, sustitución `apagado_s` en el YAML). Se enciende al tocar (el primer toque solo despierta).
- Se enciende sola (100 %) cuando una caja **con bobina** pasa a SECAR o SIN DATOS (solo en la transición; una caja VACÍA nunca la enciende).
- Al despertar, el ESP32 envía `hb=30` y redibuja la página actual (lo enviado en reposo se pierde).
- Tras encenderse por `sleep=0` (aviso) la Nextion **no vuelve a apagarse sola**; el ESP32 la apaga (`sleep=1`) pasados `apagado_s` sin toques. Tras despertar por un toque, el apagado lo sigue haciendo la propia Nextion (`thsp`).
- Sin apagado nocturno por ahora.

---

## **8. MODOS DE FALLO CUBIERTOS**

| **Fallo** | **Respuesta** |
|---|---|
| Sensor sin batería, fuera de alcance o averiado | SIN DATOS a los 15 min |
| ESP32 colgado o sin alimentación | La Nextion muestra "SIN CONEXIÓN" a los 30 s |
| Reinicio de la Nextion | El ESP32 detecta el arranque y refresca |
| Reinicio del ESP32 | Asignaciones en flash; tarjetas en SIN DATOS hasta recibir anuncios |
| HR en el límite | Histéresis de 1 punto |
| Referencia borrada del catálogo | `Ref. desconocida (ID n)` |
| Sensor cambiado de caja por error | MAC visible en `detalle` |

---

## **9. COMPROBAR LA INTERFAZ**

1. En Nextion Editor: que quepan los textos más largos (`SIN DATOS`, un nombre corto de 3 líneas, `En Spoolman: #123`).
2. En el simulador: navegación `main` → `detalle` → `familia` → `referencia` → `main`. Enviar a mano una orden por componente; si devuelve `1A FF FF FF`, el nombre está mal escrito.
3. Con el ESP32: las cajas con sensor muestran datos; las demás, SIN DATOS o VACÍA.
4. Al desconectar el ESP32, «SIN CONEXIÓN» a los 30 s.
5. Al reiniciarlo, se conservan las asignaciones.

---

## **10. IDS, COLORES Y DETALLES DEL HMI V2**

**Ids de página:** main 0 · detalle 1 · familia 2 · referencia 3 · otro 4 · keybdA 5 (teclado que añade el editor; no renombrar ni borrar).

**Ids de las zonas táctiles** (los usa el ESP32; si se borra y recrea una zona táctil, su id cambia y hay que actualizar esta tabla y el YAML):

| **Caja** | **Componente** | **id** |
|---|---|---|
| F1 | mT0 | 9 |
| F2 | mT1 | 17 |
| F3 | mT2 | 25 |
| F4 | mT3 | 33 |
| F5 | mT4 | 41 |
| F6 | mT5 | 49 |
| F7 | mT6 | 57 |
| F8 | mT7 | 65 |
| F9 | mT8 | 73 |
| F10 | mT9 | 81 |

`mGrp` (cabecera de `main`) = **id 114**: va en `id_mgrp` del YAML.

**Ids de componentes con evento** (el ESP32 los usa; si se borra y recrea un componente, su id cambia y hay que actualizar esta tabla y el YAML):

| **Página (id)** | **Componente** | **id** |
|---|---|---|
| detalle (1) | bVacia | 12 |
| familia (2) | bFam0 PLA · bFam1 PETG · bFam2 ASA · bFam3 ASA-CF · bFam4 TPU | 2 · 3 · 4 · 5 · 6 |
| referencia (3) | bRef0 … bRef7 | 2 … 9 |
| referencia (3) | bAnt · bSig | 10 · 11 |
| otro (4) | bGuardar | 4 |

**Imágenes:** 0 ok, 1 vigilar, 2 secar, 3 sindatos, 4 vacia; 5–24, batería ([iconos](Nextion/interfaz_hmi/iconos)).

**Colores 565:** OK 800 · VIGILAR 497 · SECAR 36864 · SIN DATOS 23243 · VACÍA 10597 · texto 65535.

**Al construirlo:**
- **No borres ni recrees componentes táctiles, ni cambies el orden de capas:** el id cambia y el firmware deja de reconocer el toque.
- Borde de tarjeta: `style = border` en `tFi` activa `borderc` y `borderw`. Textos interiores con `sta = solid color`.
- `pBat i`, `tBat i` y `tGr i` quedan por encima de `mT i`. Desactiva su toque con `tsw pBat0,0` (y los demás) en el *Preinitialize Event* de `main`.
- `tSinCon` tiene que ser la capa superior, para tapar todo lo demás. Está oculto hasta que falta `hb`.
- `sendme` en el evento de inicio de cada página: así sabe el ESP32 en cuál está.
- La navegación pura la hace la Nextion: `bVolver` → `page main`; `bCambiar` → `page familia`; `bOtro` → `page otro`; cancelar vuelve al paso anterior.
- `tmVol`: vuelta a `main` a los 60 s en `detalle`, `familia`, `referencia` y `otro`.
- `tTxt` (página `otro`) con `vscope` global, para conservar el texto al volver del teclado.
- El salto de línea `\r` funciona enviado como orden, no escrito en el editor.
- El teclado de la Nextion solo tiene ASCII. Para acentos y ñ, escribe «Otro…» desde la web del ESP32.
- El editor avisa de que `tF` y `mT` se solapan: es lo esperado.
