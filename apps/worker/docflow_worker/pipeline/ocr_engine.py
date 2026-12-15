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


def _format_native_blocks(raw_blocks: list[dict], start_block_idx: int) -> list[dict]:
    blocks: list[dict] = []
    idx = start_block_idx
    for item in raw_blocks:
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
    return blocks


def _overlaps_existing(candidate_bbox: list[float], existing: list[dict]) -> bool:
    cx = (candidate_bbox[0] + candidate_bbox[2]) / 2.0
    cy = (candidate_bbox[1] + candidate_bbox[3]) / 2.0
    for blk in existing:
        nb = blk["bbox"]
        x_ok = nb[0] - 0.02 <= cx <= nb[2] + 0.02
        y_ok = nb[1] - 0.015 <= cy <= nb[3] + 0.015
        if x_ok and y_ok:
            return True
    return False


def _run_rapidocr_blocks(png_bytes: bytes, width_px: int, height_px: int) -> list[dict]:
    engine = _get_rapidocr()
    with Image.open(BytesIO(png_bytes)) as img:
        rgb = np.array(img.convert("RGB"))
    result, _ = engine(rgb)
    if not result:
        return []
    raw_blocks: list[dict] = []
    for item in result:
        poly, text, conf = item[0], str(item[1]).strip(), float(item[2])
        if not text:
            continue
        raw_blocks.append(
            {
                "text": text,
                "bbox": normalize_bbox(poly, width_px, height_px),
                "conf": round(max(0.0, min(1.0, conf)), 4),
            }
        )
    return raw_blocks


def run_ocr_on_page(
    png_bytes: bytes,
    width_px: int,
    height_px: int,
    *,
    start_block_idx: int = 1,
    fallback_blocks: list[dict] | None = None,
    has_images: bool = False,
) -> tuple[list[dict], str]:
    """Run hybrid OCR (PyMuPDF vector lines + RapidOCR on scans/images) -> [0..1] blocks."""
    settings = get_settings()
    backend = settings.ocr_backend.lower()
    native_raw = [b for b in (fallback_blocks or []) if str(b.get("text", "")).strip()]

    # Pure digital PDF pages (embedded text layer, no embedded raster scans) preserve exact
    # diacritics, spaces, and wide table rows without DBNet dropping sparse horizontal lines.
    if backend == "auto" and native_raw and not has_images:
        native_chars = sum(len(str(b["text"])) for b in native_raw)
        if native_chars >= 20:
            return _format_native_blocks(native_raw, start_block_idx), "pymupdf_native"

    ocr_raw: list[dict] = []
    if backend in {"auto", "rapidocr"}:
        try:
            ocr_raw = _run_rapidocr_blocks(png_bytes, width_px, height_px)
        except Exception:
            if backend == "rapidocr":
                raise

    if backend == "rapidocr":
        if ocr_raw:
            return _format_native_blocks(ocr_raw, start_block_idx), "rapidocr"
        if native_raw:
            return _format_native_blocks(native_raw, start_block_idx), "pymupdf_native"
        return [], "empty"

    if native_raw and ocr_raw:
        merged = list(native_raw)
        for cand in ocr_raw:
            if not _overlaps_existing(cand["bbox"], merged):
                merged.append(cand)
        merged.sort(key=lambda b: (round(b["bbox"][1], 2), b["bbox"][0]))
        return _format_native_blocks(merged, start_block_idx), "hybrid_pymupdf_rapidocr"

    if ocr_raw:
        return _format_native_blocks(ocr_raw, start_block_idx), "rapidocr"
    if native_raw:
        return _format_native_blocks(native_raw, start_block_idx), "pymupdf_native"
    return [], "empty"
