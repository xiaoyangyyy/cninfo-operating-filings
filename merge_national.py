# Append the nationwide extract onto the main tables. Runs once.

import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MARKER = ROOT / "merge_national.done"


def append_csv(source, dest):
    if not source.exists() or source.stat().st_size == 0:
        return 0
    with dest.open(encoding="utf-8-sig", newline="") as existing:
        fields = next(csv.reader(existing))
    with source.open(encoding="utf-8-sig", newline="") as src, dest.open("a", encoding="utf-8-sig", newline="") as out:
        reader = csv.DictReader(src)
        writer = csv.DictWriter(out, fieldnames=fields, extrasaction="ignore")
        count = 0
        for row in reader:
            writer.writerow(row)
            count += 1
    return count


def main():
    if MARKER.exists():
        print("already merged")
        return
    print("cells", append_csv(ROOT / "cells_national.csv", ROOT / "cells.csv"))
    print("statements", append_csv(ROOT / "statements_national.csv", ROOT / "statements.csv"))
    print("parsed", append_csv(ROOT / "parsed_national.csv", ROOT / "parsed_announcements.csv"))

    status_counts = Counter()
    companies = set()
    dates = []
    unaudited = cites = with_cells = prose = 0
    series_filings = Counter()
    with (ROOT / "parsed_announcements.csv").open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            status_counts[row["status"]] += 1
            if row["sec_code"]:
                companies.add(row["sec_code"])
            if row["publish_date"]:
                dates.append(row["publish_date"])
            if row["unaudited"] == "True":
                unaudited += 1
            if row["cites_retail_rule"] == "True":
                cites += 1
            cells = int(row["cells"] or 0)
            statements = int(row["statements"] or 0)
            if cells:
                with_cells += 1
            if cells == 0 and statements:
                prose += 1
            title = row["title"]
            if "季度报告" in title:
                series_filings["季度报告"] += 1
            elif "业绩快报" in title:
                series_filings["业绩快报"] += 1
            elif "业绩预告" in title:
                series_filings["业绩预告"] += 1
            elif "经营数据" in title:
                series_filings["经营数据"] += 1
            elif "经营情况简报" in title:
                series_filings["经营情况简报"] += 1
            else:
                series_filings["其他经营公告"] += 1
    kind_cells = Counter()
    total_cells = 0
    with (ROOT / "cells.csv").open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            total_cells += 1
            title = row["title"]
            if "季度报告" in title:
                kind_cells["季度报告"] += 1
            elif "业绩快报" in title:
                kind_cells["业绩快报"] += 1
            elif "业绩预告" in title:
                kind_cells["业绩预告"] += 1
            elif "经营数据" in title:
                kind_cells["经营数据"] += 1
            elif "经营情况简报" in title:
                kind_cells["经营情况简报"] += 1
            else:
                kind_cells["其他经营公告"] += 1
    statements = 0
    with (ROOT / "statements.csv").open(encoding="utf-8-sig", newline="") as handle:
        for _ in csv.DictReader(handle):
            statements += 1
    pdf_bytes = sum(path.stat().st_size for path in (ROOT / "pdf").glob("*.pdf"))
    pdfs = sum(1 for _ in (ROOT / "pdf").glob("*.pdf"))
    summary = {
        "announcements": sum(status_counts.values()),
        "companies_with_filings": len(companies),
        "cells": total_cells,
        "cells_by_title": dict(kind_cells),
        "statements": statements,
        "filings_with_cells": with_cells,
        "filings_prose_only": prose,
        "filings_by_title": dict(series_filings),
        "publish_date_min": min(dates) if dates else "",
        "publish_date_max": max(dates) if dates else "",
        "pdf_bytes": pdf_bytes,
        "pdfs_kept": pdfs,
        "cites_retail_rule": cites,
        "unaudited": unaudited,
        "status": dict(status_counts),
    }
    (ROOT / "status.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    MARKER.write_text("ok\n", encoding="utf-8")


if __name__ == "__main__":
    main()
