# Download nationwide filings in small batches, extract every printed figure,
# then delete the PDF. The cninfo link stays on each row. Disk cannot hold
# another full copy of the notices on top of the retail archive.

import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed, wait
from pathlib import Path

from download_pdfs import download
from parse_pdfs import CELL_FIELDS, PARSED_FIELDS, STATEMENT_FIELDS

ROOT = Path(__file__).resolve().parent
INDEX = ROOT / "national_announcements.jsonl"
PDF_DIR = ROOT / "pdf"
DONE = ROOT / "parsed_announcements.csv"
CELLS = ROOT / "cells_national.csv"
STATEMENTS = ROOT / "statements_national.csv"
PARSED = ROOT / "parsed_national.csv"
MONEY = ("收入", "成本", "销售", "金额", "利润")
NOT_MONEY = ("率", "增减", "同比", "环比", "家", "面积", "㎡", "平方米", "量")
ORDER = (
    "经营数据",
    "经营情况简报",
    "生产经营",
    "产销",
    "经营快报",
    "销售情况",
    "运营数据",
    "经营情况",
    "业绩快报",
    "业绩预告",
)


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


def already(extra):
    done = set()
    for path in (DONE, PARSED, extra):
        if not path.exists() or path.stat().st_size == 0:
            continue
        with path.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                status = row.get("status") or ""
                if status and status != "missing-pdf" and not status.startswith("error"):
                    done.add(row["announcement_id"])
    return done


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


def parse_one(meta):
    from parse_pdfs import parse_pdf

    path = PDF_DIR / f"{meta['announcement_id']}.pdf"
    if not path.exists() or path.stat().st_size < 1000:
        return [], [], empty_summary(meta, "missing-pdf")
    try:
        return parse_pdf(path, meta)
    except Exception as exc:
        return [], [], empty_summary(meta, f"error:{exc}")


def load_rows(done, index):
    grouped = {name: [] for name in ORDER}
    rest = []
    for line in index.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row["announcement_id"] in done:
            continue
        try:
            size_kb = float(row.get("adjunct_size") or 0)
        except (TypeError, ValueError):
            size_kb = 0
        if size_kb > 2000:
            continue
        bucket = grouped.get(row.get("series"))
        if bucket is None:
            rest.append(row)
        else:
            bucket.append(row)
    rows = []
    for name in ORDER:
        rows.extend(grouped[name])
    rows.extend(rest)
    return rows


def main():
    index = Path(sys.argv[1]) if len(sys.argv) > 1 else INDEX
    cells_path = Path(sys.argv[2]) if len(sys.argv) > 2 else CELLS
    statement_path = Path(sys.argv[3]) if len(sys.argv) > 3 else STATEMENTS
    parsed_path = Path(sys.argv[4]) if len(sys.argv) > 4 else PARSED
    done = already(parsed_path)
    rows = load_rows(done, index)
    print(f"to pull {len(rows)} already {len(done)}", flush=True)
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
    batch_size = 40
    for start in range(0, len(rows), batch_size):
        batch = rows[start : start + batch_size]
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(download, batch))
        pool = ProcessPoolExecutor(max_workers=2)
        try:
            futures = {pool.submit(parse_one, meta): meta for meta in batch}
            done, pending = wait(futures, timeout=120)
            for future in done:
                try:
                    cells, statements, summary = future.result()
                except Exception as exc:
                    meta = futures[future]
                    parsed_writer.writerow(empty_summary(meta, f"error:{exc}"))
                    finished += 1
                    continue
                for row in cells:
                    cell_writer.writerow(fill_unit(row))
                for row in statements:
                    statement_writer.writerow(row)
                parsed_writer.writerow(summary)
                cell_count += len(cells)
                statement_count += len(statements)
                finished += 1
            for future in pending:
                meta = futures[future]
                parsed_writer.writerow(empty_summary(meta, "error:timeout"))
                finished += 1
                print("timeout", meta["announcement_id"], flush=True)
        except Exception as exc:
            print(f"batch {start} failed: {exc}", flush=True)
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
            processes = getattr(pool, "_processes", None) or {}
            for process in processes.values():
                process.terminate()
        for meta in batch:
            path = PDF_DIR / f"{meta['announcement_id']}.pdf"
            if path.exists():
                try:
                    path.unlink()
                except OSError:
                    pass
        cell_handle.flush()
        statement_handle.flush()
        parsed_handle.flush()
        print(
            f"{min(start + batch_size, len(rows))}/{len(rows)} cells={cell_count} statements={statement_count}",
            flush=True,
        )
    cell_handle.close()
    statement_handle.close()
    parsed_handle.close()
    print(f"wrote cells={cell_count} statements={statement_count} files={finished}", flush=True)


if __name__ == "__main__":
    main()
