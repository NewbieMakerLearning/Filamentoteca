# **DISEÑO DEL SISTEMA — CAJAS SECAS DE FILAMENTO**

Decisiones del sistema y su motivo: arquitectura, sensores, conexionado, software y umbrales de humedad. Para montarlo, empieza por el [README](README.md).

---

## **1. ARQUITECTURA**

![Arquitectura del sistema](img/arquitectura.svg)

- Cada caja lleva un sensor que emite sus datos sin emparejamiento ni nube.
- El ESP32 identifica cada caja por la **MAC** del sensor.
- El sistema funciona **de forma autónoma**: no depende de Home Assistant. Si la página de bobina no responde, la humedad sigue igual y los gramos muestran el último valor con `?`.
- **20 cajas:** la carga BLE es de 20 sensores × 1 anuncio/10 s = 2 anuncios/s, trivial para el escaneo pasivo [cálculo]. Una caja sin sensor lleva `00:00:00:00:00:xx` como MAC en `secrets.yaml` y sale como «Sin sensor».

---

## **2. SENSORES**

| Dato | Valor | Estado |
|---|---|---|
| Modelo | Xiaomi LYWSD03MMC, versión china, HW B1.6 | Confirmado |
| Firmware | pvvx ATC v5.9 (desde stock 2.1.1_0159) | Confirmado |
| Formato de anuncio | PVVX, sin cifrar | Decidido |
| Anuncio / medida | 10 s / cada 30 anuncios (5 min) | Decidido |
| Aviso local en la caja | Carita "Comfort" (HR > 20 % → triste) | Decidido |

**Motivos:**
- pvvx elimina la dependencia de Mi Home y permite lectura directa por BLE.
- Intervalos largos: la HR en caja cerrada varía en horas; la B1.6 consume más que revisiones anteriores.
- Se mantiene el anuncio de 10 s en vez de 3–5 min: a 10 s el anuncio ya no domina el consumo (LCD + reposo + medidas son la base) y con 3–5 min quedaría muy poco margen ante anuncios perdidos (el ESP32 comparte radio WiFi/BLE). Pvvx solo publica consumos de la B1.4 (14–15 µA con anuncio de 2,5 s).

**Dentro de cada caja** el sensor va en la cuna de la base de sílice (bandeja V4; piezas, montaje e impresión en [contenedor de sílice V4](impresion_3d/contenedor_silice/README.md)):

![Base de sílice V4 montada (render Blender)](impresion_3d/contenedor_silice/img/render_base_silice_v1.png)

---

## **3. HARDWARE RECEPTOR**

### **3.1 MICROCONTROLADOR: ESP32-S3-DEVKITC-1 (WROOM-1-N16R8)**

Placa usada: **compatible con ESP32-S3-DevKitC-1**, no la oficial de Espressif (módulo WROOM-1-N16R8, dos USB-C y LED RGB; serigrafía de pines distinta). Las medidas de la cuna del soporte son las de esta placa.

<img src="img/foto_esp32s3_v1.jpg" alt="ESP32-S3 compatible con DevKitC-1" width="360">

Elegido frente a la ESP32-C3 mini por:
- Antena PCB del módulo WROOM (diseño de referencia) — crítico para recibir BLE a través de cajas y balda. Las C3 mini clónicas tienen problemas de RF conocidos.
- 2 núcleos, 3 UART (uno libre para depuración) y margen para crecer (WiFi/HA).

### **3.2 CONEXIÓN A LA NEXTION (UART1)**

| ESP32-S3 | Nextion |
|---|---|
| GPIO17 (TX) | RX |
| GPIO18 (RX) | TX |
| GND | GND |
| — | 5 V desde la fuente |

- **Velocidad: 115200 baudios**. Se fija con `baud=115200` en el Program.s del HMI (se usa `baud`, no `bauds`, para no escribir la EEPROM en cada arranque). Permite subir el `.tft` por WiFi con ESPHome (`upload_tft`), ~90 s por MB.

**GPIO a evitar:**

