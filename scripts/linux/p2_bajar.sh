#!/usr/bin/env bash
# Apaga los servicios de P2 en este equipo y cierra los túneles.
# Uso: bash scripts/linux/p2_bajar.sh nucleo|borde|servidor
source "$(dirname "$0")/comun.sh"
ROL=${1:?indica nucleo, borde o servidor}
preparar_motor
case "$ROL" in
  nucleo|servidor) archivos_nucleo "$ROL"; "${DC[@]}" "${NUCLEO_F[@]}" down ;;
  borde) CORE_IP=127.0.0.1 "${DC[@]}" -f deploy/p2/compose-edge.yml down
         "${DC[@]}" -f deploy/p2/compose-edge-cloudflare.yml down ;;
esac
cerrar_tuneles
