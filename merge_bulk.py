# Append the bulk extract onto the retail tables. Fills a money unit from
# the line above the table when the header itself has none. Does not invent
# a unit when that line is missing.

import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MONEY = ("收入", "成本", "销售", "金额")
NOT_MONEY = ("率", "增减", "同比", "环比", "家", "面积", "㎡", "平方米")


def fill_unit(row):
    if row.get("unit"):
        return row
    label = row.get("col_label") or ""
    note = row.get("unit_note") or ""
    if any(word in label for word in NOT_MONEY):
        return row
    if not any(word in label for word in MONEY):
        return row
    if "万元" in note:
        row["unit"] = "万元"
    elif "亿元" in note:
        row["unit"] = "亿元"
    elif "元" in note:
        row["unit"] = "元"
    return row


def append_csv(source, dest, transform=None):
    with dest.open(encoding="utf-8-sig", newline="") as existing:
        fields = next(csv.reader(existing))
    with source.open(encoding="utf-8-sig", newline="") as src:
        reader = csv.DictReader(src)
        with dest.open("a", encoding="utf-8-sig", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=fields, extrasaction="ignore")
            count = 0
            filled = 0
            for row in reader:
                if transform:
                    before = row.get("unit")
                    row = transform(row)
                    if not before and row.get("unit"):
                        filled += 1
                writer.writerow(row)
                count += 1
    return count, filled


def main():
    marker = ROOT / "merge_bulk.done"
    if marker.exists():
        print("already merged")
        return
    cell_count, filled = append_csv(ROOT / "cells_bulk.csv", ROOT / "cells.csv", fill_unit)
    statement_count, _ = append_csv(ROOT / "statements_bulk.csv", ROOT / "statements.csv")
    parsed_count, _ = append_csv(ROOT / "parsed_bulk.csv", ROOT / "parsed_announcements.csv")
    print(f"appended cells={cell_count} unit_filled={filled} statements={statement_count} parsed={parsed_count}")

    status_counts = Counter()
    kind_cells = Counter()
    dates = []
    companies = set()
    with (ROOT / "parsed_announcements.csv").open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            status_counts[row["status"]] += 1
            if row["publish_date"]:
                dates.append(row["publish_date"])
            if row["sec_code"]:
                companies.add(row["sec_code"])
    print("status", dict(status_counts))
    print("companies", len(companies), "dates", min(dates), max(dates))

    with (ROOT / "cells.csv").open(encoding="utf-8-sig", newline="") as handle:
        total_cells = 0
        for row in csv.DictReader(handle):
            total_cells += 1
            title = row["title"]
            if "季度报告" in title:
                kind_cells["quarterly"] += 1
            elif "经营数据" in title:
                kind_cells["operating"] += 1
            elif "经营情况简报" in title:
                kind_cells["brief"] += 1
            else:
                kind_cells["other"] += 1
    print("cells", total_cells, dict(kind_cells))

    filings = Counter()
    for name in ("announcements.jsonl", "bulk_announcements.jsonl"):
        for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
            if line.strip():
                filings[json.loads(line)["sec_code"]] += 1
    companies_path = ROOT / "companies.csv"
    with companies_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
        fields = list(rows[0].keys()) if rows else []
    with_filings = 0
    for row in rows:
        row["announcements"] = str(filings.get(row["sec_code"], 0))
        if filings.get(row["sec_code"], 0):
            with_filings += 1
    with companies_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print("industry_with_filings", with_filings)

    pdf_bytes = sum(p.stat().st_size for p in (ROOT / "pdf").glob("*.pdf"))
    print("pdf_bytes", pdf_bytes, "pdfs", sum(1 for _ in (ROOT / "pdf").glob("*.pdf")))
    marker.write_text("ok\n", encoding="utf-8")


if __name__ == "__main__":
    main()