| GPIO | Motivo |
|---|---|
| 35, 36, 37 | PSRAM octal (N16R8) |
| 0, 3, 45, 46 | Strapping (arranque) |
| 19, 20 | USB nativo |
| 43, 44 | UART0 (consola) |

### **3.3 PANTALLA**

- Nextion **NX8048P070-011C-Y**: serie Intelligent, 7", 800×480, táctil capacitiva, con carcasa.

![Nextion 7" con la página principal, grupo F1–F10](img/foto_nextion_v2_F1-F10.jpg)

### **3.4 ALIMENTACIÓN Y CONEXIONADO**

- Fuente **comercial de 5 V** con un cable **USB-A → 2 × USB-C**: un USB-C al ESP32 y el otro a un **USB-C hembra soldado a cables dupont** que alimentan la Nextion por J4 (5V/GND). Etiqueta de la Nextion: **DC 5 V / mín. 1 A**.
- **Corriente de la fuente: ≥ 2 A.** Nextion 1 A (etiqueta) + ESP32-S3 con WiFi y BLE ≈ 0,5 A en picos [estimación] ≈ 1,5 A; 2 A deja un margen del 30 % [cálculo].
- **GND común** entre ESP32 y Nextion: el cable USB-A → 2 × USB-C ya los une dentro del cable. Además, el cable GND que va a la Nextion se divide y llega al pin GND del ESP32: es redundante para la alimentación, pero da a la UART un retorno corto junto a TX/RX. Las dos salidas deben ser de la misma fuente.
- **Tensión en J4 con el brillo al 100 %: 4,94 V** (medida; mínimo 4,75 V). Los cables dupont suelen ser finos (28 AWG); si se cambia el cableado, volver a medir y, si cae, usar cable más grueso en 5V/GND.
- **Lección:** alimentada desde el puerto USB-A de un cargador GaN de 4 puertos (Ugreen CD226, 5 V 3 A), la Nextion se reiniciaba cada ~30 s, también sin ESP32; con otro cargador dejó de hacerlo. Causa probable: el cargador corta o renegocia la salida con poca carga. No usar cargadores multipuerto/GaN para la Nextion.
- **No** alimentar la Nextion desde el pin 5V del ESP32 ni desde el USB del PC.

### **3.5 MONTAJE**

**Soporte articulado** (piezas, impresión y montaje en [soporte de la Nextion](impresion_3d/soporte_nextion/README.md)):

![Soporte articulado de la Nextion](impresion_3d/soporte_nextion/img/soporte_nextion_render_v1.png)

- Pantalla **apaisada** sobre **perfil 3030 vertical**. Mordaza con 2 × M6×20 y tuercas martillo; la altura se ajusta deslizándola.
- **Inclinación de −20° a +30°**, continua por fricción: se afloja el pomo, se orienta y se aprieta. Eje M6×25 con arandela Belleville.
- Marco en H atornillado a los 4 insertos M3 de la Nextion (M3×16; los insertos están en los soportes de montaje en panel de la Nextion). Separadores de 5 mm: hueco medido con el M3×16 apretado; con 8 mm el tornillo apenas agarraba. **El marco no tapa las rejillas de ventilación.**
- **ESP32 en cuna aparte** sobre la barra izquierda (lado de J4), apoyada en un asiento rebajado y sujeta con un **anillo de velcro**. La placa no baja porque el cable USB va sujeto con brida a la H. Antena por encima del borde superior de la pantalla, a ~28 mm de su tapa y a ~69 mm del perfil. USB-C hacia abajo. GPIO17, GPIO18 y GND con 3 cables soldados bajo los pines (en la cuna no cabe un dupont).
- Material: eSUN ePETG-Lite negro, todas las piezas sin soportes.


---

## **4. SOFTWARE**

- **ESPHome** autónomo en el ESP32-S3, framework ESP-IDF.
- **WiFi activado** para OTA y logs. La API de Home Assistant está desactivada; se activa añadiendo `api:` al YAML.
- **Panel ESPHome**: en un contenedor Docker, para compilar e instalar el firmware.
- **Primer flasheo**: por USB desde Windows (web.esphome.io); después OTA.
- **Detección de sensor caído**: sin datos durante **15 min** (~90 anuncios perdidos) → estado "SIN DATOS".
- **Servidor web** del ESP32 (`web_server`) con usuario y contraseña, para editar material y color desde el móvil.

---

## **5. INTERFAZ EN LA NEXTION**

Especificación detallada (páginas, componentes, protocolo): [Interfaz_Nextion.md](Interfaz_Nextion.md).

Un recuadro por caja (F1–F20; la página principal muestra 10 y **alterna F1–F10 / F11–F20 cada 30 s**; tocar la cabecera cambia de grupo; tras tocar, 60 s sin alternar) con:
- Humedad (grande)
- Batería
- Material
- Referencia de la bobina en texto (marca + gama + color, p. ej. "SUNLU PLA Matte Black"). Sin muestra de color.
- Gramos restantes, `COMPRAR`, `HAY RECAMBIO`, comprobación cruzada con Spoolman e icono de batería de 4 niveles: detalle en [Interfaz_Nextion.md](Interfaz_Nextion.md) §4.

**Estados** (pensados para leerse sin distinguir colores; una caja sin bobina es VACÍA aunque su sensor no emita, y nunca avisa): el estado se lee por **texto + icono + grosor de borde**; el color de fondo es solo apoyo. No se usa el color como único indicador.

| Texto | Icono | Fondo (apoyo) | Significado |
|---|---|---|---|
| OK | ✓ | Verde | HR correcta |
| VIGILAR | ! | Azul | HR acercándose al límite |
| SECAR | gota | Rojo | Secar → mostrar temperatura y tiempo de secado del material |
| SIN DATOS | ? | Gris | Sin datos del sensor (> 15 min) |
| VACÍA | caja | Gris oscuro | Caja marcada sin bobina; manda sobre SIN DATOS y nunca avisa |

---

## **6. MATERIALES**

### **6.1 UMBRALES Y SECADO**

Elaborado con la documentación de los fabricantes y calibraciones propias.

Son los valores de `esphome/cajas/materiales.h`. Para añadir otra marca o gama: [esphome/cajas/README.md](esphome/cajas/README.md) §1.2.

| Familia | Verde | Azul | Rojo | Secado | Origen |
|---|---|---|---|---|---|
| PLA (todas las marcas) | < 30 % | 30–40 % | > 40 % | **50 °C, 6 h** | HR: Prusa (< 30 %, tolerable 40 %). Secado: Flashforge 50 °C 4–6 h; SUNLU 45–50 °C 3–6 h; validado en las calibraciones propias (6 h a 50 °C + purga) |
| PETG eSUN ePETG Lite | < 20 % | 20–30 % | > 30 % | **60 °C, 6 h** | HR: Prusa (< 20 %). Secado: criterio propio; la etiqueta no indica secado; comprobar con purga |
| PETG SUNLU | < 20 % | 20–30 % | > 30 % | **60 °C, 6 h** | HR: Prusa (< 20 %). Secado: criterio propio; la etiqueta no indica secado; comprobar con purga |
| ASA Flashforge Basic | < 20 % | 20–30 % | > 30 % | **80 °C** | HR: Flashforge (≤ 20 % sellado con desecante); Prusa (< 30 %). Secado: Flashforge 80 °C |
| ASA Smart Materials 3D | < 20 % | 20–30 % | > 30 % | **80 °C, 4 h** ⚠️ | HR: igual que ASA Flashforge. Secado: genérico (Prusa ASA 80 °C, 4 h); sin dato del fabricante |
| ASA-CF Innovatefil | < 20 % | 20–30 % | > 30 % | **80 °C, 5 h** ⚠️ | HR: igual que ASA. Secado: genérico (fichas ASA-CF de otros fabricantes: 80 °C 5–8 h); sin dato del fabricante |
| TPU Smartfil Flex 93A | < 20 % | 20–30 % | > 30 % | **50 °C, 4 h** | HR: criterio de diseño (TPU más higroscópico que PLA; mínimo los umbrales de PETG). Secado: confirmado por Smart Materials 3D |

**Criterios:**
- El límite verde→azul procede de las recomendaciones de almacenamiento de los fabricantes.
- El corte azul→rojo (+10 puntos) es **criterio de diseño**, no dato de fabricante: ningún fabricante publica un umbral de secado.
- ⚠️ = valor genérico: el fabricante no lo publica. Comprueba la etiqueta de la bobina.

**Restricciones conocidas:**
- Bobinas SUNLU PLA: resistencia térmica < 70 °C.
- PETG: riesgo de fusión de espiras con exposición prolongada > 65 °C.
- No secar ASA ni ASA-CF a 80 °C junto con PLA, PETG o TPU en la misma cámara del secador.
- TPU Smartfil Flex 93A: 50 °C como máximo (confirmado por el fabricante).
- Las etiquetas de la bobina/caja prevalecen sobre esta tabla.

### **6.2 EDICIÓN DE MATERIAL Y COLOR**

- Se guardan en el **ESP32** (memoria persistente; sobreviven a reinicios y cortes).
- **Cada caja se asigna a una referencia completa de bobina** (marca + gama + color, p. ej. "SUNLU PLA Matte Black"). Motivo: daltonismo (todo en texto) y no tener que escribir el color.
- Cada referencia lleva asociada su familia de material → umbrales y secado automáticos (tabla 6.1).
- **Selección en dos pasos**: 1) familia (PLA / PETG / ASA / ASA-CF / TPU); 2) referencia dentro de la familia, paginada.
- Cada familia incluye **"Otro…"** con texto libre para la referencia, usando los umbrales de la familia (bobinas aún no dadas de alta).
- Alta de referencias nuevas: añadir una línea a `esphome/cajas/catalogo.csv`, ejecutar `generar_catalogo.py` (genera `referencias.h`, que no se edita a mano) y subir por OTA. Procedimiento en [esphome/cajas/README.md](esphome/cajas/README.md). Mientras tanto se usa "Otro…".
- Editables desde:
  1. **Nextion**: tocar recuadro → familia → referencia.
  2. **Página web del ESP32** desde el móvil (respaldo): asignar referencia a cada caja y escribir "Otro…" con el teclado del móvil.
