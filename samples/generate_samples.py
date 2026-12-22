"""Generate 31 synthetic SME sample docs (24 invoices/scans/PII + 7 POs) & ground_truth.json."""

from __future__ import annotations

import json
import random
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SAMPLES_DIR = Path(__file__).resolve().parent


def _write_pdf(filename: str, pages_lines: list[list[str]]) -> Path:
    doc = pymupdf.open()
    for page_lines in pages_lines:
        page = doc.new_page(width=595, height=842)
        y = 54
        for idx, line in enumerate(page_lines):
            size = 16 if idx == 0 else 11.5
            page.insert_text((48, y), line, fontsize=size, fontname="helv", color=(0.1, 0.1, 0.12))
            y += 26 if idx == 0 else 21
    out = SAMPLES_DIR / filename
    doc.save(out)
    doc.close()
    return out


def _write_scanned_png(
    filename: str,
    lines: list[str],
    *,
    angle: float = 0.0,
    blur_radius: float = 0.0,
    text_gray: int = 28,
    bg_color: tuple[int, int, int] = (250, 250, 248),
    glare: bool = False,
    noise_level: float = 0.0,
    seed: int = 42,
) -> Path:
    img = Image.new("RGB", (1100, 1400), color=bg_color)
    draw = ImageDraw.Draw(img)
    font_title = ImageFont.load_default(size=34)
    font_body = ImageFont.load_default(size=24)

    y = 70
    for idx, line in enumerate(lines):
        font = font_title if idx == 0 else font_body
        draw.text((64, y), line, fill=(text_gray, text_gray, text_gray + 4), font=font)
        y += 58 if idx == 0 else 44

    if glare:
        overlay = Image.new("RGB", img.size, color=(255, 255, 255))
        mask = Image.new("L", img.size, color=0)
        mdraw = ImageDraw.Draw(mask)
        mdraw.ellipse((80, 180, 1020, 560), fill=235)
        mask = mask.filter(ImageFilter.GaussianBlur(radius=45))
        img = Image.composite(overlay, img, mask)

    if noise_level > 0.0:
        rng = random.Random(seed)
        pixels = img.load()
        width, height = img.size
        for py in range(0, height, 2):
            for px in range(0, width, 2):
                if rng.random() < noise_level:
                    delta = rng.randint(-95, 95)
                    r, g, b = pixels[px, py]
                    nr = max(0, min(255, r + delta))
                    ng = max(0, min(255, g + delta))
                    nb = max(0, min(255, b + delta))
                    pixels[px, py] = (nr, ng, nb)

    if angle:
        img = img.rotate(angle, expand=True, fillcolor=(238, 238, 236))
    if blur_radius > 0:
        img = img.filter(ImageFilter.GaussianBlur(radius=blur_radius))

    out = SAMPLES_DIR / filename
    img.save(out, format="PNG")
    return out


def _build_synthetic_api_key() -> str:
    # Split string so static scanners never confuse a synthetic PII-test token with a real secret.
    return "".join(["sk", "-", "docflow", "DemoTest", "Key000001"])


