# **CONTROL DE PESO: INSTALAR SPOOLMAN, DAR DE ALTA BOBINAS Y USO DIARIO**

Cómo instalar Spoolman, dar de alta tus bobinas con la báscula y usar el sistema a diario. Qué significa cada campo: [glosario.md](glosario.md).

## **CÓMO FUNCIONA**

1. En la página de bobinas eliges qué bobina hay en cada extrusor.
2. Envías la impresión desde Flash Studio. El **vigilante** (PC) detecta el `.3mf`, lo manda al servidor y avisa si no hay filamento suficiente.
3. El **puente** (servidor) sigue la impresión por la API local de la impresora y, al terminar, descuenta en **Spoolman** los gramos del laminador. El PC puede estar apagado.
4. Si algo no cuadra, no descuenta: queda pendiente en `/trabajos` para revisarlo.

---

## **0. INSTALAR SPOOLMAN (UNA SOLA VEZ)**

En el servidor, con Docker instalado:

```
mkdir -p ~/spoolman/data && cd ~/spoolman
sudo chown 1000:1000 data
nano docker-compose.yml
```

Contenido de `docker-compose.yml`:

```yaml
services:
  spoolman:
    image: ghcr.io/donkie/spoolman:0.27.1
    restart: unless-stopped
    volumes:
      - type: bind
        source: ./data
        target: /home/app/.local/share/spoolman
    ports:
      - "7912:8000"
    environment:
      - TZ=Europe/Madrid
```

