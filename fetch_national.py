# Nationwide cninfo operating filings beyond the retail slice already stored.
# Walks by year and splits a date range until a single day, because deep pages
# repeat the first page. Shanghai, Shenzhen, Beijing and the H-share column.

import json
import time
import urllib.parse
from datetime import date
from pathlib import Path

from fetch_index import CNINFO_HEADERS, clean, get_json, publish_date

ROOT = Path(__file__).resolve().parent
PRIOR = (
    ROOT / "announcements.jsonl",
    ROOT / "bulk_announcements.jsonl",
    ROOT / "national_announcements.jsonl",
)
OUT = ROOT / "national_announcements.jsonl"
DROP = (
    "问询",
    "回复",
    "核查意见",
    "保荐",
    "法律意见",
    "审计报告",
    "意见书",
    "摘要",
    "英文版",
    "取消",
    "说明会",
    "制度",
    "独立董事",
)
COLUMNS = ("szse", "hke")


def query(page, searchkey, se_date, column):
    data = urllib.parse.urlencode(
        {
            "pageNum": page,
            "pageSize": 30,
            "column": column,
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


def to_row(item, series, column):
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
        "page_column": column,
        "announcement_type": item.get("announcementType") or "",
        "adjunct_url": adjunct,
        "pdf_url": ("https://static.cninfo.com.cn/" + adjunct) if adjunct else "",
        "adjunct_size": item.get("adjunctSize"),
        "adjunct_type": item.get("adjunctType") or "",
        "series": series,
    }


def noisy(title):
    return any(word in title for word in DROP)


def keep_operating(title):
    return "经营数据" in title and not noisy(title)


def keep_brief(title):
    return "经营情况简报" in title and "非经营" not in title and not noisy(title)


def keep_production(title):
    return "生产经营" in title and not noisy(title)


def keep_sales_volume(title):
    return "产销" in title and not noisy(title)


def keep_flash(title):
    return "经营快报" in title and not noisy(title)


def keep_sales(title):
    return ("销售情况" in title or "销售简报" in title) and not noisy(title)


def keep_operations(title):
    return "运营数据" in title and not noisy(title)


def keep_situation(title):
    return "经营情况" in title and "非经营" not in title and not noisy(title)


def keep_express(title):
    return "业绩快报" in title and not noisy(title)


def keep_forecast(title):
    return "业绩预告" in title and not noisy(title)


JOBS = (
    ("经营数据", "经营数据", keep_operating),
    ("经营情况简报", "经营情况简报", keep_brief),
    ("生产经营", "生产经营", keep_production),
    ("产销", "产销", keep_sales_volume),
    ("经营快报", "经营快报", keep_flash),
    ("销售情况", "销售情况", keep_sales),
    ("销售简报", "销售情况", keep_sales),
    ("运营数据", "运营数据", keep_operations),
    ("主要经营情况", "经营情况", keep_situation),
    ("业绩快报", "业绩快报", keep_express),
    ("业绩预告", "业绩预告", keep_forecast),
)


def walk(searchkey, se_date, predicate, series, column, seen, handle, depth=0):
    first = query(1, searchkey, se_date, column)
    pages = first.get("totalpages") or 0
    total = first.get("totalAnnouncement") or 0
    rows = first.get("announcements") or []
    if total == 0 and not rows:
        return 0
    # totalpages is 0 for a short page, and sometimes 1 when the count
    # needs a second page. Trust the announcement count.
    needed = ((int(total) + 29) // 30) if total else 1
    pages = max(int(pages), needed)
    start_s, end_s = se_date.split("~")
    start = date.fromisoformat(start_s)
    end = date.fromisoformat(end_s)
    if pages > 60 and (end - start).days >= 1 and depth < 12:
        mid = start + (end - start) / 2
        mid_s = mid.isoformat()
        left = walk(searchkey, f"{start_s}~{mid_s}", predicate, series, column, seen, handle, depth + 1)
        nxt = date.fromordinal(mid.toordinal() + 1).isoformat()
        right = walk(searchkey, f"{nxt}~{end_s}", predicate, series, column, seen, handle, depth + 1)
        return left + right
    if pages > 100:
        pages = 100
    added = 0
    first_id = ""
    for page in range(1, pages + 1):
        body = first if page == 1 else query(page, searchkey, se_date, column)
        rows = body.get("announcements") or []
        if not rows:
            break
        page_first = rows[0].get("announcementId") or ""
        if page > 1 and page_first == first_id:
            break
        if page == 1:
            first_id = page_first
        for item in rows:
            row = to_row(item, series, column)
            if not row["announcement_id"] or row["announcement_id"] in seen:
                continue
            if not predicate(row["title"]):
                continue
            seen.add(row["announcement_id"])
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            added += 1
        time.sleep(0.05)
    return added


def load_seen():
    seen = set()
    for path in PRIOR:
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
        for column in COLUMNS:
            for searchkey, series, predicate in JOBS:
                for year in range(2001, 2027):
                    added = walk(
                        searchkey,
                        f"{year}-01-01~{year}-12-31",
                        predicate,
                        series,
                        column,
                        seen,
                        handle,
                    )
                    handle.flush()
                    if added:
                        print(
                            f"{column} {series} {year} +{added} total_new {len(seen) - before}",
                            flush=True,
                        )
    print(f"new {len(seen) - before} seen {len(seen)}", flush=True)


if __name__ == "__main__":
    main()