- Probado con 31 referencias.
- Descartado: bot de Telegram. Exige consulta periódica a internet, TLS, JSON en lambdas y guardar un token; solo aportaría edición fuera de casa, innecesaria porque las bobinas se cambian delante de la balda.
- Los umbrales y el secado se definen por **marca + gama** (p. ej. "SUNLU PLA+ 2.0"), porque el secado varía según la marca. En TPU la gama incluye la dureza Shore (p. ej. "Smartfil Flex 93A").
- Al elegir material se aplican automáticamente sus umbrales y datos de secado.

---

## **7. PESO DE LAS BOBINAS**

- El ESP32 no consulta Spoolman directamente, sino `GET /api/cajas?f=txt` de la página de bobinas: ~300 B de texto, una línea por caja. El JSON de Spoolman con todas las bobinas ocupa mucho más y su formato puede cambiar al actualizarlo; así solo hay que adaptar la página.
- El descuento usa los gramos del laminador por extrusor. Contrastado con báscula, la diferencia fue de 0,03 a 0,45 g por impresión.
- Los umbrales de `COMPRAR` y `HAY RECAMBIO` están en la sección `[cajas]` de `config_pagina.ini`.
- Instalación y uso: [INSTRUCCIONES.md](spoolman/docs/INSTRUCCIONES.md).

---

## **8. POSIBLE V3**

Sin decidir:

- **Etiquetas NFC** en las bobinas, para abrir su ficha con el móvil.
- **Báscula en cada caja** (células de carga), para no depender del descuento por impresión.
