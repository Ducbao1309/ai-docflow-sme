FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 libgl1 \
    && rm -rf /var/lib/apt/lists/*

COPY packages/docflow_core /app/packages/docflow_core
COPY apps/worker /app/apps/worker

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir /app/packages/docflow_core /app/apps/worker \
    && useradd -u 10001 -m appuser \
    && chown -R appuser:appuser /app

USER appuser
WORKDIR /app/apps/worker
CMD ["arq", "docflow_worker.main.WorkerSettings"]
