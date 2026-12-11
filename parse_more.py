# Parse bulk_announcements.jsonl into cells_bulk.csv. Skips filings already
# listed in parsed_announcements.csv. Several processes read PDFs at once.

import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from parse_pdfs import CELL_FIELDS, PARSED_FIELDS, STATEMENT_FIELDS

ROOT = Path(__file__).resolve().parent
INDEX = ROOT / "bulk_announcements.jsonl"
PDF_DIR = ROOT / "pdf"
DONE = ROOT / "parsed_announcements.csv"
CELLS = ROOT / "cells_bulk.csv"
STATEMENTS = ROOT / "statements_bulk.csv"
PARSED = ROOT / "parsed_bulk.csv"


def empty_summary(meta, status):
    return {
        "announcement_id": meta["announcement_id"],
        "sec_code": meta["sec_code"],
        "sec_name": meta["sec_name"],
        "publish_date": meta["publish_date"],
        "title": meta["title"],
        "pdf_url": meta["pdf_url"],
        "pages": "",
        "text_chars": "",
        "tables": "",
        "cells": "",
        "statements": "",
        "cites_retail_rule": "",
        "unaudited": "",
        "doc_no": "",
        "status": status,
    }


def work(meta):
    from parse_pdfs import parse_pdf

    path = PDF_DIR / f"{meta['announcement_id']}.pdf"
    if not path.exists() or path.stat().st_size < 1000:
        return [], [], empty_summary(meta, "missing-pdf")
    try:
        return parse_pdf(path, meta)
    except Exception as exc:
        return [], [], empty_summary(meta, f"error:{exc}")


def already_done(extra):
    done = set()
    for path in (DONE, PARSED, extra):
        if not path.exists() or path.stat().st_size == 0:
            continue
        with path.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if row.get("status") == "ok":
                    done.add(row["announcement_id"])
    return done


def main():
    index = Path(sys.argv[1]) if len(sys.argv) > 1 else INDEX
    cells_path = Path(sys.argv[2]) if len(sys.argv) > 2 else CELLS
    statement_path = Path(sys.argv[3]) if len(sys.argv) > 3 else STATEMENTS
    parsed_path = Path(sys.argv[4]) if len(sys.argv) > 4 else PARSED
    done = already_done(parsed_path)
    rows = []
    waiting = 0
    for line in index.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        meta = json.loads(line)
        if meta["announcement_id"] in done:
            continue
        path = PDF_DIR / f"{meta['announcement_id']}.pdf"
        if not path.exists() or path.stat().st_size < 1000:
            waiting += 1
            continue
        rows.append(meta)
    print(f"to parse {len(rows)} already {len(done)} waiting_pdf {waiting}", flush=True)
    if not rows:
        return
    fresh = not cells_path.exists() or cells_path.stat().st_size == 0
    cell_handle = cells_path.open("w" if fresh else "a", encoding="utf-8-sig", newline="")
    statement_handle = statement_path.open("w" if fresh else "a", encoding="utf-8-sig", newline="")
    parsed_handle = parsed_path.open("w" if fresh else "a", encoding="utf-8-sig", newline="")
    cell_writer = csv.DictWriter(cell_handle, fieldnames=CELL_FIELDS, extrasaction="ignore")
    statement_writer = csv.DictWriter(statement_handle, fieldnames=STATEMENT_FIELDS, extrasaction="ignore")
    parsed_writer = csv.DictWriter(parsed_handle, fieldnames=PARSED_FIELDS, extrasaction="ignore")
    if fresh:
        cell_writer.writeheader()
        statement_writer.writeheader()
        parsed_writer.writeheader()
    cell_count = 0
    statement_count = 0
    finished = 0
    try:
        with ProcessPoolExecutor(max_workers=6) as pool:
            futures = [pool.submit(work, meta) for meta in rows]
            for future in as_completed(futures):
                cells, statements, summary = future.result()
                for row in cells:
                    cell_writer.writerow(row)
                for row in statements:
                    statement_writer.writerow(row)
                parsed_writer.writerow(summary)
                cell_count += len(cells)
                statement_count += len(statements)
                finished += 1
                if finished % 100 == 0 or finished == len(rows):
                    cell_handle.flush()
                    statement_handle.flush()
                    parsed_handle.flush()
                    print(
                        f"{finished}/{len(rows)} cells={cell_count} statements={statement_count}",
                        flush=True,
                    )
    except Exception as exc:
        cell_handle.flush()
        statement_handle.flush()
        parsed_handle.flush()
        print(f"stopped at {finished}/{len(rows)}: {exc}", flush=True)
        raise
    cell_handle.close()
    statement_handle.close()
    parsed_handle.close()
    print(f"wrote cells={cell_count} statements={statement_count} files={finished}", flush=True)


if __name__ == "__main__":
    main()