def generate_all_samples() -> list[Path]:
    """Create 31 synthetic SME documents and write samples/ground_truth.json."""
    created: list[Path] = []
    synthetic_key = _build_synthetic_api_key()

    # ------------------------------------------------------------------
    # Group 1: 10 clean digital PDF invoices (1-page, 2-page, 3-page, USD)
    # ------------------------------------------------------------------
    group1_1p = [
        (
            "inv_01_saigon_tech.pdf",
            [
                "VAT INVOICE / HOA DON GTGT",
                "Invoice No: INV-2026-0001",
                "Date: 08/12/2026",
                "Seller: Cong ty TNHH Cong Nghe Sai Gon",
                "MST: 0312345678",
                "Buyer Tax: 0108877665",
                (
                    "Item 1: Enterprise SSD NVMe 2TB | Qty: 4 | "
                    "Unit Price: 3,500,000 | Amount: 14,000,000"
                ),
                "Subtotal: 14,000,000",
                "VAT (10%): 1,400,000",
                "Total Amount: 15,400,000",
            ],
        ),
        (
            "inv_02_cloud_infra.pdf",
            [
                "VAT INVOICE / HOA DON DICH VU",
                "Invoice No: INV-2026-0002",
                "Date: 08/12/2026",
                "Seller: VietCloud Infrastructure JSC",
                "MST: 0109988776",
                "Buyer Tax: 0311122334",
                (
                    "Item 1: Managed Kubernetes Cluster | Qty: 1 | "
                    "Unit Price: 8,000,000 | Amount: 8,000,000"
                ),
                "Subtotal: 8,000,000",
                "VAT (8%): 640,000",
                "Total Amount: 8,640,000",
            ],
        ),
        (
            "inv_03_multi_items.pdf",
            [
                "COMMERCIAL VAT INVOICE",
                "Invoice No: INV-2026-0003",
                "Date: 05/12/2026",
                "Seller: Minh Phat Office Supply Co., Ltd",
                "MST: 0305544332",
                "Buyer Tax: 0312345678",
                (
                    "Item 1: Ergonomic Mesh Chair | Qty: 10 | "
                    "Unit Price: 2,200,000 | Amount: 22,000,000"
                ),
                "Item 2: Dual Monitor Arm | Qty: 10 | Unit Price: 850,000 | Amount: 8,500,000",
                "Subtotal: 30,500,000",
                "VAT (10%): 3,050,000",
                "Total Amount: 33,550,000",
            ],
        ),
        (
            "inv_04_logistics.pdf",
            [
                "FREIGHT & LOGISTICS VAT INVOICE",
                "Invoice No: INV-2026-0004",
                "Date: 06/12/2026",
                "Seller: Mekong Express Logistics",
                "MST: 0316677889",
                "Buyer Tax: 0102233445",
                (
                    "Item 1: Cold-Chain Delivery HCMC-HN | Qty: 2 | "
                    "Unit Price: 6,250,000 | Amount: 12,500,000"
                ),
                "Subtotal: 12,500,000",
                "VAT (8%): 1,000,000",
                "Total Amount: 13,500,000",
            ],
        ),
        (
            "inv_05_consulting.pdf",
            [
                "SOFTWARE CONSULTING INVOICE",
                "Invoice No: INV-2026-0005",
                "Date: 07/12/2026",
                "Seller: Delta AI Solutions Studio",
                "MST: 0104455667",
                "Buyer Tax: 0309988112",
                (
                    "Item 1: Security Audit & DevSecOps Retainer | Qty: 1 | "
                    "Unit Price: 25,000,000 | Amount: 25,000,000"
                ),
                "Subtotal: 25,000,000",
                "VAT (10%): 2,500,000",
                "Total Amount: 27,500,000",
            ],
        ),
        (
            "inv_10_telecom_vn.pdf",
            [
                "TELECOM VAT INVOICE",
                "Invoice No: INV-2026-0010",
                "Date: 10/12/2026",
                "Seller: Pacific Fiber Telecom JSC",
                "MST: 0317788001",
                "Buyer Tax: 0106655443",
                (
                    "Item 1: Dedicated Fiber Leased Line 500Mbps | Qty: 1 | "
                    "Unit Price: 9,500,000 | Amount: 9,500,000"
                ),
                (
                    "Item 2: Static IPv4 Block /28 | Qty: 1 | "
                    "Unit Price: 1,500,000 | Amount: 1,500,000"
                ),
                "Subtotal: 11,000,000",
                "VAT (10%): 1,100,000",
                "Total Amount: 12,100,000",
            ],
        ),
        (
            "inv_11_saas_usd.pdf",
            [
                "SAAS SUBSCRIPTION INVOICE (USD)",
                "Invoice No: INV-2026-0011",
                "Date: 11/12/2026",
                "Seller: NorthStar DevOps Cloud Ltd",
                "MST: 0107766554",
                "Buyer Tax: 0312345678",
                (
                    "Item 1: Observability Seat License | Qty: 12 | "
                    "Unit Price: 29.50 | Amount: 354.00"
                ),
                "Subtotal: 354.00",
                "VAT (10%): 35.40",
                "Total Amount: 389.40",
            ],
        ),
    ]
    for fname, lines in group1_1p:
        created.append(_write_pdf(fname, [lines]))

    created.append(
        _write_pdf(
            "inv_06_2pages.pdf",
            [
                [
                    "MULTI-PAGE VAT INVOICE (PAGE 1/2)",
                    "Invoice No: INV-2026-0006",
                    "Date: 08/12/2026",
                    "Seller: Hoa Sen Industrial Equipment",
                    "MST: 0307788990",
                    "Buyer Tax: 0312345678",
                    (
                        "Item 1: Barcode Thermal Printer | Qty: 5 | "
                        "Unit Price: 3,200,000 | Amount: 16,000,000"
                    ),
                ],
                [
                    "MULTI-PAGE VAT INVOICE (PAGE 2/2)",
                    (
                        "Item 2: Handheld Wireless Scanner | Qty: 8 | "
                        "Unit Price: 1,500,000 | Amount: 12,000,000"
                    ),
                    "Subtotal: 28,000,000",
                    "VAT (10%): 2,800,000",
                    "Total Amount: 30,800,000",
                ],
            ],
        )
    )
    created.append(
        _write_pdf(
            "inv_07_3pages.pdf",
            [
                [
                    "MULTI-PAGE PROCUREMENT INVOICE (PAGE 1/3)",
                    "Invoice No: INV-2026-0007",
                    "Date: 08/12/2026",
                    "Seller: Tan Tien Packaging Corp",
                    "MST: 0318899001",
                ],
                [
                    "LINE ITEMS CONTINUATION (PAGE 2/3)",
                    (
                        "Item 1: Corrugated Carton Box Type A | Qty: 2000 | "
                        "Unit Price: 12,000 | Amount: 24,000,000"
                    ),
                    (
                        "Item 2: Bio-degradable Stretch Film | Qty: 100 | "
                        "Unit Price: 95,000 | Amount: 9,500,000"
                    ),
                ],
                [
                    "TAX SUMMARY (PAGE 3/3)",
                    "Subtotal: 33,500,000",
                    "VAT (8%): 2,680,000",
                    "Total Amount: 36,180,000",
                ],
            ],
        )
    )
    created.append(
        _write_pdf(
            "inv_12_factory_2pages.pdf",
            [
                [
                    "INDUSTRIAL PARTS VAT INVOICE (PAGE 1/2)",
                    "Invoice No: INV-2026-0012",
                    "Date: 12/12/2026",
                    "Seller: Binh Duong Automation Co., Ltd",
                    "MST: 0370112233",
                    "Buyer Tax: 0312345678",
                    (
                        "Item 1: PLC Controller Module S7 | Qty: 2 | "
                        "Unit Price: 11,000,000 | Amount: 22,000,000"
                    ),
                ],
                [
                    "INDUSTRIAL PARTS VAT INVOICE (PAGE 2/2)",
                    (
                        "Item 2: Photoelectric Sensor Kit | Qty: 10 | "
                        "Unit Price: 650,000 | Amount: 6,500,000"
                    ),
                    (
                        "Item 3: DIN Rail Power Supply 24V | Qty: 4 | "
                        "Unit Price: 1,250,000 | Amount: 5,000,000"
                    ),
                    "Subtotal: 33,500,000",
                    "VAT (8%): 2,680,000",
                    "Total Amount: 36,180,000",
                ],
            ],
        )
    )

    # ------------------------------------------------------------------
    # Group 2: 6 hard scanned / photographed PNGs (no text layer -> RapidOCR)
    # ------------------------------------------------------------------
    created.append(
        _write_scanned_png(
            "inv_08_tilted_scan.png",
            [
                "SCANNED VAT INVOICE",
                "Invoice No: INV-2026-0008",
                "Date: 08/12/2026",
                "Seller: Alpha Electronics Distributor",
                "MST: 0314455999",
                "Subtotal: 10,000,000",
                "VAT (10%): 1,000,000",
                "Total Amount: 11,000,000",
            ],
            angle=4.5,
            blur_radius=0.0,
        )
    )
    created.append(
        _write_scanned_png(
            "inv_09_blurry_receipt.png",
            [
                "BLURRY RECEIPT SCAN",
                "Invoice No: INV-2026-0009",
                "Date: 08/12/2026",
                "Seller: FastPrint Copy Center",
                "MST: 0301122998",
                "Total Amount: 1,980,000",
            ],
            angle=-3.2,
            blur_radius=1.8,
        )
    )
    created.append(
        _write_scanned_png(
            "inv_13_heavy_blur.png",
            [
                "LOW CONTRAST BLURRY INVOICE",
                "Invoice No: INV-2026-0013",
                "Date: 13/12/2026",
                "Seller: Sunrise Maintenance Services",
                "MST: 0313322110",
                "Total Amount: 4,400,000",
            ],
            angle=2.5,
            blur_radius=3.2,
            text_gray=125,
            bg_color=(220, 220, 218),
        )
    )
    created.append(
        _write_scanned_png(
            "inv_14_glare_washout.png",
            [
                "FLASH GLARE PHOTOGRAPHED INVOICE",
                "Invoice No: INV-2026-0014",
                "Date: 14/12/2026",
                "Seller: An Khang Equipment Co",
                "MST: 0315566778",
                "Subtotal: 7,500,000",
                "VAT (10%): 750,000",
                "Total Amount: 8,250,000",
            ],
            angle=-1.8,
            blur_radius=1.6,
            glare=True,
        )
    )
    created.append(
        _write_scanned_png(
            "inv_15_tilted_extreme.png",
            [
                "SKEWED CAMERA CAPTURE",
                "Invoice No: INV-2026-0015",
                "Date: 15/12/2026",
                "Seller: Metro Courier Vietnam",
                "MST: 0308877119",
                "Total Amount: 3,300,000",
            ],
            angle=-12.5,
            blur_radius=1.9,
            text_gray=95,
        )
    )
    created.append(
        _write_scanned_png(
            "inv_16_noisy_thermal.png",
            [
                "FADED THERMAL RECEIPT",
                "Invoice No: INV-2026-0016",
                "Date: 16/12/2026",
                "Seller: CityPark Fuel Station",
                "MST: 0306655992",
                "Total Amount: 1,150,000",
            ],
            angle=1.5,
            blur_radius=2.2,
            text_gray=115,
            bg_color=(232, 230, 224),
            noise_level=0.22,
            seed=99,
        )
    )

    # ------------------------------------------------------------------
    # Group 3: 7 Purchase Orders & 4 additional rigged invoices
    # (2 clean pairs + 5 rigged error pairs = 7 reconciliation test cases)
    # ------------------------------------------------------------------
    pos = [
        (
            "po_01_server_parts.pdf",
            [
                "PURCHASE ORDER / DON DAT HANG",
                "PO No: PO-2026-101",
                "Date: 01/12/2026",
                "Vendor: Cong ty TNHH Cong Nghe Sai Gon",
                "MST: 0312345678",
                "Buyer Tax: 0108877665",
                (
                    "Item 1: Enterprise SSD NVMe 2TB | Qty: 4 | "
                    "Unit Price: 3,500,000 | Amount: 14,000,000"
                ),
                "Total Amount: 15,400,000",
            ],
        ),
        (
            "po_02_office_furniture.pdf",
            [
                "PURCHASE ORDER / DON DAT HANG",
                "PO No: PO-2026-102",
                "Date: 02/12/2026",
                "Vendor: Minh Phat Office Supply Co., Ltd",
                "MST: 0305544332",
                "Buyer Tax: 0312345678",
                (
                    "Item 1: Ergonomic Mesh Chair | Qty: 10 | "
                    "Unit Price: 2,200,000 | Amount: 22,000,000"
                ),
                "Total Amount: 33,550,000",
            ],
        ),
        (
            "po_03_cloud_retainer.pdf",
            [
                "PURCHASE ORDER / DON DAT HANG",
                "PO No: PO-2026-103",
                "Date: 04/12/2026",
                "Vendor: VietCloud Infrastructure JSC",
                "MST: 0109988776",
                "Buyer Tax: 0311122334",
                (
                    "Item 1: Managed Kubernetes Cluster | Qty: 1 | "
                    "Unit Price: 8,000,000 | Amount: 8,000,000"
                ),
                "Total Amount: 8,640,000",
            ],
        ),
        (
            "po_04_network_gear.pdf",
            [
                "PURCHASE ORDER / DON DAT HANG",
                "PO No: PO-2026-104",
                "Date: 05/12/2026",
                "Vendor: Apex Networking JSC",
                "MST: 0319001122",
                "Buyer Tax: 0108877665",
                (
                    "Item 1: Managed Switch 48-Port PoE | Qty: 2 | "
                    "Unit Price: 4,000,000 | Amount: 8,000,000"
                ),
                "Total Amount: 8,800,000",
            ],
        ),
        (
            "po_05_workstations.pdf",
            [
                "PURCHASE ORDER / DON DAT HANG",
                "PO No: PO-2026-105",
                "Date: 06/12/2026",
                "Vendor: TechPro Hardware Co., Ltd",
                "MST: 0319002233",
                "Buyer Tax: 0108877665",
                (
                    "Item 1: ThinkPad Laptop 32GB | Qty: 5 | "
                    "Unit Price: 20,000,000 | Amount: 100,000,000"
                ),
                "Total Amount: 110,000,000",
            ],
        ),
        (
            "po_06_cabling_audit.pdf",
            [
                "PURCHASE ORDER / DON DAT HANG",
                "PO No: PO-2026-106",
                "Date: 07/12/2026",
                "Vendor: NetCable Engineering Co",
                "MST: 0319003344",
                "Buyer Tax: 0108877665",
                (
                    "Item 1: Cat6A Patch Panel 24-Port | Qty: 2 | "
                    "Unit Price: 3,000,000 | Amount: 6,000,000"
                ),
                "Total Amount: 6,600,000",
            ],
        ),
        (
            "po_07_security_svc.pdf",
            [
                "PURCHASE ORDER / DON DAT HANG",
                "PO No: PO-2026-107",
                "Date: 08/12/2026",
                "Vendor: ShieldSec Vietnam Co., Ltd",
                "MST: 0319900112",
                "Buyer Tax: 0108877665",
                (
                    "Item 1: Penetration Testing Package | Qty: 1 | "
                    "Unit Price: 18,000,000 | Amount: 18,000,000"
                ),
                "Total Amount: 19,800,000",
            ],
        ),
    ]
    for fname, lines in pos:
        created.append(_write_pdf(fname, [lines]))

    rigged_invoices = [
        (
            "inv_17_price_mismatch.pdf",
            [
                "VAT INVOICE / HOA DON GTGT",
                "Invoice No: INV-2026-0017",
                "Date: 17/12/2026",
                "Seller: Apex Networking JSC",
                "MST: 0319001122",
                "Buyer Tax: 0108877665",
                (
                    "Item 1: Managed Switch 48-Port PoE | Qty: 2 | "
                    "Unit Price: 4,800,000 | Amount: 9,600,000"
                ),
                "Subtotal: 9,600,000",
                "VAT (10%): 960,000",
                "Total Amount: 10,560,000",
            ],
        ),
        (
            "inv_18_qty_overbilled.pdf",
            [
                "VAT INVOICE / HOA DON GTGT",
                "Invoice No: INV-2026-0018",
                "Date: 18/12/2026",
                "Seller: TechPro Hardware Co., Ltd",
                "MST: 0319002233",
                "Buyer Tax: 0108877665",
                (
                    "Item 1: ThinkPad Laptop 32GB | Qty: 7 | "
                    "Unit Price: 20,000,000 | Amount: 140,000,000"
                ),
                "Subtotal: 140,000,000",
                "VAT (10%): 14,000,000",
                "Total Amount: 154,000,000",
            ],
        ),
        (
            "inv_19_math_mismatch.pdf",
            [
                "VAT INVOICE / HOA DON GTGT",
                "Invoice No: INV-2026-0019",
                "Date: 19/12/2026",
                "Seller: NetCable Engineering Co",
                "MST: 0319003344",
                "Buyer Tax: 0108877665",
                (
                    "Item 1: Cat6A Patch Panel 24-Port | Qty: 2 | "
                    "Unit Price: 3,000,000 | Amount: 6,500,000"
                ),
                "Subtotal: 6,500,000",
                "VAT (10%): 650,000",
                "Total Amount: 7,500,000",
            ],
        ),
        (
            "inv_20_tax_mismatch.pdf",
            [
                "VAT INVOICE / HOA DON GTGT",
                "Invoice No: INV-2026-0020",
                "Date: 20/12/2026",
                "Seller: ShieldSec Vietnam Co., Ltd",
                "MST: 0319900999",
                "Buyer Tax: 0108877665",
                (
                    "Item 1: Penetration Testing Package | Qty: 1 | "
                    "Unit Price: 18,000,000 | Amount: 18,000,000"
                ),
                "Subtotal: 18,000,000",
                "VAT (10%): 1,800,000",
                "Total Amount: 19,800,000",
            ],
        ),
    ]
    for fname, lines in rigged_invoices:
        created.append(_write_pdf(fname, [lines]))

    # ------------------------------------------------------------------
    # Group 4: 4 synthetic PII/sensitive documents for AegisGate redaction check
    # ------------------------------------------------------------------
    pii_docs = [
        (
            "inv_21_pii_email_phone.pdf",
            [
                "VAT INVOICE / HOA DON GTGT",
                "Invoice No: INV-2026-0021",
                "Date: 21/12/2026",
                "Seller: Synthetic Contact Demo Co",
                "MST: 0312223334",
                "Buyer Tax: 0108877665",
                "Contact Email: ketoan.demo@example.com",
                "Hotline Phone: 0901234567",
                (
                    "Item 1: Support Retainer Package | Qty: 1 | "
                    "Unit Price: 5,000,000 | Amount: 5,000,000"
                ),
                "Subtotal: 5,000,000",
                "VAT (10%): 500,000",
                "Total Amount: 5,500,000",
            ],
        ),
        (
            "inv_22_pii_card_email.pdf",
            [
                "VAT INVOICE / PAYMENT RECEIPT",
                "Invoice No: INV-2026-0022",
                "Date: 21/12/2026",
                "Seller: Synthetic Billing Corp",
                "MST: 0312224445",
                "Buyer Tax: 0108877665",
                "Card Paid: 4242 4242 4242 4242",
                "Billing Email: billing-test@example.org",
                (
                    "Item 1: Annual Backup Storage | Qty: 1 | "
                    "Unit Price: 6,000,000 | Amount: 6,000,000"
                ),
                "Subtotal: 6,000,000",
                "VAT (10%): 600,000",
                "Total Amount: 6,600,000",
            ],
        ),
        (
            "inv_23_pii_cccd_phone.pdf",
            [
                "SERVICE INVOICE / SYNTHETIC PII",
                "Invoice No: INV-2026-0023",
                "Date: 22/12/2026",
                "Seller: Demo Legal Advisory Co",
                "MST: 0312225556",
                "Buyer Tax: 0108877665",
                "CCCD: 079099000123",
                "Mobile: +84 912 345 678",
                (
                    "Item 1: Contract Compliance Review | Qty: 1 | "
                    "Unit Price: 7,000,000 | Amount: 7,000,000"
                ),
                "Subtotal: 7,000,000",
                "VAT (10%): 700,000",
                "Total Amount: 7,700,000",
            ],
        ),
        (
            "inv_24_pii_apikey_contract.pdf",
            [
                "SERVICE CONTRACT / HOP DONG DICH VU",
                "Contract No: CTR-2026-0024",
                "Date: 22/12/2026",
                "Party A: Synthetic AI Client Ltd",
                "MST: 0312226667",
                "Party B Tax: 0108877665",
                f"Sandbox Integration Key: {synthetic_key}",
                "Security Contact: sec-ops@example.net",
                "Value: 12,000,000",
            ],
        ),
    ]
    for fname, lines in pii_docs:
        created.append(_write_pdf(fname, [lines]))

    ground_truth = {
        "dataset_version": "week10-v1",
        "description": (
            "Synthetic-only Golden Dataset (zero real company/PII data): "
            "10 clean digital PDFs, 6 degraded PNG scans, 7 PO-Invoice pairs "
            "(2 clean + 5 rigged), and 4 synthetic PII redaction test docs."
        ),
        "documents": [
            {
                "file": "inv_01_saigon_tech.pdf",
                "doc_type": "invoice",
                "group": "group1_digital",
                "pages": 1,
                "expected_status": "EXTRACTED",
                "expected_rule_status": "PASSED",
                "fields": {
                    "invoice_number": "INV-2026-0001",
                    "issue_date": "08/12/2026",
                    "seller_tax_code": "0312345678",
                    "subtotal": "14000000",
                    "vat_amount": "1400000",
                    "total_amount": "15400000",
                },
                "line_items": [
                    {
                        "name": "Enterprise SSD NVMe 2TB",
                        "qty": "4",
                        "unit_price": "3500000",
                        "amount": "14000000",
                    }
                ],
            },
            {
                "file": "inv_02_cloud_infra.pdf",
                "doc_type": "invoice",
                "group": "group1_digital",
                "pages": 1,
                "expected_status": "EXTRACTED",
                "expected_rule_status": "PASSED",
                "fields": {
                    "invoice_number": "INV-2026-0002",
                    "issue_date": "08/12/2026",
                    "seller_tax_code": "0109988776",
                    "subtotal": "8000000",
                    "vat_amount": "640000",
                    "total_amount": "8640000",
                },
                "line_items": [
                    {
                        "name": "Managed Kubernetes Cluster",
                        "qty": "1",
                        "unit_price": "8000000",
                        "amount": "8000000",
                    }
                ],
            },
            {
                "file": "inv_03_multi_items.pdf",
                "doc_type": "invoice",
                "group": "group1_digital",
                "pages": 1,
                "expected_status": "EXTRACTED",
                "expected_rule_status": "PASSED",
                "fields": {
                    "invoice_number": "INV-2026-0003",
                    "issue_date": "05/12/2026",
                    "seller_tax_code": "0305544332",
                    "subtotal": "30500000",
                    "vat_amount": "3050000",
                    "total_amount": "33550000",
                },
                "line_items": [
                    {
                        "name": "Ergonomic Mesh Chair",
                        "qty": "10",
                        "unit_price": "2200000",
                        "amount": "22000000",
                    },
                    {
                        "name": "Dual Monitor Arm",
                        "qty": "10",
                        "unit_price": "850000",
                        "amount": "8500000",
                    },
                ],
            },
            {
                "file": "inv_04_logistics.pdf",
                "doc_type": "invoice",
                "group": "group1_digital",
                "pages": 1,
                "expected_status": "EXTRACTED",
                "expected_rule_status": "PASSED",
                "fields": {
                    "invoice_number": "INV-2026-0004",
                    "issue_date": "06/12/2026",
                    "seller_tax_code": "0316677889",
                    "subtotal": "12500000",
                    "vat_amount": "1000000",
                    "total_amount": "13500000",
                },
                "line_items": [
                    {
                        "name": "Cold-Chain Delivery HCMC-HN",
                        "qty": "2",
                        "unit_price": "6250000",
                        "amount": "12500000",
                    }
                ],
            },
            {
                "file": "inv_05_consulting.pdf",
                "doc_type": "invoice",
                "group": "group1_digital",
                "pages": 1,
                "expected_status": "EXTRACTED",
                "expected_rule_status": "PASSED",
                "fields": {
                    "invoice_number": "INV-2026-0005",
                    "issue_date": "07/12/2026",
                    "seller_tax_code": "0104455667",
                    "subtotal": "25000000",
                    "vat_amount": "2500000",
                    "total_amount": "27500000",
                },
                "line_items": [
                    {
                        "name": "Security Audit & DevSecOps Retainer",
                        "qty": "1",
                        "unit_price": "25000000",
                        "amount": "25000000",
                    }
                ],
            },
            {
                "file": "inv_06_2pages.pdf",
                "doc_type": "invoice",
                "group": "group1_digital",
                "pages": 2,
                "expected_status": "EXTRACTED",
                "expected_rule_status": "PASSED",
                "fields": {
                    "invoice_number": "INV-2026-0006",
                    "issue_date": "08/12/2026",
                    "seller_tax_code": "0307788990",
                    "subtotal": "28000000",
                    "vat_amount": "2800000",
                    "total_amount": "30800000",
                },
                "line_items": [
                    {
                        "name": "Barcode Thermal Printer",
                        "qty": "5",
                        "unit_price": "3200000",
                        "amount": "16000000",
                    },
                    {
                        "name": "Handheld Wireless Scanner",
                        "qty": "8",
                        "unit_price": "1500000",
                        "amount": "12000000",
                    },
                ],
            },
            {
                "file": "inv_07_3pages.pdf",
                "doc_type": "invoice",
                "group": "group1_digital",
                "pages": 3,
                "expected_status": "EXTRACTED",
                "expected_rule_status": "PASSED",
                "fields": {
                    "invoice_number": "INV-2026-0007",
                    "issue_date": "08/12/2026",
                    "seller_tax_code": "0318899001",
                    "subtotal": "33500000",
                    "vat_amount": "2680000",
                    "total_amount": "36180000",
                },
                "line_items": [
                    {
                        "name": "Corrugated Carton Box Type A",
                        "qty": "2000",
                        "unit_price": "12000",
                        "amount": "24000000",
                    },
                    {
                        "name": "Bio-degradable Stretch Film",
                        "qty": "100",
                        "unit_price": "95000",
                        "amount": "9500000",
                    },
                ],
            },
            {
                "file": "inv_10_telecom_vn.pdf",
                "doc_type": "invoice",
                "group": "group1_digital",
                "pages": 1,
                "expected_status": "EXTRACTED",
                "expected_rule_status": "PASSED",
                "fields": {
                    "invoice_number": "INV-2026-0010",
                    "issue_date": "10/12/2026",
                    "seller_tax_code": "0317788001",
                    "subtotal": "11000000",
                    "vat_amount": "1100000",
                    "total_amount": "12100000",
                },
                "line_items": [
                    {
                        "name": "Dedicated Fiber Leased Line 500Mbps",
                        "qty": "1",
                        "unit_price": "9500000",
                        "amount": "9500000",
                    },
                    {
                        "name": "Static IPv4 Block /28",
                        "qty": "1",
                        "unit_price": "1500000",
                        "amount": "1500000",
                    },
                ],
            },
            {
                "file": "inv_11_saas_usd.pdf",
                "doc_type": "invoice",
                "group": "group1_digital",
                "pages": 1,
                "expected_status": "EXTRACTED",
                "expected_rule_status": "PASSED",
                "fields": {
                    "invoice_number": "INV-2026-0011",
                    "issue_date": "11/12/2026",
                    "seller_tax_code": "0107766554",
                    "subtotal": "354.00",
                    "vat_amount": "35.40",
                    "total_amount": "389.40",
                },
                "line_items": [
                    {
                        "name": "Observability Seat License",
                        "qty": "12",
                        "unit_price": "29.50",
                        "amount": "354.00",
                    }
                ],
            },
            {
                "file": "inv_12_factory_2pages.pdf",
                "doc_type": "invoice",
                "group": "group1_digital",
                "pages": 2,
                "expected_status": "EXTRACTED",
                "expected_rule_status": "PASSED",
                "fields": {
                    "invoice_number": "INV-2026-0012",
                    "issue_date": "12/12/2026",
                    "seller_tax_code": "0370112233",
                    "subtotal": "33500000",
                    "vat_amount": "2680000",
                    "total_amount": "36180000",
                },
                "line_items": [
                    {
                        "name": "PLC Controller Module S7",
                        "qty": "2",
                        "unit_price": "11000000",
                        "amount": "22000000",
                    },
                    {
                        "name": "Photoelectric Sensor Kit",
                        "qty": "10",
                        "unit_price": "650000",
                        "amount": "6500000",
                    },
                    {
                        "name": "DIN Rail Power Supply 24V",
                        "qty": "4",
                        "unit_price": "1250000",
                        "amount": "5000000",
                    },
                ],
            },
            # Group 2: 6 hard PNG scans
            {
                "file": "inv_08_tilted_scan.png",
                "doc_type": "invoice",
                "group": "group2_hard_scan",
                "pages": 1,
                "expected_status": "NEEDS_REVIEW",
                "challenge": "tilted_4.5deg",
                "fields": {
                    "invoice_number": "INV-2026-0008",
                    "seller_tax_code": "0314455999",
                    "total_amount": "11000000",
                },
            },
            {
                "file": "inv_09_blurry_receipt.png",
                "doc_type": "invoice",
                "group": "group2_hard_scan",
                "pages": 1,
                "expected_status": "NEEDS_REVIEW",
                "challenge": "tilted_-3.2deg_blur_1.8",
                "fields": {
                    "invoice_number": "INV-2026-0009",
                    "seller_tax_code": "0301122998",
                    "total_amount": "1980000",
                },
            },
            {
                "file": "inv_13_heavy_blur.png",
                "doc_type": "invoice",
                "group": "group2_hard_scan",
                "pages": 1,
                "expected_status": "NEEDS_REVIEW",
                "challenge": "heavy_blur_low_contrast",
                "fields": {
                    "invoice_number": "INV-2026-0013",
                    "seller_tax_code": "0313322110",
                    "total_amount": "4400000",
                },
            },
            {
                "file": "inv_14_glare_washout.png",
                "doc_type": "invoice",
                "group": "group2_hard_scan",
                "pages": 1,
                "expected_status": "NEEDS_REVIEW",
                "challenge": "flash_glare_washout",
                "fields": {
                    "invoice_number": "INV-2026-0014",
                    "seller_tax_code": "0315566778",
                    "total_amount": "8250000",
                },
            },
            {
                "file": "inv_15_tilted_extreme.png",
                "doc_type": "invoice",
                "group": "group2_hard_scan",
                "pages": 1,
                "expected_status": "NEEDS_REVIEW",
                "challenge": "tilted_-12.5deg_blur_1.9",
                "fields": {
                    "invoice_number": "INV-2026-0015",
                    "seller_tax_code": "0308877119",
                    "total_amount": "3300000",
                },
            },
            {
                "file": "inv_16_noisy_thermal.png",
                "doc_type": "invoice",
                "group": "group2_hard_scan",
                "pages": 1,
                "expected_status": "NEEDS_REVIEW",
                "challenge": "faded_thermal_noise_blur",
                "fields": {
                    "invoice_number": "INV-2026-0016",
                    "seller_tax_code": "0306655992",
                    "total_amount": "1150000",
                },
            },
            # Group 4: 4 synthetic PII documents
            {
                "file": "inv_21_pii_email_phone.pdf",
                "doc_type": "invoice",
                "group": "group4_pii",
                "pages": 1,
                "expected_pii_types": ["EMAIL", "PHONE"],
            },
            {
                "file": "inv_22_pii_card_email.pdf",
                "doc_type": "invoice",
                "group": "group4_pii",
                "pages": 1,
                "expected_pii_types": ["CREDIT_CARD", "EMAIL"],
            },
            {
                "file": "inv_23_pii_cccd_phone.pdf",
                "doc_type": "invoice",
                "group": "group4_pii",
                "pages": 1,
                "expected_pii_types": ["CCCD", "PHONE"],
            },
            {
                "file": "inv_24_pii_apikey_contract.pdf",
                "doc_type": "contract",
                "group": "group4_pii",
                "pages": 1,
                "expected_pii_types": ["API_KEY", "EMAIL"],
            },
        ],
        "reconciliation_pairs": [
            {
                "pair_id": "pair_clean_01",
                "po_file": "po_01_server_parts.pdf",
                "invoice_file": "inv_01_saigon_tech.pdf",
                "expected_status": "MATCHED",
                "expected_discrepancies": [],
                "expected_rule_issues": [],
            },
            {
                "pair_id": "pair_clean_02",
                "po_file": "po_03_cloud_retainer.pdf",
                "invoice_file": "inv_02_cloud_infra.pdf",
                "expected_status": "MATCHED",
                "expected_discrepancies": [],
                "expected_rule_issues": [],
            },
            {
                "pair_id": "pair_rigged_unordered",
                "po_file": "po_02_office_furniture.pdf",
                "invoice_file": "inv_03_multi_items.pdf",
                "expected_status": "DISCREPANCY",
                "expected_discrepancies": ["UNORDERED_ITEM"],
                "expected_rule_issues": [],
            },
            {
                "pair_id": "pair_rigged_price",
                "po_file": "po_04_network_gear.pdf",
                "invoice_file": "inv_17_price_mismatch.pdf",
                "expected_status": "DISCREPANCY",
                "expected_discrepancies": ["PRICE_MISMATCH"],
                "expected_rule_issues": [],
            },
            {
                "pair_id": "pair_rigged_qty",
                "po_file": "po_05_workstations.pdf",
                "invoice_file": "inv_18_qty_overbilled.pdf",
                "expected_status": "DISCREPANCY",
                "expected_discrepancies": ["QTY_OVERBILLED"],
                "expected_rule_issues": [],
            },
            {
                "pair_id": "pair_rigged_math",
                "po_file": "po_06_cabling_audit.pdf",
                "invoice_file": "inv_19_math_mismatch.pdf",
                "expected_status": "MATCHED",
                "expected_discrepancies": [],
                "expected_rule_issues": ["LINE_ITEM_MATH", "VAT_TOTAL_MATCH"],
            },
            {
                "pair_id": "pair_rigged_tax",
                "po_file": "po_07_security_svc.pdf",
                "invoice_file": "inv_20_tax_mismatch.pdf",
                "expected_status": "DISCREPANCY",
                "expected_discrepancies": ["TAX_ID_MISMATCH"],
                "expected_rule_issues": [],
            },
        ],
    }
    gt_path = SAMPLES_DIR / "ground_truth.json"
    gt_path.write_text(
        json.dumps(ground_truth, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return created


if __name__ == "__main__":
    paths = generate_all_samples()
    print(f"Generated {len(paths)} sample documents + ground_truth.json under {SAMPLES_DIR}")
