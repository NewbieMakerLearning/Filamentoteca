# **CONTENEDOR DE SÍLICE V4 (BANDEJA INTERIOR)**

Base extraíble de la caja de cereales de 4 L: guarda la sílice bajo una tapa perforada, sostiene la bobina sobre dos rodillos y aloja el higrómetro contra la pared transparente de la caja.

![Conjunto montado de la bandeja V4](img/conjunto_v4.png)

## **ANTES DE IMPRIMIR: COMPRUEBA TU CAJA**

| **Medida** | **Valor** |
|---|---|
| Altura interior | 225 mm |
| Largo exterior, abajo | 200,5 mm |
| Ancho exterior a ras del suelo | Cuerpo 78,0 · panza 72,5 · cintura 67,3 mm |
| Ancho de la cintura a 20 y a 35 mm de altura | 68,7 · 70,4 mm |
| Grosor de la pared | 2 mm |
| Bobina más grande que cabe | Ø200 × 65,3 mm |

Con la bobina más alta queda ≈ 1 mm hasta el eje de la tapita: no uses bobinas de más de Ø200.

## **PIEZAS E IMPRESIÓN**

Impresa en PLA, sin soportes. Para imprimirlo todo de una vez: [bandeja_completa_v4.3mf](bandeja_completa_v4.3mf). Solo bandeja y tapa: [bandeja_y_tapa_v4.3mf](bandeja_y_tapa_v4.3mf).

| **Archivo** | **Cantidad** | **Orientación** | **Notas** |
|---|---|---|---|
| [bandeja_v4.stl](bandeja_v4.stl) | 1 | Suelo en la cama | 4 perímetros, gyroid del 15 % |
| [tapa_v4.stl](tapa_v4.stl) | 1 | Plana | 3 perímetros |
| [nervio_38_higrometro_V4.1.stl](nervio_38_higrometro_V4.1.stl) | 1 | Pie en la cama | Lado del higrómetro |
| [nervio_45_cintura_V4.1.stl](nervio_45_cintura_V4.1.stl) | 1 | Pie en la cama | Lado de la cintura |
| [manguito_H_x2.stl](manguito_H_x2.stl) | 2 | De pie, boca del 608 arriba | 22,65 mm, 1 muesca. Rodillo del higrómetro |
| [manguito_C_x2.stl](manguito_C_x2.stl) | 2 | De pie, boca del 608 arriba | 19,65 mm, 2 muescas. Rodillo de la cintura |
| [separador_x4.stl](separador_x4.stl) | 4 | De pie | Ø11 × 13,65 |
| [eje_D_8-1_tumbado_x2.stl](eje_D_8-1_tumbado_x2.stl) ([STEP](eje_D_8-1_tumbado_x2.step)) | 2 | Tumbado sobre la cara plana | Ø8,1 × 65,3 mm, 4 perímetros, relleno 100 %, sin brim |

Además, por caja: 4 rodamientos 608 y 4 imanes 6×2.

Cada STL lleva una sola pieza: el `x2` o `x4` del nombre es la cantidad que hay que imprimir.

## **AJUSTES PROBADOS**

| **Ajuste** | **Valor de diseño** | **Resultado** |
|---|---|---|
| 608 en el manguito | Ø22,0 | A presión |
| Eje en el 608 | Ø8,1 | A presión. Con Ø8,0 desliza y con Ø8,2 entra muy justo |
| Eje en el nervio | 8,2 mm | Sin holgura. Con 8,5 baila |
| Pie del nervio en la bandeja | 0,2 mm por lado | Encaja |
| Imán 6×2 en su alojamiento | Ø6,1 | Pegado con cianoacrilato |

Si tu impresora deja otras holguras, imprime primero un eje, un nervio y un manguito.

## **MONTAJE (POR RODILLO)**

![Vista explosionada de la bandeja V4 completa](img/despiece_bandeja_v4.png)

![Despiece del rodillo de la cintura](img/despiece_rodillo_v4.png)

1. Mete un 608 a presión en cada manguito, hasta el fondo del alojamiento.
2. Pasa el eje por un separador, el nervio y el otro separador.
3. Mete a presión un manguito con su 608 en cada punta del eje.
4. Encaja el pie del nervio en su alojamiento de la bandeja. `nervio_38_higrometro` va en el lado del higrómetro y `nervio_45_cintura`, en el de la cintura.
5. Pega los imanes: 2 en las columnas de la bandeja y 2 en los resaltes de la tapa. **Marca antes la cara de cada uno**, para que se atraigan.
6. Llena la bandeja de sílice (≈ 104 cm³, unos 73 g [estimación]), pon la tapa y coloca el higrómetro en su cuna, con la pantalla hacia la pared.

## **GEOMETRÍA**

![Planta de la bandeja V4 sin tapa](img/planta_bandeja_v4.png)

- Los rodillos son asimétricos por la forma de la caja: el del higrómetro va más bajo que el de la cintura.
- Los números de `nervio_38` y `nervio_45` son ángulos nominales de diseño, no medidas.
