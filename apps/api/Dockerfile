FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY packages/docflow_core /app/packages/docflow_core
COPY apps/api /app/apps/api

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir /app/packages/docflow_core /app/apps/api \
    && useradd -u 10001 -m appuser \
    && chown -R appuser:appuser /app

USER appuser
WORKDIR /app/apps/api
EXPOSE 8000
CMD ["uvicorn", "docflow_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
