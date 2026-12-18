# Ejecuciones del banco de pruebas

Este documento reúne todas las ejecuciones de la tesis: qué se corrió, en qué equipo, con qué script o comando, cuántas corridas, dónde quedan los datos y qué tabla o figura de la tesis producen. Complementa el Anexo A de la tesis (guía de replicación) y las guías detalladas `GUIA_EJECUCION.md` (computadora portátil) y `GUIA_P2_LINUX.md` (red real).

Todos los comandos se ejecutan desde la carpeta raíz, `aal-mas-testbed/`. Los scripts de ejecución vienen en el paquete de arquitectura; los datos de la tesis, en `aal-mas-datos`; y los scripts de análisis, en `aal-mas-analisis`. Los tres se descomprimen en la misma carpeta.

## 1. Resumen

| ID | Propiedad o propósito | Equipo | Script | Corridas | Duración aprox. | Datos | Resultados en la tesis |
|---|---|---|---|---|---|---|---|
| E1 | Reactividad | Linux (servidor del banco) | `scripts/linux/campana_linux.sh E1` | 12 condiciones × 30 = 360 | 3.7 h | `results/E1` | Tabla 4.2; Figuras 4.1 y 4.2 |
| E2 | Escalabilidad | Linux | `scripts/linux/campana_linux.sh E2` | 15 × 10 = 150 | 1.5 h | `results/E2` | Tabla 4.3; Figura 4.3 |
| E2R | Consumo de recursos | Linux | `scripts/linux/campana_linux.sh E2R` | 9 × 10 = 90 | 0.9 h | `results/E2R` | Tabla 4.4; Figura 4.4 |
| E3 | Autonomía (corte del enlace) | Linux | `scripts/linux/campana_linux.sh E3` | 2 × 30 = 60 | 0.7 h | `results/E3` | Tabla 4.5; Figura 4.5 |
| E4 | Proactividad (supervisión y relevo) | Linux | `scripts/linux/campana_linux.sh E4` | 9 × 30 = 270 | 3.1 h | `results/E4` | Tabla 4.6; Figura 4.6 |
| S1 | Sensibilidad al retardo de la nube | Linux | `scripts/linux/campana_linux.sh S1` | 5 × 10 = 50 | 0.4 h | `results/S1` | Tabla 4.7; Figura 4.7 |
| E6 | Ubicación del núcleo | Linux | `scripts/linux/campana_linux.sh E6` | 7 × 10 = 70 | 0.8 h | `results/E6` | Tablas 4.8 y 4.9 |
| P1 | Portabilidad en contenedores | Portátil con Windows y Docker Desktop | `scripts/windows/campana_laptop.ps1` | 10 | 5 min | `results/P1` | Tabla 4.10 |
| P1-cog | Coexistencia con el supervisor cognitivo | Portátil con tarjeta gráfica y Ollama | `scripts/windows/campana_laptop.ps1` | 2 modelos × 10 = 20 | 6 min por modelo | `results/P1_cog` | Tabla 4.14 |
| E5 | Extensión cognitiva | Portátil con tarjeta gráfica y Ollama | `scripts/windows/campana_laptop.ps1` | 5 fallas × 20 × 2 modelos = 200 | 25 min por modelo | `results/E5` | Tablas 4.12 y 4.13 |
| E5, selección | Selección de modelos (qwen3:4b) | Portátil | `scripts/windows/campana_laptop.ps1` | 100 + 3 | 1.5 h + 10 min | `results/E5/qwen3_4b_*` | Sección 4.9 y Anexo A.6 |
| RTT | Tiempo de ida y vuelta hacia la nube | Equipo del hogar | `scripts/windows/campana_laptop.ps1` o `python -m tb.rtt` | 30 por región | 3 min | `results/RTT` | Tabla 3.11 |
| P2 | Operación en red real, fases A y B | Tres equipos Linux y un servidor remoto | `scripts/linux/p2a_*.sh`, `scripts/linux/p2b_*.sh` | 5 condiciones × 10 × 2 fases = 100 | 30 min (A) y 40 min (B) | `results/P2` | Tabla 4.11 |
| Análisis (paquete `aal-mas-analisis`) | Tablas y figuras del Capítulo IV | Cualquiera con Python | `scripts/linux/analisis.sh` o `scripts/windows/analisis.ps1` | — | 2 min | `results/analysis` | Capítulo IV |

La campaña en Linux suma 1 050 corridas: 840 de E1 a E4 y 210 de E2R, S1 y E6. Ninguna corrida tuvo errores, tampoco en P1, P2, E5 y P1-cog (Tabla 4.1 de la tesis). El orden de las condiciones se aleatoriza con una semilla fija (2026), de modo que dos ejecuciones siguen el mismo orden.

## 2. Equipos y preparación

