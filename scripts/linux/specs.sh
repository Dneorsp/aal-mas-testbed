#!/usr/bin/env bash
# Registra las características del equipo (sin nombres ni direcciones).
# Uso: bash scripts/linux/specs.sh nucleo|borde|hogar|servidor
source "$(dirname "$0")/comun.sh"
ROL=${1:?indica el papel: nucleo, borde, hogar o servidor}
preparar_motor >/dev/null
F="specs_${ROL}.txt"
{
  echo "== Equipo";     cat /sys/class/dmi/id/sys_vendor /sys/class/dmi/id/product_name 2>/dev/null
  echo "== Sistema";    lsb_release -ds 2>/dev/null; uname -r
  echo "== Procesador"; lscpu | grep -E 'Model name|Nombre del modelo|^CPU\(s\)|Core\(s\) per socket|Thread\(s\) per core|max MHz'
  echo "== Memoria";    free -h | head -2
  echo "== Disco";      lsblk -d -o NAME,SIZE,ROTA,MODEL | grep -v loop
  echo "== Red";        for i in /sys/class/net/e* /sys/class/net/w*; do [ -e "$i" ] && echo "$(basename "$i"): $(cat "$i/speed" 2>/dev/null || echo '?') Mb/s, estado $(cat "$i/operstate")"; done
  echo "== Contenedores"; "${MOTOR[@]}" --version; "${DC[@]}" version 2>/dev/null | head -3
} > "$F"
cat "$F"
