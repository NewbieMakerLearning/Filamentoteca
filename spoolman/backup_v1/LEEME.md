# **COPIA DE SEGURIDAD DE SPOOLMAN Y DE LA PÁGINA DE BOBINA (v1.1)**

Cómo instalar, comprobar y restaurar la copia diaria de Spoolman y de la página de bobina.

> [!IMPORTANT]
> Las copias llevan `config_pagina.ini` (PIN y datos de la impresora) y el token de la API. Solo se guardan en el servidor y en el NAS, nunca en GitHub. `copia.ini` y `traer_copias.conf` tampoco se publican.

---

## **1. CÓMO FUNCIONA**

| **Cuándo** | **Dónde** | **Qué** |
|---|---|---|
| Cada noche, 03:30 | Servidor | `copia_spoolman.py` vuelca en caliente las bases SQLite (API `backup` de SQLite, sin parar los contenedores), las comprueba con `integrity_check` y deja `copia_spoolman_AAAA-MM-DD_HHMM.tar.gz` + `.sha256` en `~/copias/spoolman`. Conserva las 14 últimas |
| Cada noche, 04:30 | NAS (DS418j) | `traer_copias.sh` trae las copias nuevas por rsync, comprueba su SHA-256 y que la última tenga menos de 26 h. Si algo falla, DSM manda un correo |
| Cada semana | NAS | Hyper Backup sube la carpeta de copias fuera de casa (Synology C2 o Google Drive) |

- Es el NAS el que va a buscar las copias: el servidor no tiene ninguna credencial del NAS. La clave del NAS en el servidor está limitada con `rrsync -ro` a leer `~/copias/spoolman`, sin poder escribir ni salir de esa carpeta.
- El NAS nunca borra ni sobrescribe (`--ignore-existing`): se guardan todas las copias. Cada una ocupa del orden de KiB a pocos MiB (dato real en la primera ejecución).
- Si el temporizador está parado o el servidor apagado, no hay copia nueva → el NAS lo detecta a la noche siguiente y avisa.
- Si el servidor estaba apagado a las 03:30, la copia se hace al arrancar (`Persistent=true`).

Contenido de cada copia:

| **Ruta en el `.tar.gz`** | **Origen** |
|---|---|
| `spoolman/data/` | `~/spoolman/data` (sin `backups/`, copias internas de Spoolman, ni `cache/`, catálogo que se vuelve a descargar) |
| `spoolman/docker-compose.yml`, `.env` | `~/spoolman` (si existen) |
| `pagina_bobina/data/` | `~/pagina_bobina/data` (`pagina.db`, `token_api.txt`; sin `laminados/`: los `.3mf` archivados pesan 1–30 MB cada uno y sus datos ya están en `pagina.db`) |
| `pagina_bobina/config_pagina.ini`, `docker-compose.yml` | `~/pagina_bobina` |
| `manifiesto.json` | SHA-256 de cada archivo, resultado de `integrity_check` y filas por tabla |

## **2. ARCHIVOS DE ESTA CARPETA**

| **Archivo** | **Va en** | **Destino** |
|---|---|---|
| `copia_spoolman.py` | Servidor | `~/copia_spoolman/` |
| `copia.ini.ejemplo` | Servidor | Opcional: `~/copia_spoolman/copia.ini` si se cambian rutas o el nº de copias |
| `copia-spoolman.service`, `copia-spoolman.timer` | Servidor | `~/.config/systemd/user/` |
| `traer_copias.sh` | NAS | `/volume1/copias/scripts_nas/` |
| `traer_copias.conf.ejemplo` | NAS | Rellenar y guardar como `/volume1/copias/scripts_nas/traer_copias.conf` |

> [!IMPORTANT]
> `traer_copias.sh` debe tener finales de línea LF (como está en el repositorio). Si se edita en Windows, comprobar en Notepad++ o VS Code que sigue en LF. `traer_copias.conf` admite CRLF.

## **3. INSTALACIÓN EN EL SERVIDOR**

