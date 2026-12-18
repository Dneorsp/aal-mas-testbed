#!/usr/bin/env bash
# P2 fase B, equipo BORDE (Linux 1). Uso: bash scripts/linux/p2b_borde.sh TUDOMINIO
source "$(dirname "$0")/comun.sh"
DOM=${1:?indica tu dominio, por ejemplo midominio.com}
preparar_motor
registrar_specs borde
CORE_IP=127.0.0.1 "${DC[@]}" -f deploy/p2/compose-edge.yml down
cerrar_tuneles
abrir_tunel "mqtt-tesis.$DOM" 11883 || exit 1
"${DC[@]}" -f deploy/p2/compose-edge-cloudflare.yml up -d --build || exit 1
sleep 10
"${DC[@]}" -f deploy/p2/compose-edge-cloudflare.yml ps
"${DC[@]}" -f deploy/p2/compose-edge-cloudflare.yml logs edge-broker | tail -5
echo "Deja este equipo encendido; el túnel queda abierto en segundo plano."
