#!/usr/bin/env sh
cd "$(dirname "$0")/.."
if [ "$1" = "-d" ]; then
  mkdir -p dados
  nohup .venv/bin/python run.py > dados/saida.log 2>&1 &
  sleep 2; echo "Robô em segundo plano. Painel: http://127.0.0.1:${ROBO_PORTA:-8000}  | parar: ./scripts/parar.sh"
else
  exec .venv/bin/python run.py
fi
