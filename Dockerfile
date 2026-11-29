FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY robo ./robo
COPY run.py .
# Dados (SQLite, logs) e credenciais salvas pelo painel ficam em /app/dados -> monte um volume persistente aqui.
ENV ROBO_HOST=0.0.0.0 ROBO_PORTA=8000 ROBO_DADOS=/app/dados ROBO_ENV_FILE=/app/dados/.env \
    PYTHONUNBUFFERED=1 TZ=America/Sao_Paulo
RUN mkdir -p /app/dados
EXPOSE 8000
HEALTHCHECK --interval=60s --timeout=10s --start-period=30s --retries=3 \
  CMD python -c "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:%s/saude'%(os.environ.get('PORT') or os.environ['ROBO_PORTA']),timeout=8)"
CMD ["python", "run.py"]
