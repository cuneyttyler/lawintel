# The backend image: the same code runs the API (the default command), the
# Celery worker and the scheduler; deploy/docker-compose.yml starts one
# container of each from it.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=config.settings.production \
    # The embedding model is downloaded on first use; keep it on a volume.
    HF_HOME=/data/hf

WORKDIR /app

# The pinned torch on PyPI bundles CUDA libraries on Linux (several GB).
# Nothing here uses a GPU, so the CPU-only build is installed first and the
# pin in requirements.txt is then already satisfied.
COPY requirements.txt .
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.13.0 \
    && pip install --no-cache-dir -r requirements.txt

COPY . .

RUN useradd --system --uid 1000 --home /app app \
    && mkdir -p /data/hf /app/media /app/staticfiles \
    && chown -R app /data /app/media /app/staticfiles
USER app

EXPOSE 8000
ENTRYPOINT ["sh", "/app/docker-entrypoint.sh"]
# WEB_CONCURRENCY sets the number of worker processes (uvicorn reads it).
CMD ["uvicorn", "config.asgi:application", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
