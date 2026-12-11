# Append the gap extract once. Does not touch rows already in the main tables.

import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MARKER = ROOT / "append_gap.done"


def append_csv(source, dest):
    if not source.exists() or source.stat().st_size == 0:
        return 0
    with dest.open(encoding="utf-8-sig", newline="") as existing:
        fields = next(csv.reader(existing))
    count = 0
    with source.open(encoding="utf-8-sig", newline="") as src, dest.open("a", encoding="utf-8-sig", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=fields, extrasaction="ignore")
        for row in csv.DictReader(src):
            writer.writerow(row)
            count += 1
    return count


def kind(title):
    if "季度报告" in title:
        return "季度报告"
    if "业绩快报" in title:
        return "业绩快报"
    if "业绩预告" in title:
        return "业绩预告"
    if "经营数据" in title:
        return "经营数据"
    if "经营情况简报" in title or "经营简报" in title:
        return "经营简报"
    if "发电量" in title or "售电量" in title:
        return "发电量"
    if "门店" in title:
        return "门店"
    if "主要财务数据" in title:
        return "主要财务数据"
    return "其他经营公告"


def main():
    if MARKER.exists():
        print("already appended")
        return
    print("cells", append_csv(ROOT / "cells_gap.csv", ROOT / "cells.csv"))
    print("statements", append_csv(ROOT / "statements_gap.csv", ROOT / "statements.csv"))
    print("parsed", append_csv(ROOT / "parsed_gap.csv", ROOT / "parsed_announcements.csv"))
    filings = Counter()
    cells = Counter()
    companies = set()
    dates = []
    unaudited = cites = with_cells = prose = 0
    status_counts = Counter()
    with (ROOT / "parsed_announcements.csv").open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            status_counts[row["status"]] += 1
            filings[kind(row["title"])] += 1
            if row["sec_code"]:
                companies.add(row["sec_code"])
            if row["publish_date"]:
                dates.append(row["publish_date"])
            if row["unaudited"] == "True":
                unaudited += 1
            if row["cites_retail_rule"] == "True":
                cites += 1
            cell_n = int(row["cells"] or 0)
            statement_n = int(row["statements"] or 0)
            if cell_n:
                with_cells += 1
            if cell_n == 0 and statement_n:
                prose += 1
    total_cells = 0
    with (ROOT / "cells.csv").open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            total_cells += 1
            cells[kind(row["title"])] += 1
    statements = 0
    with (ROOT / "statements.csv").open(encoding="utf-8-sig", newline="") as handle:
        for _ in csv.DictReader(handle):
            statements += 1
    summary = {
        "announcements": sum(status_counts.values()),
        "companies_with_filings": len(companies),
        "cells": total_cells,
        "cells_by_title": dict(cells),
        "statements": statements,
        "filings_with_cells": with_cells,
        "filings_prose_only": prose,
        "filings_by_title": dict(filings),
        "publish_date_min": min(dates) if dates else "",
        "publish_date_max": max(dates) if dates else "",
        "pdf_bytes": sum(path.stat().st_size for path in (ROOT / "pdf").glob("*.pdf")),
        "pdfs_kept": sum(1 for _ in (ROOT / "pdf").glob("*.pdf")),
        "cites_retail_rule": cites,
        "unaudited": unaudited,
        "status": dict(status_counts),
    }
    (ROOT / "status.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    MARKER.write_text("ok\n", encoding="utf-8")


if __name__ == "__main__":
    main()
