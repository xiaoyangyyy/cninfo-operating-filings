# Index every cninfo filing whose title contains 经营数据, plus retail
# quarterly reports. Cninfo stops returning new rows past deep pages, so
# the operating-data search is walked year by year and split again when a
# slice still has more than 40 pages.

import csv
import json
import time
import urllib.parse
from datetime import date
from pathlib import Path

from fetch_index import CNINFO_HEADERS, clean, get_json, publish_date

ROOT = Path(__file__).resolve().parent
EXISTING = ROOT / "announcements.jsonl"
OUT = ROOT / "bulk_announcements.jsonl"
COMPANIES = ROOT / "companies.csv"
DROP = ("问询", "回复", "核查意见", "保荐", "法律意见", "审计报告", "意见书", "摘要", "英文版", "取消")


def query(page, searchkey, se_date):
    data = urllib.parse.urlencode(
        {
            "pageNum": page,
            "pageSize": 30,
            "column": "szse",
            "tabName": "fulltext",
            "searchkey": searchkey,
            "seDate": se_date,
            "isHLtitle": "true",
        }
    ).encode()
    return get_json(
        "http://www.cninfo.com.cn/new/hisAnnouncement/query",
        data=data,
        headers=CNINFO_HEADERS,
    )


def to_row(item):
    title = clean(item.get("announcementTitle"))
    adjunct = item.get("adjunctUrl") or ""
    return {
        "sec_code": clean(item.get("secCode")),
        "sec_name": clean(item.get("secName")),
        "org_id": item.get("orgId") or "",
        "announcement_id": item.get("announcementId") or "",
        "title": title,
        "publish_date": publish_date(adjunct, item.get("announcementTime")),
        "announcement_time": item.get("announcementTime"),
        "page_column": item.get("pageColumn") or "",
        "announcement_type": item.get("announcementType") or "",
        "adjunct_url": adjunct,
        "pdf_url": ("https://static.cninfo.com.cn/" + adjunct) if adjunct else "",
        "adjunct_size": item.get("adjunctSize"),
        "adjunct_type": item.get("adjunctType") or "",
    }


def keep_operating(title, sec_code):
    if "经营数据" not in title:
        return False
    return not any(word in title for word in DROP)


def keep_quarterly(title, sec_code):
    if "季度报告" not in title:
        return False
    if any(word in title for word in DROP):
        return False
    if "正文" in title and "全文" not in title:
        return False
    return True


def walk(searchkey, se_date, predicate, seen, handle, depth=0):
    first = query(1, searchkey, se_date)
    pages = first.get("totalpages") or 0
    total = first.get("totalAnnouncement") or 0
    if total == 0 and not (first.get("announcements") or []):
        return 0
    needed = ((int(total) + 29) // 30) if total else 1
    pages = max(int(pages), needed)
    if pages > 40 and depth < 5:
        start_s, end_s = se_date.split("~")
        start = date.fromisoformat(start_s)
        end = date.fromisoformat(end_s)
        if (end - start).days < 20:
            pages = min(pages, 40)
        else:
            mid = start + (end - start) / 2
            mid_s = mid.isoformat()
            left = walk(searchkey, f"{start_s}~{mid_s}", predicate, seen, handle, depth + 1)
            nxt = date.fromordinal(mid.toordinal() + 1).isoformat()
            right = walk(searchkey, f"{nxt}~{end_s}", predicate, seen, handle, depth + 1)
            return left + right
    added = 0
    first_id = ""
    for page in range(1, pages + 1):
        body = first if page == 1 else query(page, searchkey, se_date)
        rows = body.get("announcements") or []
        if not rows:
            break
        page_first = rows[0].get("announcementId") or ""
        if page > 1 and page_first == first_id:
            break
        if page == 1:
            first_id = page_first
        for item in rows:
            row = to_row(item)
            if not row["announcement_id"] or row["announcement_id"] in seen:
                continue
            if not predicate(row["title"], row["sec_code"]):
                continue
            seen.add(row["announcement_id"])
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            added += 1
        time.sleep(0.08)
    return added


def load_seen():
    seen = set()
    for path in (EXISTING, OUT):
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                seen.add(json.loads(line)["announcement_id"])
    return seen


def main():
    seen = load_seen()
    before = len(seen)
    OUT.parent.mkdir(exist_ok=True)
    with OUT.open("a", encoding="utf-8") as handle:
        for year in range(2008, 2027):
            added = walk(
                "经营数据公告",
                f"{year}-01-01~{year}-12-31",
                keep_operating,
                seen,
                handle,
            )
            handle.flush()
            print(f"ops {year} +{added} total_new {len(seen) - before}", flush=True)
        with COMPANIES.open(encoding="utf-8-sig", newline="") as companies:
            rows = list(csv.DictReader(companies))
        for index, company in enumerate(rows, start=1):
            code = company["sec_code"]
            name = company["sec_name"] or code
            added = walk(
                f"{name} 季度报告",
                "2008-01-01~2026-12-31",
                keep_quarterly,
                seen,
                handle,
            )
            if not added and name != code:
                added += walk(
                    f"{code} 季度报告",
                    "2008-01-01~2026-12-31",
                    keep_quarterly,
                    seen,
                    handle,
                )
            handle.flush()
            if added:
                print(f"q {index}/{len(rows)} {code} {name} +{added}", flush=True)
    print(f"new {len(seen) - before} seen {len(seen)}", flush=True)


if __name__ == "__main__":
    main()
