# **FILAMENTOTECA**

Inventario, conservación en seco y gestión de filamentos de impresión 3D: cajas de cereales con sílice, ESP32-S3, pantalla Nextion y Spoolman.

**Este documento es la entrada al proyecto: qué hace, qué necesitas y en qué orden montarlo.**

![Pantalla con las cajas F1–F10](img/foto_nextion_v2_F1-F10.jpg)

## **QUÉ HACE**

- Guarda cada bobina seca en su caja, lista para imprimir desde ella, sin bolsas al vacío.
- Muestra en una pantalla la humedad de 20 cajas (F1–F20) y avisa con texto e icono cuando toca secar, con la temperatura y las horas de cada material.
- Lleva los gramos que quedan en cada bobina, los descuenta solo al terminar cada impresión y avisa de lo que hay que comprar.

![Arquitectura del sistema](img/arquitectura.svg)

El sistema tiene dos partes. **Puedes montar solo la primera.**

| **Parte** | **Qué da** | **Qué necesita** |
|---|---|---|
| **1. Humedad** | Cajas, sensores y pantalla | Una impresora 3D y los componentes de la tabla siguiente. No depende de ningún servidor |
| **2. Peso** (opcional) | Gramos, `COMPRAR` y `HAY RECAMBIO`, y descuento automático | Un servidor con Docker encendido siempre, un PC con Windows y una **Flashforge Creator 5 Pro** con Flash Studio |

> [!IMPORTANT]
> El descuento automático solo se ha probado con la Creator 5 Pro: usa su API local. Con otra impresora sirven Spoolman, la página de bobinas y los gramos en la pantalla, pero los pesos se corrigen a mano con la báscula.

La **página de bobinas** de la parte 2, con datos de ejemplo (todas las pantallas, en su [LEEME](pagina_bobinas/pagina_bobina_v6.6/pagina_bobina/LEEME.md)):

| **Bobinas** | **Extrusores** | **Avisos** |
|---|---|---|
| ![Lista de bobinas por caja](pagina_bobinas/img/bobinas.png) | ![Bobina de cada extrusor](pagina_bobinas/img/extrusores.png) | ![Qué comprar y retales](pagina_bobinas/img/avisos.png) |

---

## **QUÉ NECESITAS**

**Por cada caja:**

