# **FIRMWARE DEL RECEPTOR (ESP32-S3 + ESPHOME)**

Cómo dar de alta tus bobinas, instalar el firmware y mantenerlo. Diseño: [Diseno_sistema.md](../../Diseno_sistema.md). Pantalla: [Interfaz_Nextion.md](../../Interfaz_Nextion.md).

**Versión v2.2:** 20 cajas (F1–F20) en dos grupos. Probada con ESPHome 2026.12.1.

## **ARCHIVOS**

| **Archivo** | **Qué es** | **¿Se edita?** |
|---|---|---|
| [../cajas-filamento.yaml](../cajas-filamento.yaml) | Configuración principal: placa, WiFi, BLE, Nextion y web | Sí: `TU_IP` y los ajustes de `substitutions` |
| `../secrets.yaml` | WiFi, contraseñas y MAC de los sensores. Plantilla: [secrets.yaml.ejemplo](../secrets.yaml.ejemplo) | Sí. **No lo publiques** |
| [catalogo.csv](catalogo.csv) | Tus bobinas | **Sí** |
| [materiales.h](materiales.h) | Umbrales de humedad y secado de cada marca y gama | Solo si la tuya no está |
| `generar_catalogo.py` | Convierte `catalogo.csv` en los dos archivos siguientes | No, se ejecuta |
| `referencias.h`, `catalogo_opciones.yaml` | Generados | **No**: se sobrescriben |
| `caja.yaml` | Plantilla de una caja; se usa 20 veces | No |
| `cajas.h` | Lógica: estados, pantalla, navegación y gramos | No, salvo cambios de diseño |
| `pruebas_host/` | Prueba de `cajas.h` en el PC, sin ESP32 | No |

---

## **1. PON TUS BOBINAS**

El repositorio trae **seis bobinas de ejemplo**, una o dos por familia. Bórralas y pon las tuyas.

### **1.1 EDITA `catalogo.csv`**

Una línea por referencia (marca, gama y color), aunque tengas varias bobinas iguales. Separador `;`, codificación UTF-8. Deja la línea de cabecera:

```
id;familia;material;corto;completo
1;PLA;SUNLU_PLA_MATTE;SUNLU PLA Matte|Black;SUNLU PLA Matte Black
```

| **Columna** | **Qué poner** |
|---|---|
| `id` | Un número único. **No lo cambies ni lo reutilices nunca**, aunque gastes la bobina. Si usas Spoolman, es el mismo `id_catalogo` de `filamentos.csv` |
| `familia` | `PLA`, `PETG`, `ASA`, `ASA-CF` o `TPU` |
| `material` | Clave de `materiales.h`, sin el `MAT_` del principio. Decide los umbrales y el secado |
| `corto` | Nombre en la tarjeta. `\|` salta de línea: 3 líneas como máximo, de unos 15 caracteres |
| `completo` | Nombre en el detalle y en la web. Sin el carácter `·` |

### **1.2 SI TU MARCA NO ESTÁ EN `materiales.h`**

Están las marcas y gamas de [Diseno_sistema.md](../../Diseno_sistema.md) §6.1. Para añadir otra hay que tocar **dos sitios, en la misma posición**:

1. En `enum MaterialId`, una línea nueva encima del comentario `// Genéricos por familia`. Solo mayúsculas, números y `_`:

   ```
   MAT_MIMARCA_PLA,
   ```

2. En la tabla `MATERIALES`, su fila justo encima de la de `GEN_PLA`:

   ```
   {30, 40, 50, 6, true},   // MIMARCA_PLA
   ```

   Los valores son: humedad máxima para OK, humedad a partir de la que hay que secar, °C de secado, horas de secado (0 = sin dato) y si el dato está confirmado. Usa los de tu fabricante; si no los da, parte de los de la misma familia.

> [!IMPORTANT]
> Si el orden no coincide en los dos sitios, cada material usa los umbrales de otro y **no sale ningún error**. Compruébalo en la pantalla: el detalle de cada caja muestra sus umbrales y su secado.

Una **familia** nueva (nailon, PC…) no se añade solo con esto: los cinco botones de familia están fijos en la interfaz y en `cajas.h`.

### **1.3 GENERA LOS ARCHIVOS**

Con Python 3 instalado, en esta carpeta:

```
python generar_catalogo.py
```

Debe decir `OK` y el número de referencias. Si hay un error, dice la fila y no genera nada.

