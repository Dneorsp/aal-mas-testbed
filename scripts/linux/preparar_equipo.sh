#!/usr/bin/env bash
# Prepara este equipo para P2 sin pasos manuales:
#   - instala Docker (o usa Podman si el equipo ya lo tiene), cloudflared y zip;
#   - descarga y construye de antemano las imágenes de su papel;
#   - desactiva la suspensión por inactividad (Cinnamon/GNOME);
#   - abre en ufw los puertos de los túneles (borde y hogar, solo si ufw está activo);
#   - registra las características del equipo (specs_<papel>.txt).
# Uso: bash scripts/linux/preparar_equipo.sh nucleo|borde|hogar|servidor
source "$(dirname "$0")/comun.sh"
ROL=${1:?indica el papel: nucleo, borde, hogar o servidor}
case "$ROL" in nucleo|borde|hogar|servidor) ;; *) echo "Papel no válido: $ROL"; exit 1 ;; esac

asegurar_paquetes curl zip unzip
preparar_motor
case "$ROL" in borde|hogar) asegurar_cloudflared ;; esac

echo "== Imágenes (puede tardar unos minutos la primera vez)"
export CORE_IP=127.0.0.1 EDGE_IP=127.0.0.1   # valores de relleno, solo para construir
case "$ROL" in
  nucleo|servidor) ARCHIVOS=(deploy/p2/compose-core.yml) ;;
  borde)           ARCHIVOS=(deploy/p2/compose-edge.yml deploy/p2/compose-edge-cloudflare.yml) ;;
  hogar)           ARCHIVOS=(deploy/p2/compose-load.yml deploy/p2/compose-load-cloudflare.yml) ;;
esac
for f in "${ARCHIVOS[@]}"; do
  "${DC[@]}" -f "$f" pull 2>/dev/null || true
  "${DC[@]}" -f "$f" build || { echo "ERROR al construir $f"; exit 1; }
done
unset CORE_IP EDGE_IP

if [ "$ROL" != servidor ] && command -v gsettings >/dev/null 2>&1 && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
  for esq in org.cinnamon.settings-daemon.plugins.power org.gnome.settings-daemon.plugins.power; do
    gsettings set "$esq" sleep-inactive-ac-timeout 0 2>/dev/null && gsettings set "$esq" sleep-inactive-battery-timeout 0 2>/dev/null \
      && echo "Suspensión por inactividad: nunca ($esq)"
  done
else
  [ "$ROL" != servidor ] && echo "AVISO: pon a mano la suspensión por inactividad en «Nunca»."
fi

if [ "$ROL" = borde ] || [ "$ROL" = hogar ]; then
  if sudo ufw status 2>/dev/null | grep -qE '(Status|Estado): (active|activo)$'; then
    sudo ufw allow from 172.16.0.0/12 to any port 11883 proto tcp
    sudo ufw allow from 172.16.0.0/12 to any port 15432 proto tcp
  fi
fi

rm -f "specs_$ROL.txt"
bash scripts/linux/specs.sh "$ROL"
echo "Listo: equipo preparado como '$ROL'. Dirección IP: $(mi_ip)"
