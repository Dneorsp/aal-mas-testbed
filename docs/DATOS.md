# Formato de los datos

Los experimentos escriben en `results/`, con una carpeta por experimento o prueba. Los datos de la tesis se distribuyen en el paquete `aal-mas-datos`.

Cada carpeta contiene los datos crudos de un experimento o prueba. Las corridas se describen en `runs.jsonl` (una línea por corrida) y cada corrida tiene sus propios archivos, con el identificador de la corrida como prefijo.

| Carpeta | Contenido |
|---|---|
| `E1`, `E2`, `E2R`, `E3`, `E4`, `S1`, `E6` | Campaña principal en Linux: `runs.jsonl`, `*.events.csv` (latencia de cada alerta), `*.summary.json`, `*.sup.csv` (registros de los supervisores) y, en E2R, `*.resources.csv` |
| `P1` | Portabilidad en contenedores sobre la computadora portátil |
| `P1_cog/<modelo>` | P1 con el supervisor cognitivo activo; `llm_calls.jsonl` registra cada diagnóstico |
| `E5/<campaña>` | Experimento E5 por modelo: `trials.jsonl` (un ensayo por línea) y `load.events.csv` (alertas atendidas durante la campaña); `specs_modelos.txt` describe los modelos |
| `P2/A`, `P2/B` | Red real: fase A (red local) y fase B (núcleo en un servidor remoto); en `P2/B`, la ida y vuelta al servidor (`rtt_mqtt_*.json`) |
| `P2/specs` | Características de los equipos de P2 |
| `RTT` | Tiempo de ida y vuelta hacia regiones de nube pública (Tabla 3.11) |
| `analysis` | Tablas (CSV y JSON) y figuras (PNG) que generan los scripts de `analysis/`; `tablas_tesis.md` reúne las tablas con el formato de la tesis |
| `pilot`, `_discarded` | Corridas previas a la campaña; no forman parte del análisis |

La correspondencia entre cada carpeta, el script que la genera y las tablas de la tesis está en `EJECUCIONES.md`.