| Equipo | Qué ejecuta | Preparación |
|---|---|---|
| Linux con al menos dos núcleos | E1, E2, E2R, E3, E4, S1 y E6 | `campana_linux.sh` instala Mosquitto, PostgreSQL y el entorno de Python, y crea la base de datos `tb`; si el paquete de análisis está presente, al final genera las tablas |
| Portátil con Windows, Docker Desktop, tarjeta gráfica NVIDIA y Ollama | P1, P1-cog, E5, selección de modelos y RTT | Abrir Docker Desktop y Ollama; `campana_laptop.ps1` crea el entorno de Python y descarga los modelos |
| Tres equipos Linux (núcleo, borde y hogar) y un servidor remoto | P2 | `bash scripts/linux/preparar_equipo.sh PAPEL` en cada equipo; ver `GUIA_P2_LINUX.md` |

Las características de los equipos usados están en la Tabla 3.10 de la tesis y, para P2, en `results/P2/specs`.

## 3. Campaña principal en Linux (E1 a E4, E2R, S1 y E6)

Todo con un solo script, que registra la salida en `corrida_campana_linux_<fecha>.txt`:

```
bash scripts/linux/campana_linux.sh            # todos los experimentos y el análisis (unas 11 h)
bash scripts/linux/campana_linux.sh E1 E3      # solo los indicados
```

Comandos equivalentes, uno por experimento:

```
python -m tb.experiments E1  --reps 30 --out results/E1
python -m tb.experiments E2  --reps 10 --out results/E2
python -m tb.experiments E3  --reps 30 --out results/E3
python -m tb.experiments E4  --reps 30 --out results/E4
python -m tb.experiments E2R --reps 10 --out results/E2R
python -m tb.experiments S1  --reps 10 --out results/S1
python -m tb.experiments E6  --reps 10 --out results/E6
```

`tb/queue.py` permite correr E1 a E4 por bloques y reanudar la campaña si se interrumpe (`python -m tb.queue MINUTOS`).

Condiciones de cada experimento (definidas en `tb/experiments.py`):

| ID | Condiciones | Duración de la medición |
|---|---|---|
| E1 | Monolítico, por capas y nube × 10, 100, 500 y 1 000 sensores a 1 msg/s | 20 s |
| E2 | Monolítico, por capas y nube × 1 000 sensores a 1, 2, 4, 6 y 8 msg/s (1 000 a 8 000 msg/s) | 20 s |
| E2R | Monolítico, por capas y nube × 1 000, 4 000 y 8 000 msg/s, con medición de procesador y memoria | 20 s |
| E3 | Por capas y nube, 100 sensores, corte del enlace del segundo 6 al 14 | 24 s |
| E4 | Monolito sin supervisión y con supervisor; agente reactivo caído sin supervisión, con supervisor y con relevo de rol; agente reactivo bloqueado con supervisor y con relevo de rol; almacenamiento caído sin supervisión y con supervisor. Falla en el segundo 6 | 24 s |
| S1 | Nube con 5, 10, 20 y 40 ms por sentido, y por capas como referencia | 20 s |
| E6 | Por capas, núcleo en la nube y todo en la nube × 100 y 1 000 sensores, y núcleo en la nube con corte del enlace | 24 s |

Cada corrida escribe una línea en `results/<ID>/runs.jsonl` y sus archivos `*.events.csv` (latencia de cada alerta), `*.summary.json` y, según el despliegue, `*.sup.csv` (supervisores) y `*.resources.csv` (recursos).

## 4. Computadora portátil con Windows (P1, P1-cog, E5, selección de modelos y RTT)

Todo con un solo script, en PowerShell, que registra la salida en `corrida_campana_laptop.txt` (unas 2.5 h):

```
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\windows\campana_laptop.ps1
```

Comandos equivalentes, con la arquitectura levantada (`docker compose -f deploy/docker-compose.yml up -d --build`):

| ID | Comando | Datos |
|---|---|---|
| P1 | `docker compose -f deploy/docker-compose.yml run --rm loadgen` | `results/P1` |
| P1-cog | `python -m tb.coexist --model qwen2.5:3b --reps 10` y lo mismo con `llama3.1:8b` | `results/P1_cog/<modelo>` |
| E5 | `python -m tb.e5_cognitive --model qwen2.5:3b --trials 20 --load --out results/E5/v2_qwen2.5_3b_load` y lo mismo con `llama3.1:8b` | `results/E5/v2_<modelo>_load` |
| qwen3:4b sin razonamiento | `python -m tb.e5_cognitive --model qwen3:4b --trials 20 --load --think off --out results/E5/qwen3_4b_load` | `results/E5/qwen3_4b_load` |
| qwen3:4b con razonamiento | `python -m tb.e5_cognitive --model qwen3:4b --trials 1 --max-trials 3 --load --think on --out results/E5/qwen3_4b_think_load` | `results/E5/qwen3_4b_think_load` |
| RTT | `python -m tb.rtt --n 30 --out results/RTT` | `results/RTT` |

