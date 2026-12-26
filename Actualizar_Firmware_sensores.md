# **ACTUALIZAR FIRMWARE SENSORES XIAOMI LYWSD03MMC → PVVX (ATC)**

## **ESTE DOCUMENTO EXPLICA CÓMO FLASHEAR Y CONFIGURAR LOS SENSORES DE HUMEDAD.**

Procedimiento probado con sensores HW B1.6 y firmware de fábrica 2.1.1_0159.

---

## **0. REQUISITOS (UNA SOLA VEZ)**

- PC con Bluetooth y **Brave** con Web Bluetooth activado (`brave://flags/#brave-web-bluetooth-api` → Enabled). Alternativa: Edge.
- Flasher: https://pvvx.github.io/ATC_MiThermometer/TelinkMiFlasher.html
- App **Mi Home** en el móvil, con una cuenta Xiaomi (email) y la región de tu país.
- [Xiaomi-cloud-tokens-extractor](https://github.com/piotrmachowski/xiaomi-cloud-tokens-extractor) desde código fuente (NO el `.exe`):
  ```
  pip install -r requirements.txt
  python token_extractor.py
  ```
- Un archivo de texto para apuntar las claves de cada sensor. **No lo publiques.**

---

## **1. REGISTRAR SENSORES EN MI HOME (POR LOTES)**

> Más rápido: registrar varios sensores seguidos y luego ejecutar el extractor **una sola vez**.

1. Poner pila al sensor.
2. Mi Home → **+** → Añadir dispositivo → seleccionarlo.
3. Asignar sala (`Filamento N`) y nombre (`FN`).
4. **No aceptar** actualizaciones de firmware que ofrezca Mi Home.
5. Etiquetar físicamente el sensor con su nombre (`F2`, `F3`…).
6. Repetir con el resto.

---

## **2. EXTRAER CLAVES**

1. En la carpeta del extractor: `python token_extractor.py`
2. Email + contraseña Xiaomi (+ verificación si la pide).
3. **Select server:** Enter (todos) o `de`.
4. Por cada sensor apuntar:

| **Extractor** | **Campo en el flasher** |
|---|---|
| ID (`blt.x.xxxxxxxx`) | Device known id |
| TOKEN | Mi Token |
| BLE KEY | Mi Bind Key |
| MAC | Solo para identificar el sensor |

---

## **3. FLASHEAR CADA SENSOR**

1. **Cerrar Mi Home** en el móvil (o apagar su Bluetooth).
2. Abrir el flasher → **Connect** → elegir el sensor.
   - Comprobar en el log: `Firmware Revision String: 2.1.1_0159`.
   - Comprobar que la MAC coincide con la del extractor (si se muestra).
3. Pegar **ID / Token / Bind Key** → **Login** → esperar `Login successful`.
4. Pulsar **`Original_OTA_Xiaomi_LYWSD03MMC_v2.1.1_0159c.bin`** → **Start Flashing**.
   - Esperar `Update done` (~55 s). No tocar pila ni pestaña.
   - La pantalla puede quedarse en blanco o no: ambos casos son normales.
5. **Recargar la página (F5)** → sacar pila 5 s → **Connect** (no Reconnect).
6. Volver a pegar **ID / Token / Bind Key** → **Login**.
7. Pulsar **`Custom Firmware: ATC_vXX.bin`** → **Start Flashing**.
8. Sacar pila unos segundos → **Connect**: debe aparecer como **`ATC_xxxxxx`** y la pantalla mostrar T y HR.
9. Anotar la MAC de cada caja: va en `mac_f1`…`mac_f20` de `esphome/secrets.yaml`.

---

## **4. CONFIGURACIÓN POST-FLASHEO**

Con el sensor conectado (`ATC_xxxxxx`). **Cada bloque tiene su propio botón de guardado.**

### **4.1 CONFIGURATION → BOTÓN SEND CONFIG**

| **Campo** | **Valor** |
|---|---|
| Advertising type | **PVVX** |
| Encrypted beacon | ❌ |
| AdFlags | ✅ |
| Advertising interval | **10000 ms** |
| Measure interval | **30** (multiplicador; máx. probable 255 — valores mayores se rechazan y revierten) |
| Sensor in LowPower mode | ✅ |
| Minimum LCD refresh rate | **10 s** |
| Show battery | ❌ |
| Smiley | **Comfort** |
| RF TX Power | por defecto |
| Recording to flash | 180 (30 min) |

Tras **Send Config** → esperar 2–3 s → **Get Config** y verificar que todo se ha guardado.

### **4.2 COMFORT PARAMETERS → BOTÓN SET COMFORT PARAMETERS**

| **Campo** | **Valor** |
|---|---|
| Temperature Lo / Hi | **5 / 35 °C** |
| Humidity Lo / Hi | **0 / 20 %** → carita triste si HR > 20 % |

### **4.3 IDENTIFICACIÓN**

1. **Get MAC** → anotar solo los **6 primeros bytes** (los 2 últimos son aleatorios).
   Ej.: `AABBCCDDEEFF1234` → MAC real `AA:BB:CC:DD:EE:FF`.
2. **Set New Name** → `FN`.
3. **Set Time**.

### **4.4 CALIBRACIÓN**

Opcional. En los sensores probados no hizo falta: el error estimado fue ≤ 2 puntos de HR, pequeño frente a las bandas de 10 puntos de los umbrales. Para comprobar los tuyos:

- Prueba con solución salina saturada (NaCl ≈ 75 % HR; opcional MgCl₂ ≈ 33 % / LiCl ≈ 11 %) 12–24 h.
- Introducir offsets en **Sensor Settings** → **Send Sensor Settings**.

---

## **5. PROBLEMAS CONOCIDOS**

| **Síntoma** | **Causa** | **Solución** |
|---|---|---|
| `Web Bluetooth API globally disabled` | Navegador sin Web Bluetooth | Activar flag en Brave o usar Edge |
| `GATT Server is disconnected` tras flashear | El sensor se reinició | F5 + sacar pila + **Connect** |
| El sensor no aparece en la lista | Ha cambiado de nombre | Vaciar el campo *BLE device name prefix filter(s)* |
| Login falla tras el firmware intermedio | Claves regeneradas | Borrar el sensor de Mi Home, volver a añadirlo y re-extraer claves |
| El flasher no ve el sensor | El móvil sigue conectado | Cerrar Mi Home / apagar Bluetooth del móvil |
| Antivirus bloquea `token_extractor.exe` | Falso positivo de PyInstaller | Usar la versión Python |
| Parámetros de config vuelven a su valor | Valor fuera de rango o guardado con botón equivocado | Revisar rango (Measure ≤ 255) y usar el botón de cada bloque |
| Fallo OTA irrecuperable | — | Flasheo por UART (USB-TTL de 3,3 V): ver la [documentación de pvvx](https://github.com/pvvx/ATC_MiThermometer) |
