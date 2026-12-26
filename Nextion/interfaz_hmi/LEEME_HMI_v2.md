# **INTERFAZ DE LA NEXTION (HMI V2)**

Cómo cargar la interfaz en la pantalla y qué contiene esta carpeta. Especificación completa: [Interfaz_Nextion.md](../../Interfaz_Nextion.md).

Solo vale para la **NX8048P070-011C-Y** (7", 800×480, capacitiva, serie Intelligent) y para el firmware v2 de [esphome/](../../esphome/cajas/README.md).

## **ARCHIVOS**

| **Archivo** | **Qué es** |
|---|---|
| [cajas_filamento_v2.tft](cajas_filamento_v2.tft) | **La interfaz, lista para cargar en la pantalla** |
| [cajas_filamento_v2.HMI](cajas_filamento_v2.HMI) | El proyecto de Nextion Editor, solo para modificar la interfaz |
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

No hace falta para usar el proyecto. Para cambiar textos, colores o la distribución, edita [cajas_filamento_v2.HMI](cajas_filamento_v2.HMI): ya lleva las páginas, los iconos y las fuentes.

1. Instala [Nextion Editor](https://nextion.tech/nextion-editor/) (solo Windows) y abre una **copia** del `.HMI`.
2. Haz los cambios. Qué es cada componente y qué escribe el firmware en él: [Interfaz_Nextion.md](../../Interfaz_Nextion.md) §4 y §10.
3. Pruébala en el simulador (*Debug*).
4. Genera el `.tft` con *File → TFT file output* y cárgalo como se explica arriba.

> [!IMPORTANT]
> **No cambies los nombres, los ids ni el orden de capas de los componentes.** El firmware escribe por nombre y reconoce los toques por id, y en Nextion el id depende del orden de capas: borrar un componente o usar *Bring to top* / *Send to back* puede cambiar los demás.
>
> Si cambia algún id, corrígelo en `esphome/cajas/cajas.h` (sección «Ids Nextion») y, el de la cabecera, en `id_mgrp` de `esphome/cajas-filamento.yaml`.

**Fuentes:** el `.HMI` y el `.tft` llevan Bahnschrift, de Microsoft, que no queda cubierta por la licencia de este proyecto. Para cambiarla, genera otra de 16, 22 y 48 px con *Tools → Font Generator*, en utf-8, y comprueba que los textos caben.
