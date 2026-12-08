"""Prometheus metrics for Document Upload, OCR Pages, Extractions, Retries, and AI Cost."""

from prometheus_client import Counter, Histogram

UPLOADS_TOTAL = Counter(
    "docflow_uploads_total",
    "Total documents uploaded into ingestion pipeline",
    ["doc_type", "status"],
)

EXTRACTIONS_TOTAL = Counter(
    "docflow_extractions_total",
    "Completed document extractions partitioned by status",
    ["doc_type", "status"],
)

WORKER_RETRIES_TOTAL = Counter(
    "docflow_worker_retries_total",
    "Transient processing retries performed before completion or failure",
    ["stage"],
)

AI_COST_USD_TOTAL = Counter(
    "docflow_ai_cost_usd_total",
    "Total LLM extraction spend routed through Chặng 1 AegisGate",
    ["doc_type"],
)

PROCESSING_DURATION_SECONDS = Histogram(
    "docflow_processing_duration_seconds",
    "End-to-end document rendering, OCR, extraction, and grounding duration",
    ["doc_type"],
)
