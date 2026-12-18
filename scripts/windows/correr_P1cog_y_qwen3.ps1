# P1-cog con qwen2.5:3b y llama3.1:8b, y prueba corta de qwen3:4b con razonamiento activado
# Uso: con Docker Desktop y Ollama abiertos, desde la raíz del repositorio: .\scripts\windows\correr_P1cog_y_qwen3.ps1
Set-Location (Join-Path $PSScriptRoot "..\..")
Start-Transcript -Path .\corrida_P1cog_qwen3.txt
python -m venv .venv
.venv\Scripts\python.exe -m pip install paho-mqtt==2.1.0
ollama pull qwen2.5:3b
ollama pull llama3.1:8b
ollama pull qwen3:4b

# Espera a que Docker Desktop esté listo
while (-not (docker info 2>$null)) { Start-Sleep -Seconds 5 }
docker compose -f deploy/docker-compose.yml down
docker compose -f deploy/docker-compose.yml build
docker compose -f deploy/docker-compose.yml build loadgen
docker compose -f deploy/docker-compose.yml up -d
Start-Sleep -Seconds 30
docker compose -f deploy/docker-compose.yml ps

# P1-cog con qwen2.5:3b (unos 6 min); a los 90 s se guarda en qué procesador quedó el modelo
New-Item -ItemType Directory -Force results\P1_cog\qwen2.5_3b | Out-Null
$j = Start-Job { Start-Sleep -Seconds 90; ollama ps }
.venv\Scripts\python.exe -m tb.coexist --model qwen2.5:3b --reps 10
Receive-Job $j -Wait | Out-File results\P1_cog\qwen2.5_3b\ollama_ps.txt

# P1-cog con llama3.1:8b (unos 6 min)
New-Item -ItemType Directory -Force results\P1_cog\llama3.1_8b | Out-Null
$j = Start-Job { Start-Sleep -Seconds 90; ollama ps }
.venv\Scripts\python.exe -m tb.coexist --model llama3.1:8b --reps 10
Receive-Job $j -Wait | Out-File results\P1_cog\llama3.1_8b\ollama_ps.txt

# qwen3:4b con razonamiento activado: solo el tiempo de respuesta, 3 ensayos (10 min como máximo)
New-Item -ItemType Directory -Force results\E5\qwen3_4b_think_load | Out-Null
$j = Start-Job { Start-Sleep -Seconds 90; ollama ps }
.venv\Scripts\python.exe -m tb.e5_cognitive --model qwen3:4b --trials 1 --max-trials 3 --load --think on --out results\E5\qwen3_4b_think_load
Receive-Job $j -Wait | Out-File results\E5\qwen3_4b_think_load\ollama_ps.txt

docker compose -f deploy/docker-compose.yml down
Stop-Transcript
Compress-Archive -Path results\P1_cog\qwen2.5_3b, results\P1_cog\llama3.1_8b, results\E5\qwen3_4b_think_load, .\corrida_P1cog_qwen3.txt -DestinationPath resultados_P1cog_qwen3.zip -Force
