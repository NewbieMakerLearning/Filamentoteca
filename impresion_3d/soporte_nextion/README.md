# **SOPORTE DE LA NEXTION**

Sujeta la Nextion NX8048P070-011C-Y (7", apaisada) a un perfil 3030 vertical y lleva una cuna para el ESP32-S3. Se inclina de −20° a +30° con un pomo: se afloja, se orienta y se aprieta.

![Soporte Nextion montado](img/soporte_nextion_render_v1.png)

## **MATERIAL**

| **Componente** | **Cantidad** | **Para qué** |
|---|---|---|
| Tornillo M3×16 | 4 | Pantalla al marco |
| Tornillo M3×12 | 4 | Lengüeta al marco |
| Inserto M3 (Ø4,6 × 5,7) | 4 | En el marco, agujero de Ø4,1 |
| Tornillo M6×20 Allen de cabeza redonda (ISO 7380-1) | 2 | Mordaza al perfil |
| Tuerca martillo 3030 M6 | 2 | En la ranura del perfil |
| Tornillo M6×25 de cabeza hexagonal | 1 | Eje de la articulación |
| Tuerca M6 | 1 | Dentro del pomo |
| Arandela Belleville M6 (Ø13,9 × 1,0) | 1 | Mantiene el apriete aunque el PETG ceda |
| Anillo de velcro | 1 | Sujeta la cuna del ESP32 al marco |
| Bridas pequeñas | 3 | Cables |

## **PIEZAS E IMPRESIÓN**

Impresas en PETG (eSUN ePETG-Lite negro), boquilla de 0,4, capa de 0,2, **sin soportes**. El marco ocupa 190,4 × 156,1 mm.

| **Pieza** | **Cantidad** | **Archivos** | **Cara sobre la cama** | **Perímetros** | **Relleno** |
|---|---|---|---|---|---|
| Marco | 1 | [3MF, con los separadores](marco_y_separadores.3mf) · [STL](stl/soporte_nextion_marco.stl) · [STEP](step/soporte_nextion_marco.step) | La que mira a la pantalla | 4 | 25 % gyroid |
| Separador de 5 mm | 4 | [STL](stl/soporte_nextion_separador.stl) · [STEP](step/soporte_nextion_separador.step) | Cualquier extremo | 3 | 100 % |
| Lengüeta | 1 | [STL](stl/soporte_nextion_lengueta.stl) · [STEP](step/soporte_nextion_lengueta.step) | Pletina | 5 | 40 % |
| Mordaza | 1 | [STL](stl/soporte_nextion_mordaza.stl) · [STEP](step/soporte_nextion_mordaza.step) | Cara del perfil | 5 | 40 % |
| Pomo | 1 | [STL](stl/soporte_nextion_pomo.stl) · [STEP](step/soporte_nextion_pomo.step) | Cara exterior, con el hexágono arriba | 3 | 25 % |
| Cuna del ESP32 | 1 | [3MF](cuna_esp32.3mf) · [STL](stl/soporte_nextion_cuna.stl) · [STEP](step/soporte_nextion_cuna.step) | Base | 3 | 25 % |

Si el marco levanta las esquinas, ponle un borde de 5 mm.

> [!IMPORTANT]
> La cuna es para una placa de **56,9 × 28,66 mm** con los pines hacia abajo ([foto con medidas](../../Nextion/documentacion/esp32s3_medidas_v1.jpg)). Hay clones de la DevKitC-1 con otras medidas: comprueba la tuya antes de imprimir.

## **MONTAJE**

![Vista explosionada del soporte Nextion](img/soporte_nextion_despiece_v1.png)

1. **Insertos:** coloca los 4 insertos M3 en la cara trasera del marco, en la zona de la lengüeta.
2. **Pantalla al marco** (antes que la cuna, que tapa el tornillo superior izquierdo): separadores de 5 mm entre el marco y los insertos de la Nextion, y 4 × M3×16 desde atrás.
3. **Lengüeta al marco:** 4 × M3×12.
4. **Mordaza al perfil:** 2 × M6×20 con tuercas martillo, a la altura que quieras.
5. **Eje:** el M6×25 con la cabeza en el hexágono de la mordaza. Pasa por la mordaza y la lengüeta; después, la Belleville y el pomo con su tuerca M6 metida a presión.
6. **ESP32:**
   - Suelda 3 cables (GPIO17, GPIO18 y GND) bajo los pines, con termorretráctil, **antes** de meter la placa: en la cuna no cabe un dupont.
   - Encaja la placa en la cuna, con la antena hacia arriba y los USB-C hacia abajo.
   - Apoya la cuna en el asiento del marco y sujétala con el **anillo de velcro**, que rodea la cuna y la barra. No tapes la antena.
   - Sujeta la cuna con la mano al enchufar el USB-C. Después, fija el cable con una brida en la ranura que hay bajo la cuna.

Conexionado y alimentación: [Diseno_sistema.md](../../Diseno_sistema.md) §3.

## **DECISIONES QUE CONVIENE CONOCER**

- **Velcro en lugar de imanes:** la cuna se diseñó con 2 imanes 8×2 y las piezas conservan los dos alojamientos. No se usan: déjalos vacíos.
- **Separadores de 5 mm:** es el hueco medido con el M3×16 apretado. Con 8 mm el tornillo apenas agarra.
- **El marco en H** no tapa las rejillas de ventilación de la pantalla.
- **La antena** queda por encima del borde superior de la pantalla, a unos 28 mm de su tapa y a unos 69 mm del perfil de aluminio. Si cambias la cuna de sitio, mantén la antena lejos del metal.
- **Articulación por fricción:** par necesario ≈ 0,55 N·m [cálculo] y disponible ≈ 3,6 N·m [estimación].