---

## **2. RELLENA LA CONFIGURACIÓN**

1. Copia `secrets.yaml.ejemplo` como `secrets.yaml` y rellénalo.
   - Pon en `mac_f1`…`mac_f20` la MAC de cada sensor ([cómo obtenerla](../../Actualizar_Firmware_sensores.md)).
   - **Si tienes menos de 20 cajas**, deja las que sobran como `00:00:00:00:00:xx`: salen «Sin sensor» y no avisan.
2. En `cajas-filamento.yaml`:
   - Cambia `TU_IP` por la IP de tu servidor en `url_cajas` y `url_tft`. Si no vas a usar la parte de peso, déjalo como está: la humedad funciona igual y los gramos salen como `-- g`.
   - Con 10 cajas o menos, pon `rotacion_s: "0"` para que la pantalla no cambie de grupo.
   - `timezone`, si no estás en la España peninsular.

## **3. INSTALA EL FIRMWARE**

Con el panel de ESPHome ([instalación](https://esphome.io/guides/installing_esphome)):

1. Copia en su carpeta de configuración `cajas-filamento.yaml`, `secrets.yaml` y la carpeta `cajas/` entera, sin `pruebas_host/`.
2. **Primera vez, por USB:** *Install → Manual download*, y graba el archivo con [web.esphome.io](https://web.esphome.io) desde Chrome o Edge.
3. **Después, por WiFi:** *Install → Wirelessly*.

Comprobaciones:

- En la web del ESP32 (`http://cajas-filamento.local`, con el usuario y la contraseña de `secrets.yaml`) aparecen las humedades al cabo de unos minutos.
- Sin la Nextion conectada, el registro repite `[nextion] Not connected`: es normal.
- El visor de registros del panel puede dar HTTP 401. Míralos en la web del ESP32.

## **4. ASIGNA UNA BOBINA A CADA CAJA**

En la pantalla: toca la caja → **Cambiar** → familia → referencia. También desde la web del ESP32. La asignación se conserva sin corriente.

Si la bobina aún no está en el catálogo, elige **Otro…** y escribe el nombre: usa los umbrales de la familia.

---

## **AÑADIR UNA BOBINA MÁS ADELANTE**

1. Añade su línea **al final** de `catalogo.csv` con un **id nuevo**. No borres ni reordenes las demás. Si das de alta la referencia en la página de bobinas, te da la línea ya escrita.
2. `python generar_catalogo.py` → `OK`.
3. Copia la carpeta al panel e instala por WiFi.
4. Comprueba en la pantalla que el nombre corto se corta bien y revisa las cajas que estén en «Otro»: el ESP32 guarda la posición de la opción y pueden haber cambiado.

Si usas Spoolman, dala de alta también allí con el mismo id: [INSTRUCCIONES.md](../../spoolman/docs/INSTRUCCIONES.md) §1.5.

## **SUBIR LA INTERFAZ (.TFT) POR WIFI**

La primera vez es más sencillo con microSD ([LEEME_HMI_v2.md](../../Nextion/interfaz_hmi/LEEME_HMI_v2.md)). Para actualizarla:

1. Copia [cajas_filamento_v2.tft](../../Nextion/interfaz_hmi/cajas_filamento_v2.tft) al servidor como `~/tft/cajas_filamento.tft`.
2. En el servidor: `docker run --rm --name tft -p 8088:80 -v ~/tft:/usr/share/nginx/html:ro nginx:alpine` y déjalo abierto. **No uses `python3 -m http.server`**: no admite peticiones por rangos y deja la interfaz corrupta.
3. Comprueba desde otra consola: `curl -sI -H "Range: bytes=0-99" http://TU_IP:8088/cajas_filamento.tft | head -1` debe decir `206 Partial Content`.
4. En la web del ESP32, pulsa **«Subir HMI a la Nextion»** una sola vez. Tarda unos 2 min por MB y la web no responde mientras tanto.
5. Para el servidor con Ctrl+C.

**Si la Nextion muestra «Data error»** o se queda a medias, cárgalo con microSD.

## **SI MODIFICAS LA INTERFAZ**

Los ids de los componentes están en `cajas.h` (sección «Ids Nextion») y en [Interfaz_Nextion.md](../../Interfaz_Nextion.md) §10. Si borras y recreas un componente táctil, cambia su id: actualiza los dos sitios.
