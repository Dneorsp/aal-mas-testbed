# Campaña completa en la computadora portátil con Windows: especificaciones, P1, P1-cog, E5,
# selección de modelos (qwen3:4b) y tiempo de ida y vuelta hacia la nube.
# Uso: abre PowerShell en la raíz del repositorio, con Docker Desktop y Ollama abiertos, y ejecuta
#   Set-ExecutionPolicy -Scope Process Bypass
#   .\scripts\windows\campana_laptop.ps1
# Duración aproximada: 2.5 h. Los resultados nuevos se agregan a los archivos existentes; si quieres
# repetir desde cero, mueve antes la carpeta results a otro lugar.
Set-Location (Join-Path $PSScriptRoot "..\..")
Start-Transcript -Path .\corrida_campana_laptop.txt

# 0. Especificaciones del equipo (sin nombres ni direcciones)
$f = "specs_laptop.txt"
Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version | Out-File $f
Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer, Model, @{n='RAM_GB';e={[math]::Round($_.TotalPhysicalMemory/1GB,1)}} | Out-File -Append $f
Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors | Out-File -Append $f
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv | Out-File -Append $f
docker version | Out-File -Append $f
ollama -v | Out-File -Append $f

# 1. Entorno de Python y modelos
python -m venv .venv
.venv\Scripts\python.exe -m pip install paho-mqtt==2.1.0
ollama pull qwen2.5:3b
ollama pull llama3.1:8b
ollama pull qwen3:4b
ollama show qwen2.5:3b | Out-File results\E5\specs_modelos.txt
ollama show llama3.1:8b | Out-File -Append results\E5\specs_modelos.txt
ollama show qwen3:4b | Out-File -Append results\E5\specs_modelos.txt

# 2. Arquitectura por capas
while (-not (docker info 2>$null)) { Start-Sleep -Seconds 5 }
docker compose -f deploy/docker-compose.yml down
docker compose -f deploy/docker-compose.yml build
docker compose -f deploy/docker-compose.yml build loadgen
docker compose -f deploy/docker-compose.yml up -d
Start-Sleep -Seconds 30
docker compose -f deploy/docker-compose.yml ps

# 3. P1: portabilidad (10 corridas, unos 5 min)
docker compose -f deploy/docker-compose.yml run --rm loadgen

# 4. P1-cog: coexistencia con cada modelo (unos 6 min por modelo)
foreach ($m in @("qwen2.5:3b", "llama3.1:8b")) {
  $d = "results\P1_cog\" + $m.Replace(":", "_")
  New-Item -ItemType Directory -Force $d | Out-Null
  $j = Start-Job { Start-Sleep -Seconds 90; ollama ps }
  .venv\Scripts\python.exe -m tb.coexist --model $m --reps 10
  Receive-Job $j -Wait | Out-File "$d\ollama_ps.txt"
}

# 5. E5: 100 fallas por modelo con 100 sensores activos (unos 25 min por modelo)
.venv\Scripts\python.exe -m tb.e5_cognitive --model qwen2.5:3b --trials 20 --load --out results\E5\v2_qwen2.5_3b_load
.venv\Scripts\python.exe -m tb.e5_cognitive --model llama3.1:8b --trials 20 --load --out results\E5\v2_llama3.1_8b_load

# 6. Selección de modelos: qwen3:4b sin razonamiento (100 fallas) y con razonamiento (3 fallas)
.venv\Scripts\python.exe -m tb.e5_cognitive --model qwen3:4b --trials 20 --load --think off --out results\E5\qwen3_4b_load
New-Item -ItemType Directory -Force results\E5\qwen3_4b_think_load | Out-Null
$j = Start-Job { Start-Sleep -Seconds 90; ollama ps }
.venv\Scripts\python.exe -m tb.e5_cognitive --model qwen3:4b --trials 1 --max-trials 3 --load --think on --out results\E5\qwen3_4b_think_load
Receive-Job $j -Wait | Out-File results\E5\qwen3_4b_think_load\ollama_ps.txt

docker compose -f deploy/docker-compose.yml down

# 7. Tiempo de ida y vuelta hacia regiones de nube (unos 3 min)
.venv\Scripts\python.exe -m tb.rtt --n 30 --out results\RTT

Stop-Transcript
