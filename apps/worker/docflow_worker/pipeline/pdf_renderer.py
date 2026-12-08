"""PDF and image page renderer using PyMuPDF (fitz) and Pillow."""

from dataclasses import dataclass, field
from io import BytesIO

import pymupdf
from PIL import Image


@dataclass
class RenderedPage:
    """Single rasterized page image ready for OCR and MinIO page storage."""

    page_number: int
    png_bytes: bytes
    width_px: int
    height_px: int
    native_blocks: list[dict] = field(default_factory=list)


def _extract_pdf_native_blocks(page: pymupdf.Page) -> list[dict]:
    """Extract normalized PyMuPDF native text blocks as degraded-mode OCR fallback."""
    rect = page.rect
    page_w = max(float(rect.width), 1.0)
    page_h = max(float(rect.height), 1.0)
    blocks: list[dict] = []
    for raw in page.get_text("blocks"):
        x0, y0, x1, y1, text, *_ = raw
        clean = " ".join(str(text).split())
        if not clean:
            continue
        blocks.append(
            {
                "text": clean,
                "bbox": [
                    round(max(0.0, min(1.0, float(x0) / page_w)), 4),
                    round(max(0.0, min(1.0, float(y0) / page_h)), 4),
                    round(max(0.0, min(1.0, float(x1) / page_w)), 4),
                    round(max(0.0, min(1.0, float(y1) / page_h)), 4),
                ],
                "conf": 0.99,
            }
        )
    return blocks


def render_document_to_pngs(
    raw_bytes: bytes,
    file_ext: str,
    *,
    dpi: int = 200,
) -> list[RenderedPage]:
    """Convert PDF pages (200 DPI) or raster images into normalized PNG pages."""
    ext = file_ext.lower()
    if ext == ".pdf":
        rendered: list[RenderedPage] = []
        zoom = dpi / 72.0
        matrix = pymupdf.Matrix(zoom, zoom)
        with pymupdf.open(stream=raw_bytes, filetype="pdf") as pdf:
            for idx, page in enumerate(pdf, start=1):
                pix = page.get_pixmap(matrix=matrix, alpha=False)
                rendered.append(
                    RenderedPage(
                        page_number=idx,
                        png_bytes=pix.tobytes("png"),
                        width_px=int(pix.width),
                        height_px=int(pix.height),
                        native_blocks=_extract_pdf_native_blocks(page),
                    )
                )
        return rendered

    with Image.open(BytesIO(raw_bytes)) as img:
        rgb = img.convert("RGB")
        buf = BytesIO()
        rgb.save(buf, format="PNG")
        return [
            RenderedPage(
                page_number=1,
                png_bytes=buf.getvalue(),
                width_px=rgb.width,
                height_px=rgb.height,
                native_blocks=[],
            )
        ]
