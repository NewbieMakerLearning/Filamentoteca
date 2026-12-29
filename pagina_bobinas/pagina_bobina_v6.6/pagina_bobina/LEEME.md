# **PÁGINA DE BOBINAS Y PUENTE (V6.6)**

Cómo instalar y actualizar la página de bobinas y el puente en tu servidor.

- **Página de bobinas** (puerto 7913): lista con buscador, alta de bobinas nuevas, ficha de cada una, extrusores, trabajos y avisos. Los cambios piden un PIN.
- **Puente:** lee la impresora cada 2 s y descuenta en Spoolman al terminar cada impresión. Solo para la Flashforge Creator 5 Pro en modo «Solo LAN».
- Los dos usan `config_pagina.ini` y guardan sus datos en `./data/`.

`USUARIO`, `TU_IP` y `PUERTO` son el usuario, la IP y el puerto SSH de tu servidor.

## **QUÉ SE PUEDE HACER**

Se usa desde el móvil o el PC. Los pesos y trabajos de estas capturas son de ejemplo.

| **Bobinas** | **Ficha de una bobina** | **Acciones de la ficha** |
|---|---|---|
| ![Lista de bobinas agrupada por caja, con buscador](../../img/bobinas.png) | ![Ficha con los gramos que quedan, la tara y las fechas de secado y vacío](../../img/ficha.png) | ![Botones de carga, ubicación, báscula, secado y fin de la bobina](../../img/ficha_acciones.png) |
| Todas las bobinas por caja, con lo que queda en cada una. Se busca por nombre, marca, material, caja o número. | Gramos que quedan, tara, dónde está, en qué extrusor y cuándo se secó. Cada ⓘ explica el dato. | Cargarla en un extrusor, cambiarla de caja, corregir el peso, anotar el secado o darla por acabada. Abajo, el historial, con «Deshacer» en la última acción. |

| **Nueva bobina: elegir el filamento** | **Peso y sitio** | **Revisar antes de guardar** |
|---|---|---|
| ![Lista de filamentos ya usados y botón de referencia nueva](../../img/nueva.png) | ![Peso en báscula y caja donde se guarda](../../img/nueva_bobina.png) | ![Báscula, tara y filamento calculado](../../img/nueva_resumen.png) |
| Se elige un filamento que ya has tenido o se crea uno nuevo. | El peso de la báscula y dónde la guardas. Solo salen las cajas libres. | Resta la tara y enseña el resultado. No guarda nada hasta pulsar «Dar de alta». |

| **Extrusores** | **Elegir la bobina de un extrusor** | **Gastar retales juntos** |
|---|---|---|
| ![Bobina y boquilla de cada extrusor](../../img/extrusores.png) | ![Lista con buscador para elegir la bobina cargada](../../img/elegir_bobina.png) | ![Casillas para marcar los extrusores que se relevan](../../img/retales.png) |
| Qué bobina lleva cada extrusor. Es lo que usa el puente para saber de cuál descontar. | Se toca la bobina que has cargado. «Dejar vacío» la quita. | Se marcan los extrusores que se relevan entre sí en la próxima impresión. |

| **Avisos** | **Trabajos** | **Trabajo pendiente** |
|---|---|---|
| ![Referencias que comprar y retales](../../img/avisos.png) | ![Impresiones con su estado y los gramos descontados](../../img/trabajos.png) | ![Trabajo sin descontar, con el motivo y los botones Aplicar y Descartar](../../img/trabajo_pendiente.png) |
| Qué comprar, retales por gastar, cosas que revisar, boquillas con muchas horas y bobinas acabadas. | Cada impresión con los gramos descontados. | Si algo no cuadra, no descuenta: dice el motivo y tú decides si aplicarlo o descartarlo. |

| **Corregir con la báscula** | **Boquillas** |
|---|---|
| ![Peso medido, tara y diferencia antes de guardar](../../img/bascula.png) | ![Horas y kilos de una boquilla por tipo de filamento](../../img/boquilla.png) |
| Escribes el peso de la báscula, resta la tara y enseña la diferencia antes de guardar. | Horas y kilos de cada una, aviso para revisarla y botón para ponerla a cero al cambiarla. |

| **Pantalla de las cajas** | **Cambiar una referencia** |
|---|---|
| ![Referencias con su nombre corto, humedad y secado](../../img/pantalla.png) | ![Botón, nombre corto en tres líneas y límites de humedad](../../img/pantalla_ref.png) |
| Qué sabe la Nextion de cada filamento. Una referencia nueva aparece sola, sin tocar el firmware. | Nombre corto, límites de humedad y secado. Salen propuestos; solo se cambian si no te valen. |

## **1. PRIMERA INSTALACIÓN**

Antes tienes que tener [Spoolman en marcha](../../../spoolman/docs/INSTRUCCIONES.md). Las bobinas se dan de alta en la propia página o, si tienes muchas, de una vez con los CSV de esas instrucciones. El servidor necesita Docker y Python 3.

