#!/usr/bin/env bash
# Campaña experimental principal en Linux (sección A.1 de la tesis): E1, E2, E3, E4, E2R, S1 y E6.
# Requisitos: Python 3.10+, Mosquitto 2.0, PostgreSQL 16 y al menos dos núcleos de procesador.
# Uso, desde cualquier carpeta:
#   bash scripts/linux/campana_linux.sh            # prepara el equipo y corre todo (unas 11 h)
#   bash scripts/linux/campana_linux.sh E1 E3      # solo los experimentos indicados
# La salida queda en corrida_campana_linux_<fecha>.txt y los datos en results/<experimento>.
# Si el paquete de análisis está en la misma carpeta, al final se generan las tablas y figuras.
# Los archivos runs.jsonl se abren en modo de agregar: para repetir desde cero, mueve antes results/.
set -u
cd "$(dirname "$0")/../.."
REGISTRO="corrida_campana_linux_$(date +%Y%m%d_%H%M).txt"
exec > >(tee -a "$REGISTRO") 2>&1
echo "== campana_linux.sh $(date '+%Y-%m-%d %H:%M:%S') =="

# 1. Dependencias del sistema y de Python
sudo apt-get update -qq
sudo apt-get install -y mosquitto postgresql python3-venv util-linux
python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt

# 2. Usuario y base de datos del almacén (se ignora el error si ya existen)
sudo -u postgres psql -c "CREATE USER tb WITH PASSWORD 'tb' SUPERUSER;" 2>/dev/null || true
sudo -u postgres psql -c "CREATE DATABASE tb OWNER tb;" 2>/dev/null || true

# 3. Los experimentos levantan sus propios intermediarios
sudo systemctl stop mosquitto 2>/dev/null || true

# 4. Experimentos, con las repeticiones de la tesis
declare -A REPS=([E1]=30 [E2]=10 [E3]=30 [E4]=30 [E2R]=10 [S1]=10 [E6]=10)
EXPS=("$@"); [ ${#EXPS[@]} -eq 0 ] && EXPS=(E1 E2 E3 E4 E2R S1 E6)
for e in "${EXPS[@]}"; do
  [ -n "${REPS[$e]:-}" ] || { echo "Experimento desconocido: $e"; exit 1; }
  echo "-- $e: ${REPS[$e]} repeticiones por condición ($(date '+%H:%M'))"
  .venv/bin/python -m tb.experiments "$e" --reps "${REPS[$e]}" --out "results/$e" || echo "AVISO: $e terminó con error"
done

# 5. Análisis (si está el paquete de análisis en esta misma carpeta)
if [ -f scripts/linux/analisis.sh ]; then bash scripts/linux/analisis.sh; else echo "Datos en results/. Para analizarlos, agrega el paquete de análisis y corre scripts/linux/analisis.sh"; fi
echo "== fin $(date '+%Y-%m-%d %H:%M:%S') =="
