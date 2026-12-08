"""Deterministic Union Bounding Box Grounding and Confidence Routing."""

from dataclasses import dataclass

from docflow_worker.pipeline.schemas import GroundedValue


@dataclass
class GroundedFieldRecord:
    """Single flattened, bbox-grounded field ready for `extracted_fields` table."""

    page_number: int
    field_key: str
    field_value: str
    source_block_ids: list[str]
    confidence: float
    bbox: list[float] | None
    needs_review: bool
    is_line_item: bool = False


def compute_union_bbox(
    source_block_ids: list[str],
    block_lookup: dict[str, dict],
) -> tuple[list[float] | None, int]:
    """Merge normalized OCR block boxes into a tight enclosing [x1, y1, x2, y2] bbox."""
    matched = [block_lookup[bid] for bid in source_block_ids if bid in block_lookup]
    if not matched:
        return None, 1

    valid_boxes = [
        b["bbox"] for b in matched if isinstance(b.get("bbox"), list) and len(b["bbox"]) == 4
    ]
    if not valid_boxes:
        return None, int(matched[0].get("page_number", 1))

    x1 = round(max(0.0, min(float(box[0]) for box in valid_boxes)), 4)
    y1 = round(max(0.0, min(float(box[1]) for box in valid_boxes)), 4)
    x2 = round(min(1.0, max(float(box[2]) for box in valid_boxes)), 4)
    y2 = round(min(1.0, max(float(box[3]) for box in valid_boxes)), 4)
    page_no = int(matched[0].get("page_number", 1))
    return [x1, y1, x2, y2], page_no


def flatten_and_ground_extraction(
    extraction_dict: dict,
    block_lookup: dict[str, dict],
    *,
    confidence_threshold: float = 0.85,
) -> list[GroundedFieldRecord]:
    """Ground scalar fields and line items back onto OCR coordinates."""
    records: list[GroundedFieldRecord] = []

    def _ground_one(key: str, raw_item: dict, *, is_line_item: bool = False) -> None:
        gv = GroundedValue.model_validate(raw_item if isinstance(raw_item, dict) else {})
        valid_ids = [bid for bid in gv.source_block_ids if bid in block_lookup]
        bbox, page_no = compute_union_bbox(valid_ids, block_lookup)
        conf = round(float(gv.confidence), 4)
        needs_review = (conf < confidence_threshold) or (len(valid_ids) == 0) or (bbox is None)
        records.append(
            GroundedFieldRecord(
                page_number=page_no,
                field_key=key,
                field_value=str(gv.value).strip(),
                source_block_ids=valid_ids,
                confidence=conf,
                bbox=bbox,
                needs_review=needs_review,
                is_line_item=is_line_item,
            )
        )

    for key, val in extraction_dict.items():
        if key == "line_items" and isinstance(val, list):
            for idx, item in enumerate(val, start=1):
                if not isinstance(item, dict):
                    continue
                for sub_key in ("name", "qty", "unit_price", "amount"):
                    _ground_one(
                        f"line_items[{idx}].{sub_key}",
                        item.get(sub_key) or {},
                        is_line_item=True,
                    )
        else:
            _ground_one(key, val or {}, is_line_item=False)

    return records


def route_document_status(
    records: list[GroundedFieldRecord],
    required_keys: tuple[str, ...],
    *,
    confidence_threshold: float = 0.85,
) -> str:
    """Return EXTRACTED only if every required key is high-confidence and block-grounded."""
    by_key = {rec.field_key: rec for rec in records}
    for req in required_keys:
        rec = by_key.get(req)
        if rec is None:
            return "NEEDS_REVIEW"
        if not rec.field_value or not rec.source_block_ids or rec.bbox is None:
            return "NEEDS_REVIEW"
        if rec.confidence < confidence_threshold:
            return "NEEDS_REVIEW"
    return "EXTRACTED"
