"""Week 10 tests: Golden Dataset integrity, AegisGate telemetry headers & benchmark helpers."""

import json
from pathlib import Path

from docflow_worker.pipeline.aegis_extractor import ExtractionOutcome

ROOT_DIR = Path(__file__).resolve().parents[1]
SAMPLES_DIR = ROOT_DIR / "samples"


def test_golden_dataset_manifest_files_exist_and_balanced():
    gt_path = SAMPLES_DIR / "ground_truth.json"
    assert gt_path.exists()
    gt = json.loads(gt_path.read_text(encoding="utf-8"))

    groups: dict[str, int] = {}
    for entry in gt["documents"]:
        assert (SAMPLES_DIR / entry["file"]).exists(), f"Missing sample: {entry['file']}"
        groups[entry["group"]] = groups.get(entry["group"], 0) + 1

    assert groups["group1_digital"] == 10
    assert groups["group2_hard_scan"] == 6
    assert groups["group4_pii"] == 4

    pairs = gt["reconciliation_pairs"]
    assert len(pairs) == 7
    clean_pairs = [
        p for p in pairs if not p["expected_discrepancies"] and not p["expected_rule_issues"]
    ]
    assert len(clean_pairs) >= 1
    for pair in pairs:
        assert (SAMPLES_DIR / pair["po_file"]).exists()
        assert (SAMPLES_DIR / pair["invoice_file"]).exists()


def test_extraction_outcome_telemetry_defaults():
    outcome = ExtractionOutcome(data={}, provider="aegisgate", cost_usd=0.0001)
    assert outcome.saved_usd == 0.0
    assert outcome.latency_ms == 0.0
    assert outcome.cache_status == "NONE"
    assert outcome.pii_redacted == "none"
    assert outcome.request_id == ""
    assert outcome.fallback_used is False


def test_aegis_extractor_sets_cache_bypass_header():
    src = (
        ROOT_DIR / "apps" / "worker" / "docflow_worker" / "pipeline" / "aegis_extractor.py"
    ).read_text(encoding="utf-8")
    assert '"X-Cache-Bypass": "true"' in src
