#!/usr/bin/env sh
# Abre o painel para o celular (mesmo Wi-Fi ou Tailscale). Exige senha do painel.
cd "$(dirname "$0")/.."
.venv/bin/python scripts/preparar_celular.py || exit 1
ROBO_HOST=0.0.0.0 exec .venv/bin/python run.py