1. **Copia la carpeta al servidor.** En Windows (PowerShell), desde la raíz del proyecto:

   ```
   scp -P PUERTO -r pagina_bobinas\pagina_bobina_v6.6\pagina_bobina USUARIO@TU_IP:~/pagina_bobina
   ```

2. **Crea la configuración**, en el servidor:

   ```
   cd ~/pagina_bobina
   cp config_pagina.ini.ejemplo config_pagina.ini
   nano config_pagina.ini
   python3 generar_pin.py
   ```

   - En `[spoolman]`, cambia `TU_IP` en las dos direcciones.
   - En `[impresora]`, pon la IP, el número de serie y el código («ID del dispositivo») que salen en la pantalla **Solo LAN** de la impresora. Ese modo tiene que estar activado.
   - En `[coste]`, pon los precios de tu factura.
   - `generar_pin.py` pide un PIN de 4 cifras y lo guarda cifrado. Al hacerlo borra los comentarios del archivo; siguen en el `.ejemplo`.

3. **Arráncala:** `docker compose up -d --build`

4. **Comprueba:**
   - `http://TU_IP:7913` muestra tus bobinas (ninguna si aún no las has dado de alta) y, al pie, «Página de bobina v6.6».
   - `docker compose logs puente --tail 20` dice «puente en marcha».
   - `http://TU_IP:7913/api/cajas` devuelve 20 cajas. Es lo que lee la pantalla.
   - `http://TU_IP:7913/api/catalogo` devuelve una línea por referencia. Son las que salen en la pantalla.

5. **Copia el token** para el vigilante: `cat data/token_api.txt` ([cómo ponerlo en marcha](../../../spoolman/docs/INSTRUCCIONES.md)).

**Sin una Creator 5 Pro:** arranca solo la página, con `docker compose up -d --build pagina-bobina`. Los pesos se corrigen desde la ficha de cada bobina, con la báscula.

> [!IMPORTANT]
> Está pensada para la red de casa. No abras su puerto a internet.

## **2. ACTUALIZAR A OTRA VERSIÓN**

En Windows, en la carpeta `spoolman`: `python instalar_pagina.py`. La primera vez pide el usuario, la IP y el puerto SSH del servidor. Hace esto:

1. Comprueba que no hay ninguna impresión en marcha.
2. Construye y prueba la versión nueva con la página funcionando.
3. Hace una copia de seguridad en el servidor.
4. La instala y comprueba que responde. Si falla, ofrece volver a la anterior.

Las versiones van en `pagina_bobinas/pagina_bobina_vX/`. No toca `config_pagina.ini` ni los datos. Solo sirve para actualizar: la primera instalación es la de la sección 1.

## **3. CONFIGURACIÓN**

| **Sección** | **Para qué** | **¿Obligatoria?** |
|---|---|---|
| `[spoolman]` | Dirección de Spoolman | Sí |
| `[seguridad]` | PIN y duración de la sesión. La rellena `generar_pin.py` | Sí |
| `[impresora]` | IP, serie y código, para el puente | Para descontar solo |
| `[puente]` | Cada cuánto lee la impresora y gramos que deben quedar como margen | No |
| `[api]` | Token del vigilante. Vacío = se crea solo | No |
| `[cajas]` | Umbrales de `COMPRAR` y `HAY RECAMBIO` | No |
| `[avisos]` | Retales y horas de boquilla | No |
| `[coste]` | Coste estimado de cada impresión: luz y desgaste | No |

Tras cambiarla: `docker compose restart`. `[coste]` se lee en cada envío y no lo necesita.

## **4. QUÉ CONVIENE SABER**

- **Tara de una bobina nueva:** si aún no has pesado un carrete vacío igual, se calcula con el peso nominal y queda como provisional, porque una bobina nueva no trae justo ese peso. Se corrige al pesar el carrete vacío en «Bobina acabada».
- **Pantalla de las cajas:** una referencia nueva sale en la Nextion en 5 minutos como máximo, con el [firmware v3](../../../esphome/cajas/README.md) o posterior. Un material que no sea PLA, PETG, ASA, ASA-CF o TPU no sale hasta rellenar sus datos en «Pantalla de las cajas», donde aparece con «FALTA». Caben unas 170 referencias.
- **Descuento:** usa los gramos del laminador por extrusor y los contrasta con el contador de la impresora. Si no cuadran, no descuenta y deja el trabajo pendiente.
- **Impresión cancelada:** con un solo extrusor descuenta la parte impresa. Si hubo relevo de bobina, queda pendiente para corregir con la báscula.
- **Retales:** en «Extrusores» se marcan los que se relevan entre sí. Tienen que ser del mismo material y, en la impresora, del mismo tipo, color y calibración.
- **Boquillas:** horas y kilos de cada una, con un recordatorio a las 400 h. Es para revisarla; no es una vida útil del fabricante.
- **Barra de lo que queda:** va sobre el peso nominal del filamento en Spoolman. Sin ese dato no hay barra.

## **5. PRUEBAS**

`python3 -m unittest discover -s tests`, con `flask` instalado.
