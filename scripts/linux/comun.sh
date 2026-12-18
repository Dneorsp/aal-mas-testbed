# Funciones comunes de los scripts de P2. Se carga con: source "$(dirname "$0")/comun.sh"
# Instala lo que falte sin preguntar: Docker en los equipos Linux Mint; en un equipo que ya
# tenga Podman (el servidor) usa Podman y no instala Docker.
# Para forzar un motor: MOTOR_P2=docker o MOTOR_P2=podman antes del comando.
set -u
cd "$(dirname "$0")/../.."
REGISTRO="corrida_$(basename "$0" .sh)_$(date +%Y%m%d_%H%M).txt"
exec > >(tee -a "$REGISTRO") 2>&1
echo "== $(basename "$0") $(date '+%Y-%m-%d %H:%M:%S') =="

# --- Paquetes y herramientas ---------------------------------------------------------------

asegurar_paquetes() {  # asegurar_paquetes paq1 paq2 ...
  local faltan=() p
  for p in "$@"; do dpkg -s "$p" >/dev/null 2>&1 || faltan+=("$p"); done
  [ ${#faltan[@]} -eq 0 ] && return 0
  echo "Instalando: ${faltan[*]}"
  sudo apt-get update -qq && sudo apt-get install -y "${faltan[@]}"
}

asegurar_cloudflared() {
  command -v cloudflared >/dev/null 2>&1 && return 0
  echo "Instalando cloudflared..."
  asegurar_paquetes curl
  curl -fL -o /tmp/cloudflared.deb https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb
  sudo dpkg -i /tmp/cloudflared.deb
}

# --- Motor de contenedores -----------------------------------------------------------------
# Deja en MOTOR el comando de contenedores (docker, sudo docker, podman...) y en DC el de compose.

es_podman() {  # verdadero si hay que usar Podman en este equipo
  case "${MOTOR_P2:-}" in podman) return 0 ;; docker) return 1 ;; esac
  command -v podman >/dev/null 2>&1 || return 1
  # sin docker, o con "docker" que en realidad es el alias de Podman (paquete podman-docker)
  ! command -v docker >/dev/null 2>&1 || docker --version 2>&1 | grep -qi podman
}

preparar_docker() {
  if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
    echo "Docker o 'docker compose' no están instalados: instalando..."
    bash scripts/linux/instalar_docker.sh || { echo "ERROR: no se pudo instalar Docker"; exit 1; }
  fi
  sudo systemctl enable --now docker >/dev/null 2>&1 || true
  if docker info >/dev/null 2>&1; then
    MOTOR=(docker)
  else
    MOTOR=(sudo -E docker)   # -E: conserva CORE_IP, EDGE_IP, etc. (sudo las borra sin -E)
    echo "(se usa 'sudo docker' hasta que cierres sesión y vuelvas a entrar)"
  fi
  until "${MOTOR[@]}" info >/dev/null 2>&1; do echo "esperando a Docker..."; sleep 5; done
  DC=("${MOTOR[@]}" compose)
}

preparar_podman() {
  if podman info >/dev/null 2>&1; then MOTOR=(podman); else MOTOR=(sudo -E podman); fi
  if command -v podman-compose >/dev/null 2>&1; then
    DC=(podman-compose)
  elif "${MOTOR[@]}" compose version >/dev/null 2>&1; then
    DC=("${MOTOR[@]}" compose)
  else
    asegurar_paquetes podman-compose
    DC=(podman-compose)
  fi
  [ "${MOTOR[0]}" = sudo ] && [ "${DC[0]}" = podman-compose ] && DC=(sudo -E podman-compose)
  # Podman 3.x (Ubuntu 22.04) necesita este complemento para que los contenedores se encuentren por nombre
  if podman --version | grep -qE 'version 3\.'; then
    asegurar_paquetes golang-github-containernetworking-plugin-dnsname || true
  fi
}

preparar_motor() {
  if es_podman; then preparar_podman; else preparar_docker; fi
  echo "Motor: ${MOTOR[*]}  |  Compose: ${DC[*]}"
}

