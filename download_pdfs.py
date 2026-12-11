# Download announcement PDFs listed in announcements.jsonl.

import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INDEX = ROOT / "announcements.jsonl"
PDF_DIR = ROOT / "pdf"
PDF_DIR.mkdir(exist_ok=True)

HEADERS = {"User-Agent": "Mozilla/5.0"}


def download(row):
    announcement_id = row["announcement_id"]
    dest = PDF_DIR / f"{announcement_id}.pdf"
    if dest.exists() and dest.stat().st_size > 1000:
        return announcement_id, "skip", dest.stat().st_size
    url = row.get("pdf_url") or ""
    if not url:
        return announcement_id, "no-url", 0
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=60) as response:
                data = response.read()
            if not data.startswith(b"%PDF"):
                return announcement_id, "not-pdf", len(data)
            dest.write_bytes(data)
            return announcement_id, "ok", len(data)
        except Exception as exc:
            last = exc
            time.sleep(0.6 * (attempt + 1))
    return announcement_id, f"error:{last}", 0


def main():
    index = Path(sys.argv[1]) if len(sys.argv) > 1 else INDEX
    rows = [json.loads(line) for line in index.read_text(encoding="utf-8").splitlines() if line.strip()]
    ok = skip = fail = 0
    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = [pool.submit(download, row) for row in rows]
        for done, future in enumerate(as_completed(futures), start=1):
            announcement_id, status, size = future.result()
            if status == "ok":
                ok += 1
            elif status == "skip":
                skip += 1
            else:
                fail += 1
                print(announcement_id, status, flush=True)
            if done % 50 == 0 or done == len(futures):
                print(f"{done}/{len(futures)} ok={ok} skip={skip} fail={fail}", flush=True)
    print(f"done ok={ok} skip={skip} fail={fail}", flush=True)


if __name__ == "__main__":
    main()
