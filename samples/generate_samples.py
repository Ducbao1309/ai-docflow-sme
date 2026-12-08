"""Generate 12 realistic SME sample PDFs & PNGs (invoices, multi-page, POs, tilted/noisy scans)."""

from __future__ import annotations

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


def _write_tilted_png(
    filename: str,
    lines: list[str],
    *,
    angle: float = 4.0,
    blur_radius: float = 0.0,
) -> Path:
    img = Image.new("RGB", (1100, 1400), color=(250, 250, 248))
    draw = ImageDraw.Draw(img)
    font_title = ImageFont.load_default(size=34)
    font_body = ImageFont.load_default(size=24)

    y = 70
    for idx, line in enumerate(lines):
        font = font_title if idx == 0 else font_body
        draw.text((64, y), line, fill=(25, 25, 30), font=font)
        y += 58 if idx == 0 else 44

    if angle:
        img = img.rotate(angle, expand=True, fillcolor=(238, 238, 236))
    if blur_radius > 0:
        img = img.filter(ImageFilter.GaussianBlur(radius=blur_radius))

    out = SAMPLES_DIR / filename
    img.save(out, format="PNG")
    return out


def generate_all_samples() -> list[Path]:
    """Create 12 diverse synthetic SME proof documents under samples/."""
    created: list[Path] = []

    invoices_1p = [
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
    ]
    for fname, lines in invoices_1p:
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
    ]
    for fname, lines in pos:
        created.append(_write_pdf(fname, [lines]))

    created.append(
        _write_tilted_png(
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
        _write_tilted_png(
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
    return created


if __name__ == "__main__":
    paths = generate_all_samples()
    print(f"Generated {len(paths)} sample documents under {SAMPLES_DIR}")
