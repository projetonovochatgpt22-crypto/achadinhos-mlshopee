#!/usr/bin/env bash
# Instala o Robô de Achadinhos em um servidor Ubuntu/Debian (Oracle Cloud, Google Cloud, VPS).
# Uso (no terminal do navegador do provedor, pelo celular):
#   curl -fsSL https://raw.githubusercontent.com/projetonovochatgpt22-crypto/achadinhos-mlshopee/main/scripts/instalar-servidor.sh | bash
# Repositório privado? Rode antes:  export REPO_URL=https://<SEU_TOKEN_LEITURA>@github.com/projetonovochatgpt22-crypto/achadinhos-mlshopee.git
set -euo pipefail
REPO_URL="${REPO_URL:-https://github.com/projetonovochatgpt22-crypto/achadinhos-mlshopee.git}"
PASTA="${PASTA:-$HOME/achadinhos-mlshopee}"

echo "==> 1/5 Docker"
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sudo sh
fi
sudo usermod -aG docker "$USER" || true

echo "==> 2/5 Código"
if [ -d "$PASTA/.git" ]; then git -C "$PASTA" pull --ff-only; else git clone "$REPO_URL" "$PASTA"; fi
cd "$PASTA"
mkdir -p dados

echo "==> 3/5 Senha do painel e endereço HTTPS"
if ! grep -qs '^PAINEL_SENHA=' dados/.env; then
  SENHA="$(tr -dc 'A-Za-z0-9' </dev/urandom | head -c 20)"
  echo "PAINEL_SENHA=$SENHA" >> dados/.env
  chmod 600 dados/.env
else
  SENHA="(mantida a senha já existente em dados/.env)"
fi
if ! grep -qs '^DOMINIO=' .env; then
  IP="$(curl -fsS https://api.ipify.org)"
  echo "DOMINIO=${DOMINIO:-$IP.sslip.io}" > .env
fi
DOMINIO_FINAL="$(grep '^DOMINIO=' .env | cut -d= -f2)"

echo "==> 4/5 Firewall do sistema (portas 80 e 443)"
if command -v iptables >/dev/null; then
  for p in 80 443; do
    sudo iptables -C INPUT -p tcp --dport $p -j ACCEPT 2>/dev/null || sudo iptables -I INPUT 1 -p tcp --dport $p -j ACCEPT
  done
  if command -v netfilter-persistent >/dev/null; then sudo netfilter-persistent save || true; fi
fi

echo "==> 5/5 Subindo o robô"
sudo docker compose --profile https up -d --build

echo
echo "============================================================"
echo " Pronto! Painel: https://$DOMINIO_FINAL"
echo " Usuário: qualquer   Senha: $SENHA"
echo " Guarde a senha. (Ela fica em $PASTA/dados/.env)"
echo " Se não abrir: libere as portas 80 e 443 no firewall do provedor (veja docs/IMPLANTACAO.md)."
echo "============================================================"
