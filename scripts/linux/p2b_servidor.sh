#!/usr/bin/env bash
# P2 fase B, SERVIDOR remoto (núcleo). Usa Podman si el servidor lo tiene (no instala Docker).
# Uso: bash scripts/linux/p2b_servidor.sh
source "$(dirname "$0")/comun.sh"
preparar_motor
registrar_specs servidor
levantar_nucleo servidor || exit 1
if [ ${#NUCLEO_F[@]} -gt 2 ]; then
cat <<'TXT'
En el túnel de Cloudflare (contenedor en isolated_cf_net), crea estos nombres públicos de tipo TCP:
  mqtt-tesis.TUDOMINIO -> tcp://p2-mqtt:1883
  db-tesis.TUDOMINIO   -> tcp://p2-db:5432
TXT
else
cat <<TXT
En el túnel de Cloudflare, crea estos nombres públicos de tipo TCP:
  mqtt-tesis.TUDOMINIO -> tcp://$(mi_ip):1883
  db-tesis.TUDOMINIO   -> tcp://$(mi_ip):5432
(si cloudflared corre como servicio del sistema, también sirve tcp://localhost:...)
TXT
fi