Arráncalo con `docker compose up -d` y abre `http://TU_IP:7912`. La versión está fijada a propósito: es la probada, y con `latest` una actualización puede migrar la base de datos sin avisar. Más opciones: [documentación de Spoolman](https://github.com/Donkie/Spoolman/wiki/Installation).

Usa la carpeta `~/spoolman`: la copia de seguridad y el instalador de la página cuentan con ella.

> [!IMPORTANT]
> Spoolman no tiene contraseña. No abras su puerto a internet.

En el PC, en la carpeta `spoolman`:

1. Instala Python 3, si no lo tienes.
2. Cambia `TU_IP` por la IP de tu servidor al principio de `alta_filamentos.py` y de `alta_bobinas.py`.
3. Copia `filamentos.csv.ejemplo`, `taras.csv.ejemplo` y `pesaje.csv.ejemplo` sin la terminación `.ejemplo`. **Borra las filas de ejemplo**, dejando la cabecera, y pon las tuyas.

---

## **1. DAR DE ALTA TUS BOBINAS (CARGA INICIAL)**

Esta sección da de alta muchas bobinas de una vez con tres archivos CSV. **Si tienes pocas, sáltatela:** instala la página de bobinas y dalas de alta allí, una a una (1.5).

Son tres archivos, en este orden: qué filamentos tienes (`filamentos.csv`), cuánto pesa cada carrete vacío (`taras.csv`) y cuánto pesa cada bobina (`pesaje.csv`). Se separan con `;`; ábrelos con LibreOffice o con un editor de texto y guárdalos en CSV.

### **1.0 REFERENCIAS (`filamentos.csv`)**

Una fila por referencia (marca, gama y color), aunque tengas varias bobinas iguales.

| **Columna** | **Qué poner** |
|---|---|
| `id_catalogo` | Un número único que no se reutiliza nunca. La pantalla lo usa para saber qué referencia hay en cada caja |
| `nombre` | Marca, gama y color. Tus perfiles de Flash Studio tienen que **empezar por este nombre** |
| `fabricante`, `material` | Texto. El material, como en la impresora: `PLA`, `PETG`, `ASA`… |
| `densidad` | En g/cm³, de la ficha del fabricante |
| `peso_nominal_g` | Filamento de una bobina nueva: normalmente 1000 |
| `grupo_tara` | Un nombre para las referencias que comparten el mismo carrete, p. ej. `SUNLU_PLA`. Sin espacios |

### **1.1 TARAS (`taras.csv`)**

Una fila por cada `grupo_tara` de `filamentos.csv`, escrito igual. `peso_nominal_g` es el filamento que trae una bobina nueva. Las columnas `filamentos_del_grupo` y `notas` son para ti.

| **Qué tienes del grupo** | **`metodo`** | **`peso_medido_g`** |
|---|---|---|
| Una bobina vacía | `vacia` | Lo que marca la báscula con la bobina vacía |
| Una bobina nueva sin abrir (sin caja, bolsa ni desecante) | `nueva` | Lo que marca la báscula con la bobina nueva |
| Nada, pero otro grupo usa la misma bobina | `provisional` | La tara de ese otro grupo |
| Nada | (en blanco) | (en blanco): sus bobinas quedan pendientes |

- Decimales con coma o con punto.
- No uses como provisional la tara de otra marca: las bobinas suelen ser distintas.

### **1.2 BOBINAS (`pesaje.csv`)**

Una fila por bobina física, también si tienes varias de la misma referencia.

- `n`: un número por bobina, sin repetir ni reutilizar. Apúntalo en ella para no confundirla con otra igual.
- `id_catalogo`, `filamento`, `grupo_tara`: los mismos que en `filamentos.csv`.
- `peso_bruto_g`: lo que marca la báscula con la bobina y su filamento, sin bolsa ni desecante. La tara la resta el script.
- `ubicacion`: `Caja F1` … `Caja F20` (vale escribir solo `F3`) o `Bolsa`. En cada caja cabe una sola bobina. **Solo se usa al dar de alta la bobina**: si después la mueves, no toques este archivo (ver «Uso diario»).
- Cuando esté dada de alta, no cambies su `n`.

Comprobaciones antes de `--aplicar`:
- La caja de cada bobina nueva está libre en Spoolman (el script lo comprueba y da error si está ocupada).
- Una bobina nueva sale con un neto cercano a su nominal (1000 g o 750 g).
- Una bobina empezada sale con un neto razonable para lo que se ve en ella.

### **1.3 DAR DE ALTA EN SPOOLMAN**

En una terminal (PowerShell), dentro de la carpeta `spoolman`:

```
python alta_filamentos.py
python alta_bobinas.py
```

- `python`: ejecuta el script con Python.
- `alta_filamentos.py` / `alta_bobinas.py`: el script. Sin nada más, va en **modo prueba**: calcula y enseña lo que haría, sin escribir nada.

Si la salida es correcta, repite añadiendo `--aplicar`:

```
python alta_filamentos.py --aplicar
python alta_bobinas.py --aplicar
```

- `--aplicar`: escribe en Spoolman. `alta_bobinas.py` crea además `etiquetas_nfc.csv`, una lista con la dirección de cada bobina en la página. No hace falta para nada más.

Los dos scripts se pueden repetir: no duplican nada y **no tocan lo que ya está en Spoolman**; solo dicen en qué difiere de los CSV (`NO SE TOCA`). Si durante la carga inicial corriges un CSV y quieres llevar el cambio a Spoolman, añade `--actualizar`:

```
python alta_bobinas.py --actualizar
python alta_bobinas.py --aplicar --actualizar
```

No lo uses después: volvería a poner las taras de los CSV sobre las medidas con «Bobina acabada».

### **1.4 CÓMO LEER LA SALIDA**

| **Sección** | **Qué significa** | **Qué hacer** |
|---|---|---|
| `Taras` | La tara calculada de cada grupo | Comprobar que son razonables |
| `Pendientes` | Bobinas a las que les falta peso, tara de su grupo o, si son nuevas, ubicación | Nada urgente: se darán de alta cuando estén completas |
| `[NO SE TOCA]` | Ya está en Spoolman con otros datos: manda Spoolman | Nada, salvo que estés corrigiendo la carga inicial (`--actualizar`, 1.3) |
| `Avisos` | Algo raro, pero no bloquea (tara fuera de 100–350 g, neto mayor que el nominal) | Revisar el peso o el método |
| `ERRORES` | No se escribe **nada** (caja ya ocupada, neto negativo, ubicación no válida…) | Corregir el CSV y repetir |
| `[AVISO] ya tiene X g consumidos` | Bobina que ya se ha usado: el script no cambia su peso inicial | Corregir con la báscula desde la página de la bobina |

### **1.5 AÑADIR UNA BOBINA EN LA PÁGINA**

Se hace en la [página de bobinas](../../pagina_bobinas/pagina_bobina_v6.6/pagina_bobina/LEEME.md), desde el PC o el móvil. No se toca ningún CSV.

1. Pesa la bobina sin caja, bolsa ni desecante.
2. «Bobinas» → **«Nueva bobina»** (pide el PIN).
3. Elige la referencia en la lista. Salen todas las de Spoolman, también las que ya no tienen bobinas. Si no está, pulsa **«No está: referencia nueva»** y rellena marca, gama, color, material y peso nominal.
   - **Carrete:** elige uno de los que ya tienes solo si el carrete vacío es el mismo (misma marca y modelo). Si no, «Carrete nuevo».
   - **Nombre:** si lo dejas vacío es marca + gama + color. El perfil de Flash Studio tiene que empezar por ese nombre: **no pongas en él el diámetro de la boquilla**, que va solo en el perfil.
4. Escribe el peso y elige dónde la guardas. Si el carrete no tiene tara medida, marca «Está sin empezar»: la tara se calcula con esa bobina y queda como provisional hasta que peses el carrete vacío.
5. «Revisar», comprueba las cifras y «Dar de alta». Si falla la conexión, pulsa otra vez: no se duplica.

Una bobina empezada de un carrete sin ninguna tara no se puede dar de alta: no se sabe cuánto filamento queda.

Si la referencia es nueva, sale sola en la pantalla en 5 minutos como máximo (página v6.6 y firmware v3). Su nombre corto, humedad y secado se cambian en «Bobinas» → «Pantalla de las cajas». Si el material no es PLA, PETG, ASA, ASA-CF o TPU, no sale hasta rellenarlos ahí.

> [!IMPORTANT]
> Da de alta cada bobina en un solo sitio. Si la das de alta en la página y después rellenas su fila en `pesaje.csv`, `alta_bobinas.py` la crearía otra vez.

---

## **2. USO DIARIO**

### **PONER EN MARCHA EL VIGILANTE (UNA SOLA VEZ)**

Después de instalar la [página de bobinas](../../pagina_bobinas/pagina_bobina_v6.6/pagina_bobina/LEEME.md):

1. Copia `config.ini.ejemplo` como `config.ini`. Pon `TU_IP` y el token, que está en `~/pagina_bobina/data/token_api.txt` del servidor.
2. `python vigilante.py --prueba` abre un aviso de ejemplo.
3. `python vigilante.py` lo deja en marcha. Para que arranque solo, pulsa Win+R, escribe `shell:startup` y crea ahí un acceso directo a `pythonw.exe` seguido de la ruta de `vigilante.py`.

### **AL IMPRIMIR**

1. **Registra la bobina:** en la página de bobinas, «Extrusores» → elige la bobina de cada uno. Es obligatorio: la impresora no sabe qué bobina lleva, y sin ese registro no se descuenta.
2. Envía la impresión. El aviso del vigilante dice si hay suficiente en cada extrusor.
3. Al terminar se descuenta solo. Si queda algo pendiente, está en «Trabajos».

### **AL CAMBIAR UNA BOBINA DE SITIO**

| **Movimiento** | **Qué hacer** |
|---|---|
| Sale a imprimir o al secador y vuelve a su sitio | Nada |
| Bolsa → caja, o de una caja a otra | Cambiar la ubicación en la página (o en Spoolman, escrita igual: `Caja F3`) y elegir la referencia en la pantalla |
| Caja → bolsa | Cambiar la ubicación a `Bolsa` y marcar la caja como vacía en la pantalla |

`pesaje.csv` no se toca: solo cuenta en el alta.

### **REGLAS QUE EL SISTEMA DA POR HECHAS**

- Solo una bobina empezada por referencia a la vez.
- Si una impresión necesita más de lo que queda, carga la bobina nueva de esa referencia en otro extrusor como reserva.
- **Retales de referencias distintas**: carga cada uno en un extrusor y regístralo; pon en la impresora el mismo tipo, color y calibración en todos; en «Extrusores» marca los que se relevan; lamina con uno solo. Al terminar, pesa el carrete de cada bobina agotada y pulsa «Bobina acabada».
- **Atasco o pausa**: al reanudar sigue siendo el mismo trabajo; no hay que hacer nada.
- **Cambio de boquilla**: «Extrusores» → «Boquilla» del extrusor → «Boquilla cambiada». Pone sus horas a cero y guarda lo que duró; se puede deshacer.
- Cada perfil nuevo de Flash Studio debe **empezar por el nombre del filamento en Spoolman** (p. ej. "SUNLU PLA Matte Black - 0,4 mm").

---

### **ACTUALIZAR LA PÁGINA**

`python instalar_pagina.py`, en la carpeta `spoolman`. Pasos en el [LEEME de la página](../../pagina_bobinas/pagina_bobina_v6.6/pagina_bobina/LEEME.md).

---

## **3. SI ALGO FALLA**

| **Mensaje** | **Causa probable** | **Solución** |
|---|---|---|
| `No se puede conectar con Spoolman` | Servidor apagado, contenedor parado o el PC no está en la red de casa | Encender el servidor; en él: `cd ~/spoolman` y `docker compose up -d` |
| `id_catalogo X no existe en Spoolman` | El filamento no está en Spoolman | Ejecutar `python alta_filamentos.py --aplicar` |
| `grupo_tara no coincide con Spoolman` | Se cambió el grupo en un CSV y no en el otro | Dejar el mismo grupo en `filamentos.csv` y `pesaje.csv` y repetir `alta_filamentos.py --aplicar --actualizar` |
