# Guía de ejecución en la computadora portátil: P1, P1-cog, E5, selección de modelos y RTT

Esta guía repite las pruebas que se ejecutaron en la computadora portátil con Windows (Tabla 3.10 de la tesis). La prueba P2 en equipos Linux tiene su propia guía, `GUIA_P2_LINUX.md`.

## 1. Requisitos

- Windows 10 u 11 con **Docker Desktop** (contenedores Linux, WSL 2) y **Ollama**.
- Tarjeta gráfica NVIDIA con controlador actualizado (la tesis usó una RTX 3060 de 6 GB).
- Python 3.10 o posterior.
- El repositorio descomprimido en una carpeta, por ejemplo `testbed`.

Antes de empezar, abre Docker Desktop y espera a que diga «Engine running»; abre también Ollama.

## 2. Ejecución completa con un solo script (unas 2.5 h)

Abre PowerShell en la raíz del repositorio y ejecuta:

```
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\windows\campana_laptop.ps1
```

El script registra todo en `corrida_campana_laptop.txt` y hace, en orden:

1. Especificaciones del equipo (`specs_laptop.txt`) y de los modelos (`results\E5\specs_modelos.txt`).
2. Entorno de Python (`.venv`) y descarga de qwen2.5:3b, llama3.1:8b y qwen3:4b.
3. Arquitectura por capas en contenedores.
4. **P1**, portabilidad: 10 corridas de 20 s con 100 sensores (`results\P1`).
5. **P1-cog**, coexistencia: P1 con el supervisor cognitivo activo, con qwen2.5:3b y llama3.1:8b (`results\P1_cog\<modelo>`), incluido `ollama_ps.txt`, que indica si el modelo cupo en la tarjeta gráfica.
6. **E5**: 100 fallas por modelo con 100 sensores activos (`results\E5\v2_<modelo>_load`).
7. **Selección de modelos**: qwen3:4b con el razonamiento desactivado (100 fallas) y activado (3 fallas, solo para medir el tiempo) (`results\E5\qwen3_4b_load` y `results\E5\qwen3_4b_think_load`).
8. **RTT**: tiempo de ida y vuelta hacia regiones de nube (`results\RTT`).

Los archivos de resultados se abren en modo de agregar: si repites la campaña, mueve antes la carpeta `results` a otro lugar.

## 3. Ejecución por partes

Con la arquitectura levantada:

```
python -m venv .venv
.venv\Scripts\python.exe -m pip install paho-mqtt==2.1.0
while (-not (docker info 2>$null)) { Start-Sleep -Seconds 5 }
docker compose -f deploy/docker-compose.yml down
docker compose -f deploy/docker-compose.yml build
docker compose -f deploy/docker-compose.yml build loadgen
docker compose -f deploy/docker-compose.yml up -d
Start-Sleep -Seconds 30
```

| Prueba | Comando | Duración |
|---|---|---|
| P1 | `docker compose -f deploy/docker-compose.yml run --rm loadgen` | 5 min |
| P1-cog | `.venv\Scripts\python.exe -m tb.coexist --model qwen2.5:3b --reps 10` (y lo mismo con `llama3.1:8b`) | 6 min por modelo |
| E5 | `.venv\Scripts\python.exe -m tb.e5_cognitive --model qwen2.5:3b --trials 20 --load --out results\E5\v2_qwen2.5_3b_load` (y lo mismo con `llama3.1:8b`) | 25 min por modelo |
| qwen3:4b sin razonamiento | `.venv\Scripts\python.exe -m tb.e5_cognitive --model qwen3:4b --trials 20 --load --think off --out results\E5\qwen3_4b_load` | 1.5 h |
| qwen3:4b con razonamiento | `.venv\Scripts\python.exe -m tb.e5_cognitive --model qwen3:4b --trials 1 --max-trials 3 --load --think on --out results\E5\qwen3_4b_think_load` | 10 min como máximo |
| RTT | `.venv\Scripts\python.exe -m tb.rtt --n 30 --out results\RTT` | 3 min |

Al terminar: `docker compose -f deploy/docker-compose.yml down`.

`scripts\windows\correr_P1cog_y_qwen3.ps1` agrupa solo P1-cog y la prueba corta de qwen3:4b.

## 4. Qué se ve en pantalla

- P1 y P1-cog: una línea por corrida, por ejemplo `40 / 40 stored 2302 / 2302` (alertas atendidas y telemetría guardada).
- E5: `waiting for a healthy stack...` seguido de un número, `model ... loaded in ...`, `sensor fleet running: ...` y una línea por falla con `rule: True/False  llm: True/False` y el tiempo de respuesta.

## 5. Análisis

```
.venv\Scripts\python.exe -m pip install pandas numpy scipy statsmodels
.venv\Scripts\python.exe analysis\e5_models.py
```

Genera en `results\analysis` las tablas de E5 (`E5_models.csv`, con la causa calificada por equivalencia según `analysis\e5_grading.py`), las alertas durante cada falla (`E5_alerts_during_faults.csv`) y P1-cog (`P1_cog.csv`).

## 6. Si algo falla

- **`failed to connect to the docker API ... dockerDesktopLinuxEngine`**: Docker Desktop no está abierto. Ábrelo, espera a «Engine running» y repite desde `docker compose ... down`.
- **`waiting for a healthy stack... None`**: algún contenedor quedó detenido o en pausa. Ejecuta `down`, `build loadgen` y `up -d`, y vuelve a empezar la prueba.
- **Ctrl+C no detiene todo el bloque**: PowerShell sigue con la línea siguiente. Cierra la ventana, abre otra y empieza con `docker compose -f deploy/docker-compose.yml down`.
- **`unrecognized arguments`** (por ejemplo `--stop-file` o `--max-trials`): el código o la imagen son de una versión anterior. Copia el código nuevo y ejecuta `docker compose -f deploy/docker-compose.yml build loadgen`.
- **`Pool overlaps with other one on this address space`**: otra red de Docker usa el mismo rango. Ejecuta `docker network prune` y repite.
- **`Out-File ... No se puede encontrar una parte de la ruta`**: la carpeta de resultados no existe porque la prueba no arrancó; revisa el error anterior.
- **El modelo tarda más de 60 s por respuesta**: revisa con `ollama ps` si cupo en la tarjeta gráfica (columna PROCESSOR).