Primero, en el servidor: `mkdir -p ~/copia_spoolman ~/.config/systemd/user`. Después, desde la carpeta del proyecto en el PC (PowerShell). Si el SSH del servidor no usa el puerto 22, añadir `-P PUERTO` a `scp` (mayúscula) o `-p PUERTO` a `ssh`:

```powershell
scp spoolman\backup_v1\copia_spoolman.py USUARIO@TU_IP:~/copia_spoolman/
scp spoolman\backup_v1\copia-spoolman.service spoolman\backup_v1\copia-spoolman.timer USUARIO@TU_IP:~/.config/systemd/user/
```

En el servidor:

```bash
ls -ln ~/spoolman/data ~/pagina_bobina/data   # comprobar que hay un .db y que el usuario puede leerlo
python3 ~/copia_spoolman/copia_spoolman.py     # primera copia a mano: debe terminar en "Copia creada"
ls -l ~/copias/spoolman

systemctl --user daemon-reload
systemctl --user enable --now copia-spoolman.timer
sudo loginctl enable-linger $USER              # para que el temporizador funcione sin sesión abierta
systemctl --user list-timers                   # debe aparecer copia-spoolman.timer con la próxima ejecución
```

- Si sale `Permission denied` al leer un `.db`: el contenedor lo creó con otro usuario. Ver el propietario con `ls -ln` y dar permiso de lectura al usuario (no cambiar el propietario sin parar el contenedor).
- Registro: `journalctl --user -u copia-spoolman -n 50`. Última copia correcta: `cat ~/copias/spoolman/.ultima_copia_ok`.
- Comprobar que existe `rrsync`: `which rrsync` (viene con el paquete `rsync` en Ubuntu ≥ 22.04). Si no está: `sudo apt install rsync`.

## **4. INSTALACIÓN EN EL NAS (DS418j, DSM 7)**

0. Las rutas usan `/volume1`; si la carpeta compartida está en otro volumen, comprobarlo con `ls -d /volume*/copias` y usar ese.
1. **Carpeta compartida:** Panel de control → Carpeta compartida → Crear → `copias`. Permisos: solo el administrador. Dentro, crear las subcarpetas `spoolman` y `scripts_nas` (File Station).
2. **Correo de avisos:** Panel de control → Notificación → Correo electrónico: configurar el remitente, **añadir un perfil de destinatario** (sin él no llega ningún aviso) y enviar un correo de prueba.
3. **SSH del NAS** (solo para la instalación): Panel de control → Terminal y SNMP → Habilitar servicio SSH. Se puede desactivar al terminar; el NAS no lo necesita para traer las copias.
4. **Subir** `traer_copias.sh` a `copias/scripts_nas` con File Station y crear allí `traer_copias.conf` a partir del `.ejemplo` (`ORIGEN=USUARIO@TU_IP`, `PUERTO` del SSH del servidor, `DESTINO=/volume1/copias/spoolman`).
5. **Clave SSH del NAS** (por SSH en el NAS, como root: `sudo -i`):

   ```bash
   cd /volume1/copias/scripts_nas
   ssh-keygen -t ed25519 -N "" -C nas-copias -f clave_nas
   chmod 600 clave_nas traer_copias.conf
   cat clave_nas.pub
   ```

6. **Autorizar la clave en el servidor:** añadir al final de `~/.ssh/authorized_keys` del servidor una línea con este formato (la ruta debe ser absoluta, con el usuario real):

   ```text
   command="/usr/bin/rrsync -ro /home/USUARIO/copias/spoolman",restrict ssh-ed25519 AAAA...(contenido de clave_nas.pub)... nas-copias
   ```

7. **Primera ejecución a mano** en el NAS (como root). Guarda la huella del servidor en `known_hosts` y trae la primera copia:

   ```bash
   sh /volume1/copias/scripts_nas/traer_copias.sh; echo "código $?"
   ```

   Debe mostrar `OK  copia_spoolman_...` y terminar con código 0.
