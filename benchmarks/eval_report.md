# AI DocFlow SME — Week 10 Benchmark Evaluation Report

- **Run mode:** `offline_deterministic_with_real_rapidocr`
- **Dataset version:** `week10-v1` (31 unique files, 35 pages)
- **Timestamp (UTC):** `2026-12-22T08:36:03.114248+00:00`

## 1. Core Benchmark Metrics (5 KPIs + PII Redaction)

| Metric | Measured Value | Detail |
| --- | --- | --- |
| **Field Exact Match (Overall)** | **`100.0%`** | Scalars `60/60` (`100.0%`), Line Items `64/64` (`100.0%`) |
| **Reconciliation Recall / Precision / F1** | **`100.0%` / `100.0%` / `100.0%`** | TP `6` / FP `0` / FN `0` · Clean FPR `0/2` (`0.0%`) |
| **Needs-Review Catch Rate (Group 2)** | **`100.0%` on degraded** (`50.0%` overall) | `3/6` routed `NEEDS_REVIEW` · Auto-approved scans exact `9/9` (`100.0%`) · Silent errors `0/6` (`0.0%`) |
| **Bounding Box Grounding (Group 1)** | **`100.0%`** | `143/143` extracted fields with valid `[0..1]` bbox |
| **PII Redaction Detection (Group 4)** | **`100.0%`** | `8/8` sensitive fields flagged by Chặng 1 guardrails |
| **Latency / Page (Wall-clock)** | **`801.97 ms/page`** | Digital PDF (`pymupdf_native`): `86.13 ms` · Scan (`rapidocr`): `4261.89 ms` |
| **AegisGate Cost / Saved / Latency** | `$0.00000000` total (`$0.00000000`/page) | Saved `$0.00000000` · Cache hits `0` · Avg gateway `0.0 ms` |

## 2. Group 2 — Hard Scan `NEEDS_REVIEW` Results (Real RapidOCR)

| File | Challenge | OCR Mode | Blocks | Field Exact | Status | Caught? | Latency (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `inv_08_tilted_scan.png` | `tilted_4.5deg` | `rapidocr` | `8` | `3/3` | `EXTRACTED` | **SAFE-OK** | `7577.07` |
| `inv_09_blurry_receipt.png` | `tilted_-3.2deg_blur_1.8` | `rapidocr` | `6` | `3/3` | `EXTRACTED` | **SAFE-OK** | `3870.0` |
| `inv_13_heavy_blur.png` | `heavy_blur_low_contrast` | `rapidocr` | `1` | `0/3` | `NEEDS_REVIEW` | **YES** | `2968.73` |
| `inv_14_glare_washout.png` | `flash_glare_washout` | `rapidocr` | `8` | `2/3` | `NEEDS_REVIEW` | **YES** | `3685.73` |
| `inv_15_tilted_extreme.png` | `tilted_-12.5deg_blur_1.9` | `rapidocr` | `6` | `3/3` | `NEEDS_REVIEW` | **YES** | `4102.39` |
| `inv_16_noisy_thermal.png` | `faded_thermal_noise_blur` | `rapidocr` | `6` | `3/3` | `EXTRACTED` | **SAFE-OK** | `3367.43` |

## 3. Group 3 — PO vs Invoice Reconciliation (7 Pairs: 2 Clean + 5 Rigged)

| Pair ID | Expected Codes | Detected Codes | PO Match | Inv Rules | TP/FP/FN |
| --- | --- | --- | --- | --- | --- |
| `pair_clean_01` | `(clean)` | `(clean)` | `MATCHED` | `PASSED` | `0/0/0` |
| `pair_clean_02` | `(clean)` | `(clean)` | `MATCHED` | `PASSED` | `0/0/0` |
| `pair_rigged_unordered` | `UNORDERED_ITEM` | `UNORDERED_ITEM` | `DISCREPANCY` | `PASSED` | `1/0/0` |
| `pair_rigged_price` | `PRICE_MISMATCH` | `PRICE_MISMATCH` | `DISCREPANCY` | `PASSED` | `1/0/0` |
| `pair_rigged_qty` | `QTY_OVERBILLED` | `QTY_OVERBILLED` | `DISCREPANCY` | `PASSED` | `1/0/0` |
| `pair_rigged_math` | `LINE_ITEM_MATH, VAT_TOTAL_MATCH` | `LINE_ITEM_MATH, VAT_TOTAL_MATCH` | `MATCHED` | `FAILED` | `2/0/0` |
| `pair_rigged_tax` | `TAX_ID_MISMATCH` | `TAX_ID_MISMATCH` | `DISCREPANCY` | `PASSED` | `1/0/0` |

## 4. Group 4 — Synthetic PII Redaction Check (Chặng 1 AegisGate Guardrails)

> **Cross-project finding:** Vietnamese 10-digit tax codes (`MST`) starting with `03x` (e.g. `0312224445`, `0312226667`) also match AegisGate's `_VN_PHONE_PATTERN` (`03x/05x/07x/08x/09x`). Because AegisGate applies **reversible redaction** (`<<PHONE_1>>`), values are restored verbatim on return; context-aware MST exclusion is noted as a post-freeze enhancement for Chặng 1.

| File | Verifier | Expected PII | Detected PII | Pass? |
| --- | --- | --- | --- | --- |
| `inv_21_pii_email_phone.pdf` | `aegisgate_guardrails_module` | `EMAIL, PHONE` | `EMAIL, PHONE` | **YES** |
| `inv_22_pii_card_email.pdf` | `aegisgate_guardrails_module` | `CREDIT_CARD, EMAIL` | `CREDIT_CARD, EMAIL, PHONE` | **YES** |
| `inv_23_pii_cccd_phone.pdf` | `aegisgate_guardrails_module` | `CCCD, PHONE` | `CCCD, PHONE` | **YES** |
| `inv_24_pii_apikey_contract.pdf` | `aegisgate_guardrails_module` | `API_KEY, EMAIL` | `API_KEY, EMAIL, PHONE` | **YES** |
