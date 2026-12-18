#!/usr/bin/env bash
# P2 fase B, equipo HOGAR (Linux 2): mide la ida y vuelta y corre las 50 corridas (unos 40 min).
# Uso: bash scripts/linux/p2b_hogar.sh IP_DEL_BORDE TUDOMINIO
source "$(dirname "$0")/comun.sh"
export EDGE_IP=${1:?indica la IP del borde}
DOM=${2:?indica tu dominio}
preparar_motor
registrar_specs hogar
cerrar_tuneles
abrir_tunel "mqtt-tesis.$DOM" 11883 || exit 1
abrir_tunel "db-tesis.$DOM" 15432 || exit 1
for p in 1883 7000; do esperar_puerto "$EDGE_IP" $p 10 || exit 1; done
"${DC[@]}" -f deploy/p2/compose-load-cloudflare.yml build || exit 1
echo "== Tiempo de ida y vuelta al servidor (100 mensajes)"
"${DC[@]}" -f deploy/p2/compose-load-cloudflare.yml run --rm loadgen python -m tb.rtt --mqtt host.docker.internal:11883 --n 100 --out results/RTT
echo "== 50 corridas de la fase B"
systemd-inhibit --what=sleep:idle "${DC[@]}" -f deploy/p2/compose-load-cloudflare.yml run --rm loadgen
cerrar_tuneles
sudo chown -R "$USER:$USER" results
echo "Resultados en results/P2B y results/RTT"
