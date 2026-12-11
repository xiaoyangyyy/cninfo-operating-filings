import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from parse_pdfs import parse_pdf

ROOT = Path(__file__).resolve().parent / "sample"
SAMPLES = {
    "1225649280": {
        "sec_code": "600859",
        "sec_name": "王府井",
        "publish_date": "2026-10-31",
        "title": "王府井2026年第三季度经营数据公告",
        "pdf_url": "https://static.cninfo.com.cn/finalpage/2026-10-31/1225649280.PDF",
    },
    "1224773631": {
        "sec_code": "601010",
        "sec_name": "文峰股份",
        "publish_date": "2025-10-31",
        "title": "文峰2025年1-9月经营数据公告",
        "pdf_url": "http://static.cninfo.com.cn/finalpage/2025-10-31/1224773631.PDF",
    },
    "1225231614": {
        "sec_code": "603719",
        "sec_name": "良品铺子",
        "publish_date": "2026-04-29",
        "title": "良品铺子2026年第一季度主要经营数据公告",
        "pdf_url": "https://static.cninfo.com.cn/finalpage/2026-04-29/1225231614.PDF",
    },
}


def main():
    for announcement_id, meta in SAMPLES.items():
        meta = dict(meta)
        meta["announcement_id"] = announcement_id
        cells, statements, summary = parse_pdf(ROOT / f"{announcement_id}.PDF", meta)
        print(
            announcement_id,
            summary["status"],
            "tables",
            summary["tables"],
            "cells",
            summary["cells"],
            "statements",
            summary["statements"],
            "rule",
            summary["cites_retail_rule"],
        )
        for cell in cells:
            print(
                " ",
                cell["page"],
                cell["section"][:24],
                "|",
                cell["row_label"][:36],
                "|",
                cell["col_label"][:32],
                "|",
                cell["value_raw"],
                "|",
                cell["value_number"],
                cell["direction"],
                cell["unit"],
            )
        for statement in statements:
            print(" ST", statement["text"][:180])
        print()


if __name__ == "__main__":
    main()
