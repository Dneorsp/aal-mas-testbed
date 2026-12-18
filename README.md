# aal-mas-testbed

> Licencia: PolyForm Noncommercial 1.0.0 · Uso académico, de investigación y no comercial

Arquitectura por capas basada en agentes para el monitoreo y la atención de emergencias en el hogar de una persona mayor, con su banco de pruebas, de la tesis doctoral **«Diseño de una arquitectura open source para despliegue de sistemas multiagente de bajo costo enfocados al monitoreo y control de un espacio inteligente para el confort en adultos mayores»**.

- **Autor:** Rafael Santos Pérez
- **Programa:** Doctorado en Ingeniería en Tecnologías Emergentes, Universidad Cristóbal Colón, 2026

## Paquetes

El material se distribuye en tres paquetes independientes. Cada uno se descomprime en una carpeta `aal-mas-testbed/`; si se descomprimen los tres en el mismo lugar, se combinan sin pisarse.

| Paquete | Contenido | Para qué |
|---|---|---|
| `aal-mas-arquitectura` | Agentes, líneas base, banco de pruebas, contenedores, scripts de ejecución y guías | Desplegar la arquitectura y repetir los experimentos |
| `aal-mas-datos` | `results/`: datos crudos de todas las corridas y resultados ya analizados (tablas y figuras) | Consultar o reutilizar los datos de la tesis |
| `aal-mas-analisis` | `analysis/` y los scripts que generan las tablas y figuras de la tesis | Analizar los datos de la tesis o de corridas propias |

## Contenido de este paquete (arquitectura)

| Ruta | Qué contiene |
|---|---|
| `tb/` | Agentes reactivo, de almacenamiento, deliberativo, de interfaz y supervisor; líneas base monolítica y en la nube; banco de pruebas |
| `deploy/` | Dockerfile y docker-compose de la arquitectura por capas; `deploy/p2/` para la operación en red real |
| `scripts/linux/` | Campaña principal (`campana_linux.sh`) y prueba en red real (P2) |
| `scripts/windows/` | Pruebas en la computadora portátil: P1, P1-cog, E5 y RTT |
| `docs/` | [Ejecuciones](docs/EJECUCIONES.md), [formato de los datos](docs/DATOS.md), [guía de la computadora portátil](docs/GUIA_EJECUCION.md) y [guía de P2](docs/GUIA_P2_LINUX.md) |

## Cómo usarlo

| Qué | Dónde | Comando |
|---|---|---|
| Desplegar la arquitectura por capas | Cualquier equipo con Docker | `docker compose -f deploy/docker-compose.yml up -d --build` |
| Campaña principal: E1 a E4, E2R, S1 y E6 (unas 11 h) | Linux con dos núcleos o más | `bash scripts/linux/campana_linux.sh` |
| P1, P1-cog, E5 y RTT (unas 2.5 h) | Windows con Docker Desktop, tarjeta gráfica NVIDIA y Ollama | `.\scripts\windows\campana_laptop.ps1` |
| P2 en red real | Tres equipos Linux y un servidor remoto | Ver [`docs/GUIA_P2_LINUX.md`](docs/GUIA_P2_LINUX.md) |
| Analizar los resultados | Con el paquete de análisis | `bash scripts/linux/analisis.sh` o `.\scripts\windows\analisis.ps1` |

Los experimentos escriben sus datos en `results/`. [`docs/EJECUCIONES.md`](docs/EJECUCIONES.md) detalla cada ejecución. Las dependencias de Python están en `requirements.txt`.

## Cómo citar

Si usas este código o estos datos, cita la tesis:

Santos Pérez, R. (2026). *Diseño de una arquitectura open source para despliegue de sistemas multiagente de bajo costo enfocados al monitoreo y control de un espacio inteligente para el confort en adultos mayores* [Tesis doctoral, Universidad Cristóbal Colón].

## Licencia

Este código se distribuye bajo la licencia [PolyForm Noncommercial 1.0.0](LICENSE).
Puede usarse, estudiarse, modificarse y replicarse con fines académicos, de investigación o personales no comerciales, citando la tesis. El uso comercial requiere autorización del autor.

Copyright (c) 2026 Rafael Santos Pérez
