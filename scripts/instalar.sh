#!/usr/bin/env sh
set -e
cd "$(dirname "$0")/.."
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
echo "Instalado! Use ./scripts/iniciar.sh (primeiro plano) ou ./scripts/iniciar.sh -d (segundo plano)"
