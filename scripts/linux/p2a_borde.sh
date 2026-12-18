#!/usr/bin/env bash
# P2 fase A, equipo BORDE (Linux 1). Instala lo que falte y levanta el borde.
# Uso: bash scripts/linux/p2a_borde.sh IP_DEL_NUCLEO
source "$(dirname "$0")/comun.sh"
export CORE_IP=${1:?indica la IP del núcleo}
preparar_motor
registrar_specs borde
esperar_puerto "$CORE_IP" 1883 30 || exit 1
"${DC[@]}" -f deploy/p2/compose-edge.yml down
"${DC[@]}" -f deploy/p2/compose-edge.yml up -d --build || exit 1
sleep 10
"${DC[@]}" -f deploy/p2/compose-edge.yml ps
echo "Dirección IP de este equipo (úsala como IP_DEL_BORDE): $(mi_ip)"
