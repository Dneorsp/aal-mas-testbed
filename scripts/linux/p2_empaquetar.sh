#!/usr/bin/env bash
# En el equipo HOGAR: junta los resultados de P2 y los registros en resultados_P2.zip.
# Copia antes a esta carpeta specs_nucleo.txt, specs_borde.txt y specs_servidor.txt.
source "$(dirname "$0")/comun.sh"
asegurar_paquetes zip
for r in nucleo borde hogar servidor; do [ -f "specs_$r.txt" ] || echo "AVISO: falta specs_$r.txt"; done
sudo chown -R "$USER:$USER" results
zip -r resultados_P2.zip results/P2A results/P2B results/RTT/rtt_mqtt_*.json specs_*.txt corrida_*.txt
echo "Listo: resultados_P2.zip"
