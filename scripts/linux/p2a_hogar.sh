#!/usr/bin/env bash
# P2 fase A, equipo HOGAR (Linux 2): corre las 50 corridas (unos 30 min).
# Uso: bash scripts/linux/p2a_hogar.sh IP_DEL_BORDE IP_DEL_NUCLEO
source "$(dirname "$0")/comun.sh"
export EDGE_IP=${1:?indica la IP del borde} CORE_IP=${2:?indica la IP del núcleo}
preparar_motor
registrar_specs hogar
for p in 1883 1885 5432; do esperar_puerto "$CORE_IP" $p 10 || exit 1; done
for p in 1883 7000; do esperar_puerto "$EDGE_IP" $p 10 || exit 1; done
"${DC[@]}" -f deploy/p2/compose-load.yml build || exit 1
systemd-inhibit --what=sleep:idle "${DC[@]}" -f deploy/p2/compose-load.yml run --rm loadgen
sudo chown -R "$USER:$USER" results
echo "Resultados en results/P2A"
