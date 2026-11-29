#!/usr/bin/env bash
# Atualiza o robô no servidor com a última versão do GitHub, sem perder dados (pasta dados/).
set -euo pipefail
cd "${PASTA:-$HOME/achadinhos-mlshopee}"
git pull --ff-only
sudo docker compose --profile https up -d --build
sudo docker compose ps
