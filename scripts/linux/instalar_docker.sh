#!/usr/bin/env bash
# Instala Docker Engine en Linux Mint o Ubuntu, solo si falta (cloudflared se instala aparte,
# solo en el borde y el hogar, desde comun.sh).
# Los scripts de P2 lo llaman solos; no hace falta correrlo a mano.
# En un equipo que ya tiene Podman (el servidor) no instala nada.
# Uso: bash scripts/linux/instalar_docker.sh
set -e
if command -v podman >/dev/null 2>&1 && ! command -v docker >/dev/null 2>&1 && [ "${MOTOR_P2:-}" != docker ]; then
  echo "Este equipo usa Podman; no se instala Docker."
  exit 0
fi
if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  sudo apt-get update
  sudo apt-get install -y ca-certificates curl unzip zip
  sudo install -m 0755 -d /etc/apt/keyrings
  sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}") stable" | sudo tee /etc/apt/sources.list.d/docker.list
  sudo apt-get update
  sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
  sudo systemctl enable --now docker
  sudo usermod -aG docker "$USER"
  echo "Docker instalado. Hasta que cierres sesión y vuelvas a entrar, los scripts usarán 'sudo docker'."
else
  echo "Docker ya está instalado."
fi
