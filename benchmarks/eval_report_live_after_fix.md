# AI DocFlow SME — Week 10 Benchmark Evaluation Report

- **Run mode:** `live_aegis`
- **Dataset version:** `week10-v1` (31 unique files, 35 pages)
- **Timestamp (UTC):** `2026-12-22T08:59:10.369230+00:00`

## 1. Core Benchmark Metrics (5 KPIs + PII Redaction)

| Metric | Measured Value | Detail |
| --- | --- | --- |
| **Field Exact Match (Overall)** | **`39.52%`** | Scalars `25/60` (`41.67%`), Line Items `24/64` (`37.5%`) |
| **Reconciliation Recall / Precision / F1** | **`0.0%` / `0.0%` / `0.0%`** | TP `0` / FP `0` / FN `6` · Clean FPR `0/2` (`0.0%`) |
| **Needs-Review Catch Rate (Group 2)** | **`100.0%` on degraded** (`50.0%` overall) | `3/6` routed `NEEDS_REVIEW` · Auto-approved scans exact `9/9` (`100.0%`) · Silent errors `0/6` (`0.0%`) |
| **Bounding Box Grounding (Group 1)** | **`100.0%`** | `131/131` extracted fields with valid `[0..1]` bbox |
| **PII Redaction Detection (Group 4)** | **`100.0%`** | `8/8` sensitive fields flagged by Chặng 1 guardrails |
| **Latency / Page (Wall-clock)** | **`2907.63 ms/page`** | Digital PDF (`pymupdf_native`): `1851.65 ms` · Scan (`rapidocr`): `8011.5 ms` |
| **AegisGate Cost / Saved / Latency** | `$0.00449780` total (`$0.00012851`/page) | Saved `$0.00586610` · Cache hits `17` · Avg gateway `1922.29 ms` |

## 2. Group 2 — Hard Scan `NEEDS_REVIEW` Results (Real RapidOCR)

| File | Challenge | OCR Mode | Blocks | Field Exact | Status | Caught? | Latency (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `inv_08_tilted_scan.png` | `tilted_4.5deg` | `rapidocr` | `8` | `3/3` | `EXTRACTED` | **SAFE-OK** | `7801.72` |
| `inv_09_blurry_receipt.png` | `tilted_-3.2deg_blur_1.8` | `rapidocr` | `6` | `3/3` | `EXTRACTED` | **SAFE-OK** | `9672.53` |
| `inv_13_heavy_blur.png` | `heavy_blur_low_contrast` | `rapidocr` | `1` | `0/3` | `NEEDS_REVIEW` | **YES** | `2824.55` |
| `inv_14_glare_washout.png` | `flash_glare_washout` | `rapidocr` | `8` | `2/3` | `NEEDS_REVIEW` | **YES** | `6268.03` |
| `inv_15_tilted_extreme.png` | `tilted_-12.5deg_blur_1.9` | `rapidocr` | `6` | `3/3` | `NEEDS_REVIEW` | **YES** | `10911.85` |
| `inv_16_noisy_thermal.png` | `faded_thermal_noise_blur` | `rapidocr` | `6` | `3/3` | `EXTRACTED` | **SAFE-OK** | `10590.34` |

## 3. Group 3 — PO vs Invoice Reconciliation (7 Pairs: 2 Clean + 5 Rigged)

| Pair ID | Expected Codes | Detected Codes | PO Match | Inv Rules | TP/FP/FN |
| --- | --- | --- | --- | --- | --- |
| `pair_clean_01` | `(clean)` | `(clean)` | `MATCHED` | `PASSED` | `0/0/0` |
| `pair_clean_02` | `(clean)` | `(clean)` | `MATCHED` | `PASSED` | `0/0/0` |
| `pair_rigged_unordered` | `UNORDERED_ITEM` | `(clean)` | `MATCHED` | `PASSED` | `0/0/1` |
| `pair_rigged_price` | `PRICE_MISMATCH` | `(clean)` | `MATCHED` | `PASSED` | `0/0/1` |
| `pair_rigged_qty` | `QTY_OVERBILLED` | `(clean)` | `MATCHED` | `PASSED` | `0/0/1` |
| `pair_rigged_math` | `LINE_ITEM_MATH, VAT_TOTAL_MATCH` | `(clean)` | `MATCHED` | `PASSED` | `0/0/2` |
| `pair_rigged_tax` | `TAX_ID_MISMATCH` | `(clean)` | `MATCHED` | `PASSED` | `0/0/1` |

## 4. Group 4 — Synthetic PII Redaction Check (Chặng 1 AegisGate Guardrails)

> **Cross-project finding:** Vietnamese 10-digit tax codes (`MST`) starting with `03x` (e.g. `0312224445`, `0312226667`) also match AegisGate's `_VN_PHONE_PATTERN` (`03x/05x/07x/08x/09x`). Because AegisGate applies **reversible redaction** (`<<PHONE_1>>`), values are restored verbatim on return; context-aware MST exclusion is noted as a post-freeze enhancement for Chặng 1.

| File | Verifier | Expected PII | Detected PII | Pass? |
| --- | --- | --- | --- | --- |
| `inv_21_pii_email_phone.pdf` | `aegisgate_live_header` | `EMAIL, PHONE` | `EMAIL, PHONE` | **YES** |
| `inv_22_pii_card_email.pdf` | `aegisgate_live_header` | `CREDIT_CARD, EMAIL` | `CREDIT_CARD, EMAIL` | **YES** |
| `inv_23_pii_cccd_phone.pdf` | `aegisgate_live_header` | `CCCD, PHONE` | `CCCD, PHONE` | **YES** |
| `inv_24_pii_apikey_contract.pdf` | `aegisgate_live_header` | `API_KEY, EMAIL` | `API_KEY, EMAIL` | **YES** |

## 5. A/B Comparison — LLM-only vs Hybrid (OCR + Pydantic + Decimal Engine)

| Architecture | Recall | Precision | F1 | BBox | Total Cost | Avg Latency |
| --- | --- | --- | --- | --- | --- | --- |
| **LLM-only (Live AegisGate)** | `100.0%` | `66.67%` | `80.0%` | `NO (0%)` | `$0.00035580` | `2090.29 ms/pair` |
| **Hybrid (DocFlow + AegisGate)** | **`0.0%`** | **`0.0%`** | **`0.0%`** | **`YES (100.0%)`** | **`$0.00449780`** | **`1922.29 ms/doc`** |
