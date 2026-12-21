FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --system kings \
    && useradd --system --gid kings --home-dir /app kings \
    && mkdir -p /data \
    && chown -R kings:kings /app /data

COPY --chown=kings:kings kings ./kings
COPY --chown=kings:kings README.md .env.example ./
COPY --chown=kings:kings scripts ./scripts
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod 0755 /usr/local/bin/docker-entrypoint.sh

EXPOSE 8080

# A live process is not considered ready until its first scheduled scan completes.
HEALTHCHECK --interval=30s --timeout=5s --start-period=300s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/ready', timeout=4)" || exit 1

ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
CMD ["uvicorn", "kings.app:app", "--host", "0.0.0.0", "--port", "8080"]
