# **GLOSARIO: CONTROL DE PESO DE FILAMENTOS**

Este documento explica qué significa cada campo, cómo se llama en los CSV y en Spoolman, y quién lo escribe.
Todos los pesos en gramos (g). "Neto" = solo filamento; "bruto" = filamento + bobina.

## **CONCEPTOS**

| **Término** | **Significado** |
|---|---|
| Referencia | Marca + gama + color, p. ej. "SUNLU PLA Matte Black". En Spoolman es un **filamento**. |
| Bobina | Una bobina física concreta. Puede haber varias de la misma referencia. En Spoolman, **spool**. |
| Tara | Peso de la bobina vacía (plástico o cartón, sin filamento). |
| Grupo de tara | Marca + gama que comparten la misma bobina vacía. |
| Bobina empezada | La que se está gastando. Solo hay una por referencia a la vez. |

## **FILAMENTO (REFERENCIA)**

| **CSV / código** | **Spoolman (API)** | **Unidad** | **Significado** | **Quién lo escribe** |
|---|---|---|---|---|
| `id_catalogo` | extra `id_catalogo` | — | Número fijo de la referencia. El mismo que usa la pantalla de las cajas (ESP32). No se reutiliza nunca. | La página al crear una referencia; `alta_filamentos.py` en la carga inicial |
| `grupo_tara` | extra `grupo_tara` | — | Grupo de tara al que pertenece. | La página; `alta_filamentos.py` en la carga inicial |
| `umbral_compra` | extra `umbral_compra` | g | Si el total de **todas** las bobinas de esta referencia baja de este valor, la caja muestra `COMPRAR`. | `alta_filamentos.py` pone 150 si falta; tú lo cambias en Spoolman (el script no lo pisa). |
| — | extra `pantalla_familia`, `pantalla_corto` | — | Botón de la Nextion en el que sale y nombre corto (`\|` = salto de línea). Vacíos: los propone la página. | La página, «Pantalla de las cajas» |
| — | extra `hr_ok`, `hr_secar` | % | Humedad: OK por debajo del primero, SECAR por encima del segundo. | La página |
| — | extra `secado_c`, `secado_h`, `secado_confirmado` | °C, h | Secado (0 h = sin dato) y si está confirmado con el fabricante. | La página |
| `peso_nominal_g` | `weight` | g | Filamento que trae una bobina nueva (1000; 750 en Innovatefil ASA-CF y Smartfil TPU). | `alta_filamentos.py` |
| `densidad` | `density` | g/cm³ | Para pasar metros a gramos. | `alta_filamentos.py` |

## **TARA (`taras.csv`)**

| **Columna** | **Significado** |
|---|---|
| `metodo` | Cómo se obtiene la tara (ver abajo). |
| `peso_medido_g` | Lo que marca la báscula según el método. |

| **Método** | **Qué pesas** | **Tara** |
|---|---|---|
| `vacia` | Una bobina vacía del grupo. | = `peso_medido_g` |
| `nueva` | Una bobina nueva sin empezar, sin caja, bolsa ni desecante. | = `peso_medido_g` − `peso_nominal_g` |
| `provisional` | Nada: escribes una tara estimada (de un grupo parecido). | = `peso_medido_g`. Se corrige cuando se vacíe una bobina. |

Aviso si una tara sale fuera de 100–350 g: suele ser un error de tecleo o de método.

## **BOBINA (`pesaje.csv` Y SPOOLMAN)**

| **CSV / código** | **Spoolman (API)** | **Unidad** | **Significado** | **Quién lo escribe** |
|---|---|---|---|---|
| `n` | extra `n_pesaje` | — | Número de fila en `pesaje.csv`. Permite repetir el alta sin duplicar. Las bobinas dadas de alta en la página no lo tienen. | `alta_bobinas.py` |
| `peso_bruto_g` | — | g | Lo que marca la báscula: filamento + bobina, sin bolsa ni desecante. | Tú |
| `ubicacion` | `location` | — | Dónde se guarda: `Caja F1`–`F20` o `Bolsa`. La de `pesaje.csv` solo vale para el alta; después manda la de Spoolman. En una caja solo cabe una bobina. Secador e impresora no son ubicaciones. | Tú (CSV, solo en el alta) y la página de bobina |
| `peso_bobina` | `spool_weight` | g | Tara aplicada. | La página, en el alta y al corregirla; `alta_bobinas.py` en la carga inicial |
| `peso_inicial` | `initial_weight` | g | Neto **en el momento de pesar** (bruto − tara), no el nominal. | La página, en el alta y al corregir con báscula; `alta_bobinas.py` en la carga inicial |
| `peso_usado` | `used_weight` | g | Consumido desde el alta. | El puente, tras cada impresión |
| `peso_restante` | `remaining_weight` | g | Lo que queda: `peso_inicial` − `peso_usado`. Lo calcula Spoolman. | Spoolman |
| — | extra `tara_provisional` | sí/no | La tara es estimada: el restante puede estar desviado hasta que se corrija. La página la marca también cuando la calcula con una bobina sin empezar. | La página; `alta_bobinas.py` en la carga inicial |

## **PANTALLA DE LAS CAJAS**

Los calcula la página de bobinas; la pantalla solo los muestra.

| **Texto** | **Significado** |
|---|---|
| `812 g` | `peso_restante` de la bobina que Spoolman tiene en esa caja. |
| `812 g?` | El dato tiene más de 15 minutos: último valor conocido. |
| `-- g` | La página de bobinas no ha respondido nunca (o no la usas). |
| `COMPRAR` | El total de la referencia, sumando todas sus bobinas, está por debajo de `umbral_compra`. |
| `HAY RECAMBIO` | La bobina de la caja está baja, pero queda otra igual. |
