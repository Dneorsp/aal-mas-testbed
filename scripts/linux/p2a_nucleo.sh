#!/usr/bin/env bash
# P2 fase A, equipo NÚCLEO. Instala lo que falte y levanta el núcleo.
# Uso: bash scripts/linux/p2a_nucleo.sh
source "$(dirname "$0")/comun.sh"
preparar_motor
registrar_specs nucleo
levantar_nucleo nucleo || exit 1
echo "Dirección IP de este equipo (úsala como IP_DEL_NUCLEO): $(mi_ip)"
