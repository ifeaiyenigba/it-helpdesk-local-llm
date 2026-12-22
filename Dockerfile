FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=8080 \
    DATA_DIR=/data \
    OLLAMA_MODEL=qwen2.5:0.5b \
    OLLAMA_URL=http://ollama:11434

WORKDIR /app
COPY app.py VERSION ./
COPY segno ./segno
RUN useradd --create-home --uid 10001 ticketing \
    && mkdir -p /data/attachments /backups \
    && chown -R ticketing:ticketing /app /data /backups
USER ticketing
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=3)"
CMD ["python", "app.py"]
