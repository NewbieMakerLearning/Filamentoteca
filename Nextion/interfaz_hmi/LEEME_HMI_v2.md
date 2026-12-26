# **INTERFAZ DE LA NEXTION (HMI V2)**

Cómo cargar la interfaz en la pantalla y qué contiene esta carpeta. Especificación completa: [Interfaz_Nextion.md](../../Interfaz_Nextion.md).

Solo vale para la **NX8048P070-011C-Y** (7", 800×480, capacitiva, serie Intelligent) y para el firmware v2 de [esphome/](../../esphome/cajas/README.md).

## **ARCHIVOS**

| **Archivo** | **Qué es** |
|---|---|
| [cajas_filamento_v2.tft](cajas_filamento_v2.tft) | **La interfaz, lista para cargar en la pantalla** |
| `iconos/*.png` | Iconos de estado, imágenes 0–4: `ok`, `vigilar`, `secar`, `sindatos`, `vacia` |
| `iconos/bateria/*.png` | Iconos de batería, imágenes 5–24, en orden de nombre (`b05_…` a `b24_…`) |

## **CARGAR EL .TFT EN LA PANTALLA**

**Con microSD (recomendado la primera vez):**

1. Formatea en **FAT32** una tarjeta de 32 GB o menos. Las exFAT no las lee.
2. Copia `cajas_filamento_v2.tft`. Debe ser el único `.tft` de la tarjeta.
3. Con la pantalla apagada, mete la tarjeta y enciéndela. Espera a que termine.
4. Apágala, saca la tarjeta y vuelve a encenderla.

**Por WiFi:** para actualizaciones posteriores, ver [esphome/cajas/README.md](../../esphome/cajas/README.md).

## **COMPROBAR**

- Sin el ESP32 conectado, a los 30 s aparece «SIN CONEXIÓN». Es lo correcto.
- Con el ESP32, las tarjetas se rellenan al arrancar. Tocar una abre su detalle; tocar la cabecera cambia de grupo.

## **SI QUIERES MODIFICARLA**

No hace falta para usar el proyecto. El `.tft` no se puede editar: hay que rehacer la interfaz en Nextion Editor, con los iconos de esta carpeta y la fuente que prefieras.

1. Crea un proyecto para NX8048P070-011C, horizontal, en UTF-8.
2. Genera tres fuentes de 16, 22 y 48 px ([Interfaz_Nextion.md](../../Interfaz_Nextion.md) §2) e importa los iconos en el orden de la tabla.
3. Crea las páginas y los componentes de §4, con los colores de §10.
4. Comprueba que los **ids** coinciden con las tablas de §10. El firmware reconoce los toques por el id: si alguno cambia, corrígelo en `esphome/cajas/cajas.h` (sección «Ids Nextion») y, el de la cabecera, en `id_mgrp` de `esphome/cajas-filamento.yaml`.
5. Pruébala en el simulador y genera el `.tft` con *File → TFT file output*.