# Compatibilidad con los scripts anteriores
esperar_docker() { preparar_motor; }

# Registra las características del equipo la primera vez que se usa con un papel
registrar_specs() {  # registrar_specs PAPEL
  [ -f "specs_$1.txt" ] || bash scripts/linux/specs.sh "$1"
}

# Archivos del núcleo. En el servidor, si existe la red del túnel (isolated_cf_net u otra en CF_NET),
# se suma compose-core-cf.yml para que el contenedor del túnel llegue a la base y al broker por nombre.
archivos_nucleo() {  # archivos_nucleo nucleo|servidor  -> deja el arreglo NUCLEO_F con los -f
  NUCLEO_F=(-f deploy/p2/compose-core.yml)
  if [ "$1" = servidor ]; then
    if "${MOTOR[@]}" network exists "${CF_NET:-isolated_cf_net}" >/dev/null 2>&1; then
      NUCLEO_F+=(-f deploy/p2/compose-core-cf.yml)
      echo "Red del túnel '${CF_NET:-isolated_cf_net}' encontrada: la base y el broker se unen a ella (p2-db, p2-mqtt)."
    else
      echo "AVISO: no existe la red '${CF_NET:-isolated_cf_net}'; las rutas del túnel deberán usar la IP del servidor."
    fi
  fi
}

# Levanta el núcleo esperando a que la base de datos acepte conexiones
# (no depende de "condition: service_healthy", que podman-compose antiguo ignora)
levantar_nucleo() {  # levantar_nucleo nucleo|servidor
  local n=0
  archivos_nucleo "${1:-nucleo}"
  if sudo ss -ltnp | grep -E ':(1883|1885|5432)\b'; then
    echo "AVISO: hay servicios usando esos puertos; si no son de P2, detenlos y vuelve a correr el script."
  fi
  "${DC[@]}" "${NUCLEO_F[@]}" down
  "${DC[@]}" "${NUCLEO_F[@]}" build || return 1
  "${DC[@]}" "${NUCLEO_F[@]}" up -d db core-broker || return 1
  echo "Esperando a la base de datos..."
  until "${DC[@]}" "${NUCLEO_F[@]}" exec -T db pg_isready -h 127.0.0.1 -U tb >/dev/null 2>&1; do
    n=$((n + 1)); [ "$n" -ge 60 ] && { echo "AVISO: la base de datos tarda; se continúa de todos modos"; break; }
    sleep 3
  done
  "${DC[@]}" "${NUCLEO_F[@]}" up -d || return 1
  sleep 15
  "${DC[@]}" "${NUCLEO_F[@]}" ps
}

# --- Red -----------------------------------------------------------------------------------

puerto_abierto() {  # puerto_abierto HOST PUERTO
  timeout 3 bash -c "</dev/tcp/$1/$2" 2>/dev/null
}

esperar_puerto() {  # esperar_puerto HOST PUERTO [segundos]
  local n=0 max=${3:-60}
  until puerto_abierto "$1" "$2"; do
    n=$((n + 1)); if [ "$n" -ge "$max" ]; then echo "ERROR: $1:$2 no responde"; return 1; fi
    sleep 1
  done
  echo "$1:$2 abierto"
}

abrir_tunel() {  # abrir_tunel NOMBRE_PUBLICO PUERTO_LOCAL
  asegurar_cloudflared
  nohup cloudflared access tcp --hostname "$1" --url "0.0.0.0:$2" > "cloudflared_$2.log" 2>&1 &
  echo "túnel $1 -> localhost:$2 (registro en cloudflared_$2.log)"
  esperar_puerto 127.0.0.1 "$2" 60 || { echo "Revisa cloudflared_$2.log; si pide iniciar sesión, abre el enlace que aparece."; return 1; }
}

cerrar_tuneles() {
  pkill -f "cloudflared access tcp" && echo "túneles cerrados" || true
}

mi_ip() { hostname -I | awk '{print $1}'; }