`scripts/windows/correr_P1cog_y_qwen3.ps1` agrupa solo P1-cog y la prueba corta de qwen3:4b. La solución de problemas está en `GUIA_EJECUCION.md`.

## 5. Red real (P2)

Se ejecuta en tres equipos Linux en la misma red local (fase A) y con el núcleo en un servidor remoto a través de un túnel de Cloudflare (fase B). El orden y los papeles son:

| Fase | Equipo | Script |
|---|---|---|
| Preparación | Cada equipo | `bash scripts/linux/preparar_equipo.sh nucleo` (o `borde`, `hogar`, `servidor`) |
| A | Núcleo | `bash scripts/linux/p2a_nucleo.sh` |
| A | Borde | `bash scripts/linux/p2a_borde.sh IP_DEL_NUCLEO` |
| A | Hogar | `bash scripts/linux/p2a_hogar.sh IP_DEL_BORDE IP_DEL_NUCLEO` (50 corridas) |
| B | Servidor remoto | `bash scripts/linux/p2b_servidor.sh` (sin `sudo`) |
| B | Borde | `bash scripts/linux/p2b_borde.sh DOMINIO` |
| B | Hogar | `bash scripts/linux/p2b_hogar.sh IP_DEL_BORDE DOMINIO` (ida y vuelta al servidor y 50 corridas) |
| Cierre | Cada equipo | `bash scripts/linux/p2_bajar.sh PAPEL`; en el hogar, `bash scripts/linux/p2_empaquetar.sh` |

Condiciones en cada fase: por capas con 100 y 1 000 sensores, nube con 100 y 1 000 sensores, y por capas con corte del enlace (100 sensores).

El hogar escribe los resultados en `results/P2A` y `results/P2B`, y la ida y vuelta al servidor en `results/RTT/rtt_mqtt_*.json`. En este repositorio se archivaron en `results/P2/A`, `results/P2/B` (incluida la ida y vuelta al servidor) y `results/P2/specs` (características de los equipos), como indica el Anexo A de la tesis. `analysis/p2.py` lee cualquiera de las dos ubicaciones.

## 6. Análisis

Requiere el paquete `aal-mas-analisis` y la carpeta `results/`, ya sea la del paquete `aal-mas-datos` o la que generan las corridas propias.

```
bash scripts/linux/analisis.sh          # Linux o macOS
.\scripts\windows\analisis.ps1          # Windows
```

| Script | Lee | Escribe en `results/analysis` | En la tesis |
|---|---|---|---|
| `analysis/analyze.py` | E1, E2, E3, E4 | `E1_*`, `E2_*`, `E3_*`, `E4_*` (corridas, tablas, pruebas y figuras) | Tablas 4.2, 4.3, 4.5 y 4.6; Figuras 4.1 y 4.3; Tabla 4.15 |
| `analysis/extra.py` | E1, E2R, E3, E4, S1, E6 | `E1_box.png`, `E2R_*`, `E3_timeline.png`, `E4_timeline.png`, `S1_*`, `E6_*` | Tablas 4.4, 4.7, 4.8 y 4.9; Figuras 4.2, 4.4 a 4.7 |
| `analysis/figuras_tesis.py` | `E2_runs.csv` | `E2_saturation.png` | Figura 4.3 con los paneles lado a lado, como en la tesis |
| `analysis/e5_models.py` (usa `e5_grading.py`) | E5, P1-cog | `E5_models.csv`, `E5_alerts_during_faults.csv`, `E5_models_summary.json`, `P1_cog.csv` | Tablas 4.12, 4.13 y 4.14 |
| `analysis/e5.py` | P1 | `P1_table.csv` | Tabla 4.10 |
| `analysis/p2.py` | P2 | `P2_table.csv` | Tabla 4.11 |
| `analysis/tablas_tesis.py` | Los CSV anteriores | `tablas_tesis.md` | Tablas 4.2 a 4.8 y 4.11, y tablas del Anexo F, con el formato de la tesis |

La Tabla 3.11 (ida y vuelta hacia la nube) se toma directamente de `results/RTT/rtt_*.json`.

Al regenerar el análisis con los datos de este repositorio se obtienen archivos idénticos a los de `results/analysis`, y las tablas de `tablas_tesis.md` coinciden fila por fila con las de la tesis.

En las condiciones de E4 con relevo de rol, la Tabla 4.6 usa solo las corridas en que la instancia afectada ejercía el rol (25 con caída y 23 con bloqueo; sección 4.6). `E4_table.csv` resume las 30 corridas; `tablas_tesis.py` aplica ese criterio.

## 7. Datos que no forman parte del análisis

- `results/pilot`: corridas de prueba del banco antes de la campaña.
- `results/_discarded/E1_v1_reactive_all_topics`: primera versión de E1, en la que el agente reactivo recibía toda la telemetría; se sustituyó por la versión con canal crítico propio.

Ningún script de `analysis/` lee estas carpetas.
