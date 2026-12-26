#!/bin/sh
# Trae al NAS las copias de Spoolman que deja el servidor (v1).
# Se ejecuta en el NAS (Synology DSM 7) desde el Programador de tareas, como root.
# 1. rsync por SSH con --ignore-existing: nunca sobrescribe ni borra lo que ya hay.
#    En el servidor, la clave del NAS solo puede leer la carpeta de copias (rrsync -ro).
# 2. Comprueba el SHA-256 de cada copia nueva.
# 3. Comprueba que la copia más reciente tenga menos de MAX_HORAS.
# Si algo falla, sale con código 1 y DSM manda el correo de "terminación anómala".
# Configuración: traer_copias.conf en la misma carpeta (ver traer_copias.conf.ejemplo).

set -u
DIR=$(cd "$(dirname "$0")" && pwd)
CONF="$DIR/traer_copias.conf"
[ -f "$CONF" ] || { echo "ERROR: falta $CONF"; exit 1; }
MAX_HORAS=26
PUERTO=22
# tr quita los CR por si el archivo se editó en Windows
eval "$(tr -d '\r' < "$CONF")"
: "${ORIGEN:?falta ORIGEN en traer_copias.conf}"
: "${DESTINO:?falta DESTINO en traer_copias.conf}"
CLAVE="${CLAVE:-$DIR/clave_nas}"
LISTA="$DESTINO/.verificadas"
ERROR=0

echo "== $(date '+%Y-%m-%d %H:%M:%S') traer_copias v1"
mkdir -p "$DESTINO" || exit 1
touch "$LISTA" || exit 1

# 1. Traer copias nuevas (solo copia_spoolman_*; nada se borra en el NAS)
case "$ORIGEN" in
  /*) FUENTE="$ORIGEN/" ; RSH="" ;;   # carpeta local: solo para pruebas
  *)  FUENTE="$ORIGEN:" ;
      RSH="ssh -p $PUERTO -i $CLAVE -o BatchMode=yes -o ConnectTimeout=20 -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=$DIR/known_hosts" ;;
esac
if [ -n "$RSH" ]; then
  rsync -rt --ignore-existing --include='copia_spoolman_*' --exclude='*' -e "$RSH" "$FUENTE" "$DESTINO/"
else
  rsync -rt --ignore-existing --include='copia_spoolman_*' --exclude='*' "$FUENTE" "$DESTINO/"
fi
RC=$?
if [ $RC -ne 0 ]; then
  echo "ERROR: rsync terminó con código $RC (¿servidor apagado, red o clave SSH?)"
  ERROR=1
fi

# 2. Verificar el SHA-256 de las copias aún no verificadas
calcular() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
  else openssl dgst -sha256 "$1" | sed 's/.*= *//'; fi
}
for f in "$DESTINO"/copia_spoolman_*.tar.gz; do
  [ -f "$f" ] || continue
  n=$(basename "$f")
  grep -qxF "$n" "$LISTA" && continue
  if [ ! -f "$f.sha256" ]; then
    echo "ERROR: $n no tiene .sha256"; ERROR=1; continue
  fi
  esperado=$(cut -d' ' -f1 "$f.sha256")
  real=$(calcular "$f")
  if [ "$esperado" = "$real" ]; then
    echo "$n" >> "$LISTA"
    echo "OK  $n"
  else
    # Se aparta con otro nombre: la próxima ejecución la vuelve a traer
    mv "$f" "$f.corrupta.$(date +%Y%m%d%H%M%S)"
    echo "ERROR: $n no coincide con su SHA-256; apartada como .corrupta"
    ERROR=1
  fi
done

# 3. ¿Hay una copia reciente? (rsync -t conserva la hora de creación del servidor)
RECIENTE=$(find "$DESTINO" -maxdepth 1 -name 'copia_spoolman_*.tar.gz' -mmin -$((MAX_HORAS * 60)) | head -n 1)
if [ -z "$RECIENTE" ]; then
  echo "ERROR: ninguna copia de menos de $MAX_HORAS h: revisar el temporizador del servidor (journalctl --user -u copia-spoolman)"
  ERROR=1
else
  echo "Copia más reciente dentro de plazo: $(basename "$RECIENTE")"
fi

N=$(find "$DESTINO" -maxdepth 1 -name 'copia_spoolman_*.tar.gz' | wc -l)
echo "Copias en el NAS: $N"
exit $ERROR