8. **Tarea programada:** Panel de control → Programador de tareas → Crear → Tarea programada → Script definido por el usuario.
   - General: nombre `Traer copias Spoolman`, usuario `root`.
   - Programación: diaria, 04:30.
   - Configuración de tarea: marcar «Enviar detalles de ejecución por correo electrónico» y «Enviar detalles de ejecución solo cuando el script termine de forma anómala». Script: `sh /volume1/copias/scripts_nas/traer_copias.sh`
   - Probar con «Ejecutar» y ver el resultado en Acción → Ver resultado.
9. **Comprobar el aviso:** poner `MAX_HORAS=0` en `traer_copias.conf`, ejecutar la tarea, confirmar que llega el correo y volver a `MAX_HORAS=26`.

## **5. COPIA FUERA DE CASA (HYPER BACKUP)**

1. Instalar **Hyper Backup** desde el Centro de paquetes.
2. Crear → Tarea de copia de seguridad de datos → destino **Synology C2 Storage** (o Google Drive).
3. Origen: solo `copias/spoolman` (no `scripts_nas`: lleva la clave SSH).
4. Programación: semanal, domingo 05:30. Activar la comprobación de integridad (mensual).
5. **Cifrado del lado del cliente: activado.** Guardar la contraseña y el archivo de claves fuera del NAS (gestor de contraseñas). Sin ellos la copia no se puede recuperar.
6. Rotación: «Smart Recycle» o un máximo de versiones (p. ej. 12).

## **6. RESTAURAR**

> [!IMPORTANT]
> Restaurar sustituye los datos actuales. Antes, apartar los datos actuales (no borrarlos) y comprobar el SHA-256 de la copia.

En el servidor, con la copia elegida en `~/restaurar/` (desde `~/copias/spoolman` o traída del NAS):

```bash
cd ~/restaurar
sha256sum -c copia_spoolman_AAAA-MM-DD_HHMM.tar.gz.sha256
tar xzf copia_spoolman_AAAA-MM-DD_HHMM.tar.gz
cat manifiesto.json                                  # filas por tabla e integrity_check

cd ~/pagina_bobina && docker compose down             # primero la página y el puente
cd ~/spoolman && docker compose down
mv ~/spoolman/data ~/spoolman/data_antes_$(date +%F)
mv ~/pagina_bobina/data ~/pagina_bobina/data_antes_$(date +%F)
cp -a ~/restaurar/spoolman/data ~/spoolman/data
cp -a ~/restaurar/pagina_bobina/data ~/pagina_bobina/data
cd ~/spoolman && docker compose up -d
cd ~/pagina_bobina && docker compose up -d
```

- `config_pagina.ini` y los `docker-compose.yml` de la copia solo se restauran si se han perdido (reinstalación del servidor).
- Comprobar en Spoolman que el número de bobinas y sus pesos coinciden con el `manifiesto.json` y con lo último que se recuerde.
- Las copias se crean con permisos solo para el usuario: si el contenedor usa otro usuario, ajustar el propietario de `data/` como estaba (`ls -ln` de `data_antes_*`).

## **7. PRUEBA DE RESTAURACIÓN (UNA VEZ AL INSTALAR Y TRAS CAMBIOS GRANDES)**

Una copia que nunca se ha restaurado no está validada. Sin tocar el sistema en uso:

```bash
mkdir -p ~/prueba_restauracion && cd ~/prueba_restauracion
tar xzf ~/copias/spoolman/copia_spoolman_AAAA-MM-DD_HHMM.tar.gz
cd spoolman
# Editar docker-compose.yml: puerto 7912 → 7999 y, si lo tiene, container_name → spoolman_prueba
docker compose -p prueba_restauracion up -d
```

- Abrir `http://TU_IP:7999` y comprobar bobinas y pesos.
- Página de bobina: `python3 -c "import sqlite3; c=sqlite3.connect('../pagina_bobina/data/pagina.db'); print(c.execute('PRAGMA integrity_check').fetchone(), c.execute('SELECT COUNT(*) FROM cargas').fetchone())"`
- Al terminar: `docker compose -p prueba_restauracion down` y borrar `~/prueba_restauracion`.
