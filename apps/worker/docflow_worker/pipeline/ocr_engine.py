"""Hybrid OCR engine using RapidOCR (ONNX CPU) with normalized [0.0, 1.0] block output."""

from __future__ import annotations

from collections.abc import Sequence
from io import BytesIO
from typing import Any

import numpy as np
from PIL import Image

from docflow_core.config import get_settings

_rapidocr_instance: Any = None


def _get_rapidocr():
    global _rapidocr_instance
    if _rapidocr_instance is None:
        from rapidocr_onnxruntime import RapidOCR

        _rapidocr_instance = RapidOCR()
    return _rapidocr_instance


def normalize_bbox(
    coords: Sequence[Any],
    width_px: int,
    height_px: int,
) -> list[float]:
    """Normalize a 4-point polygon or [x1, y1, x2, y2] box into [0.0, 1.0] relative coords."""
    w = max(float(width_px), 1.0)
    h = max(float(height_px), 1.0)

    if len(coords) == 4 and all(isinstance(v, int | float) for v in coords):
        x1, y1, x2, y2 = (float(v) for v in coords)
    else:
        xs = [float(pt[0]) for pt in coords]
        ys = [float(pt[1]) for pt in coords]
        x1, x2 = min(xs), max(xs)
        y1, y2 = min(ys), max(ys)

    nx1 = round(max(0.0, min(1.0, min(x1, x2) / w)), 4)
    ny1 = round(max(0.0, min(1.0, min(y1, y2) / h)), 4)
    nx2 = round(max(0.0, min(1.0, max(x1, x2) / w)), 4)
    ny2 = round(max(0.0, min(1.0, max(y1, y2) / h)), 4)
    return [nx1, ny1, nx2, ny2]


def run_ocr_on_page(
    png_bytes: bytes,
    width_px: int,
    height_px: int,
    *,
    start_block_idx: int = 1,
    fallback_blocks: list[dict] | None = None,
) -> tuple[list[dict], str]:
    """Run RapidOCR on a rendered page PNG and return normalized `b1, b2...` text blocks."""
    settings = get_settings()
    backend = settings.ocr_backend.lower()

    if backend in {"auto", "rapidocr"}:
        try:
            engine = _get_rapidocr()
            with Image.open(BytesIO(png_bytes)) as img:
                rgb = np.array(img.convert("RGB"))
            result, _ = engine(rgb)
            if result:
                blocks: list[dict] = []
                idx = start_block_idx
                for item in result:
                    poly, text, conf = item[0], str(item[1]).strip(), float(item[2])
                    if not text:
                        continue
                    blocks.append(
                        {
                            "id": f"b{idx}",
                            "text": text,
                            "bbox": normalize_bbox(poly, width_px, height_px),
                            "conf": round(max(0.0, min(1.0, conf)), 4),
                        }
                    )
                    idx += 1
                if blocks:
                    return blocks, "rapidocr"
        except Exception:
            if backend == "rapidocr":
                raise

    if fallback_blocks:
        blocks = []
        idx = start_block_idx
        for item in fallback_blocks:
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            bbox = item.get("bbox", [0.0, 0.0, 0.0, 0.0])
            blocks.append(
                {
                    "id": f"b{idx}",
                    "text": text,
                    "bbox": [round(max(0.0, min(1.0, float(v))), 4) for v in bbox],
                    "conf": round(max(0.0, min(1.0, float(item.get("conf", 0.9)))), 4),
                }
            )
            idx += 1
        return blocks, "pymupdf_native"

    return [], "empty"
