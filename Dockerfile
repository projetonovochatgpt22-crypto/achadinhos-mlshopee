FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY robo ./robo
COPY run.py .
ENV ROBO_HOST=0.0.0.0 ROBO_PORTA=8000 ROBO_DADOS=/app/dados ROBO_ENV_FILE=/app/dados/.env PYTHONUNBUFFERED=1
VOLUME /app/dados
EXPOSE 8000
CMD ["python", "run.py"]
