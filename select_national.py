# Pick nationwide filings that fit on disk. Operating statistics first,
# then preliminary results, then forecasts. Skip PDFs over 2 MB.

import json
from collections import Counter
from pathlib import Path

import ctypes

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "national_announcements.jsonl"
OUT = ROOT / "national_download.jsonl"
CAP_KB = 2000
RESERVE = int(1.2 * 1024**3)
PRIORITY = (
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


def free_bytes():
    free = ctypes.c_ulonglong()
    ctypes.windll.kernel32.GetDiskFreeSpaceExW("D:\\", None, None, ctypes.byref(free))
    return free.value


def main():
    groups = {name: [] for name in PRIORITY}
    other = []
    for line in SRC.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        groups.get(row.get("series"), other).append(row) if False else None
        bucket = groups.get(row.get("series"))
        if bucket is None:
            other.append(row)
        else:
            bucket.append(row)
    budget = free_bytes() - RESERVE
    chosen = []
    used = 0
    skipped_big = Counter()
    skipped_budget = Counter()
    for name in PRIORITY:
        for row in groups[name]:
            try:
                size_kb = float(row.get("adjunct_size") or 150)
            except (TypeError, ValueError):
                size_kb = 150
            if size_kb > CAP_KB:
                skipped_big[name] += 1
                continue
            need = int(size_kb * 1024)
            if used + need > budget:
                skipped_budget[name] += 1
                continue
            chosen.append(row)
            used += need
    with OUT.open("w", encoding="utf-8") as handle:
        for row in chosen:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"chosen {len(chosen)} mb {round(used / 1024 / 1024)} budget_mb {round(budget / 1024 / 1024)}")
    for name in PRIORITY:
        print(name, "keep", sum(1 for row in chosen if row.get("series") == name), "indexed", len(groups[name]), "big", skipped_big[name], "over_budget", skipped_budget[name])
    if other:
        print("other", len(other))


if __name__ == "__main__":
    main()