| **Componente** | **Cantidad** | **Notas** |
|---|---|---|
| [Contenedor de cereales de 4 L](https://www.amazon.es/dp/B0G28HD4F5) | 1 | PP, tapa hermética. La bandeja está hecha a medida de este modelo: compara las [medidas](impresion_3d/contenedor_silice/README.md) si compras otro |
| Bandeja interior impresa | 1 | [Contenedor de sílice V4](impresion_3d/contenedor_silice/README.md) |
| Rodamiento 608 | 4 | Dos por rodillo |
| Imán 6×2 mm | 4 | Cierre de la tapa de la sílice |
| Sílice en bolas de 2–3 mm | ≈ 73 g | Estimación |
| Xiaomi LYWSD03MMC | 1 | Con [firmware pvvx](Actualizar_Firmware_sensores.md) |
| Racor PC4-M10 con tuerca y arandela de goma | 1 | Salida del filamento. [Tapón impreso](impresion_3d/racor/README.md) para cuando no hay tubo |
| Tubo PTFE 4×2 mm | — | Del racor a la impresora |

**Una vez:**

| **Componente** | **Notas** |
|---|---|
| ESP32-S3-DevKitC-1 (N16R8) o compatible | Las medidas de la cuna son las de la [placa usada](Diseno_sistema.md) (§3.1) |
| Nextion NX8048P070-011C-Y | 7", capacitiva. La interfaz solo vale para este modelo |
| Fuente de 5 V y ≥ 2 A, cable USB-A → 2 × USB-C y un USB-C hembra | Conexionado en [Diseno_sistema.md](Diseno_sistema.md) §3.4 |
| Soporte impreso y tornillería | Opcional, para perfil 3030: [soporte de la Nextion](impresion_3d/soporte_nextion/README.md) |

---

## **POR DÓNDE EMPEZAR**

**Parte 1: humedad**

1. **Imprime y monta una caja** antes que las demás, para comprobar que tu contenedor coincide: [contenedor de sílice V4](impresion_3d/contenedor_silice/README.md) y [racor](impresion_3d/racor/README.md).
2. **Flashea los sensores** y apunta la MAC de cada uno: [Actualizar_Firmware_sensores.md](Actualizar_Firmware_sensores.md).
3. **Compila el firmware** e instálalo en el ESP32. Si no vas a usar la página de bobinas, pon antes las tuyas en su catálogo: [esphome/cajas/README.md](esphome/cajas/README.md).
4. **Carga la interfaz en la Nextion:** [LEEME_HMI_v2.md](Nextion/interfaz_hmi/LEEME_HMI_v2.md).
5. **Conecta** el ESP32 y la Nextion ([Diseno_sistema.md](Diseno_sistema.md) §3) y asigna una bobina a cada caja tocándola en la pantalla (si vas a usar la página de bobinas, después del paso 7).

**Parte 2: peso (opcional)**

6. **Instala Spoolman** en el servidor y **da de alta tus bobinas** con la báscula: [INSTRUCCIONES.md](spoolman/docs/INSTRUCCIONES.md).
7. **Instala la página de bobinas y el puente:** [LEEME de la página](pagina_bobinas/pagina_bobina_v6.6/pagina_bobina/LEEME.md).
8. **Pon en marcha el vigilante** en el PC: [INSTRUCCIONES.md](spoolman/docs/INSTRUCCIONES.md) §2.
9. Programa la **copia de seguridad**: [backup_v1](spoolman/backup_v1/LEEME.md).

## **CONFIGURACIÓN: QUÉ TIENES QUE RELLENAR**

En los archivos, `TU_IP` es la IP de tu servidor e `IP_IMPRESORA`, la de tu impresora. Resérvalas en el router para que no cambien. Copia cada plantilla sin la terminación `.ejemplo` y rellénala:

| **Archivo** | **Contenido** | **Plantilla** |
|---|---|---|
| `esphome/secrets.yaml` | WiFi, contraseñas y MAC de los sensores | [secrets.yaml.ejemplo](esphome/secrets.yaml.ejemplo) |
| `esphome/cajas-filamento.yaml` | `TU_IP` en `url_cajas` y `url_tft` | Se edita directamente |
| `esphome/cajas/catalogo.csv` | Tus bobinas, para la pantalla. **Solo si no usas la página de bobinas** | Se edita directamente: trae seis de ejemplo |
| `spoolman/filamentos.csv`, `taras.csv` y `pesaje.csv` | Tus bobinas, para Spoolman | El `.csv.ejemplo` de cada uno |
| `spoolman/alta_filamentos.py` y `alta_bobinas.py` | `TU_IP` al principio del script | Se editan directamente |
| `spoolman/config.ini` | Dirección de la página y token, para el vigilante | [config.ini.ejemplo](spoolman/config.ini.ejemplo) |
| `config_pagina.ini` (en la carpeta de la página) | Spoolman, impresora, márgenes y coste | [config_pagina.ini.ejemplo](pagina_bobinas/pagina_bobina_v6.6/pagina_bobina/config_pagina.ini.ejemplo) |

---

## **PIEZAS (VISTAS EXPLOSIONADAS)**

**Bandeja interior V4** ([contenedor de sílice V4](impresion_3d/contenedor_silice/README.md)):

![Vista explosionada de la bandeja V4](impresion_3d/contenedor_silice/img/despiece_bandeja_v4.png)

**Racor en la tapita** ([racor](impresion_3d/racor/README.md)):

![Vista explosionada del racor](impresion_3d/racor/img/refuerzo_racor_pc4_v2_despiece.png)

**Soporte de la Nextion** ([soporte de la Nextion](impresion_3d/soporte_nextion/README.md)):

![Vista explosionada del soporte de la Nextion](impresion_3d/soporte_nextion/img/soporte_nextion_despiece_v1.png)

## **MAPA DE DOCUMENTOS**

| **Documento** | **Qué contiene** |
|---|---|
| [Diseno_sistema.md](Diseno_sistema.md) | Arquitectura, conexionado, umbrales de humedad y motivo de cada decisión |
| [Interfaz_Nextion.md](Interfaz_Nextion.md) | Especificación de la pantalla: páginas, estados, protocolo e ids. Solo hace falta para modificarla |
| [Actualizar_Firmware_sensores.md](Actualizar_Firmware_sensores.md) | Flasheo y configuración de los sensores |
| [esphome/cajas/README.md](esphome/cajas/README.md) | Firmware del ESP32: instalación, alta de bobinas y materiales |
| [LEEME_HMI_v2.md](Nextion/interfaz_hmi/LEEME_HMI_v2.md) | Interfaz de la Nextion |
| [INSTRUCCIONES.md](spoolman/docs/INSTRUCCIONES.md) · [glosario.md](spoolman/docs/glosario.md) | Spoolman: instalación, alta de bobinas y uso diario · significado de cada campo |
| [LEEME de la página](pagina_bobinas/pagina_bobina_v6.6/pagina_bobina/LEEME.md) | Página de bobinas y puente: instalación y actualización |
| [backup_v1](spoolman/backup_v1/LEEME.md) | Copia de seguridad diaria y restauración |

---

## **LICENCIA**

- **Código y documentación:** [MIT](LICENSE).
- **Piezas 3D** (`impresion_3d/`: STL, STEP, 3MF e imágenes): [CC BY 4.0](impresion_3d/LICENSE). Puedes usarlas, modificarlas y venderlas citando al autor (NewbieMakerLearning).
- **De terceros:** `cajas_filamento_v2.tft` y `cajas_filamento_v2.HMI` llevan incrustada la fuente Bahnschrift, de Microsoft, que no queda cubierta por la licencia de este proyecto. La fuente Oswald de la página lleva su propia licencia (`static/oswald-LICENSE.txt`). Las marcas y los programas citados son de sus dueños.
