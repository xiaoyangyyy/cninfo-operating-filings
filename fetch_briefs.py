# Add retail companies' 经营情况简报 filings that do not say 经营数据.

import csv
import json
import time
from pathlib import Path

from fetch_index import CNINFO_HEADERS, clean, get_json, publish_date

ROOT = Path(__file__).resolve().parent
COMPANIES = ROOT / "companies.csv"
ANN = ROOT / "announcements.jsonl"


def search_briefs(sec_code, sec_name):
    found = {}
    keys = [f"{sec_code} 经营情况简报"]
    if sec_name:
        keys.append(f"{sec_name} 经营情况简报")
    for key in keys:
        page = 1
        while page <= 8:
            import urllib.parse

            data = urllib.parse.urlencode(
                {
                    "pageNum": page,
                    "pageSize": 30,
                    "column": "szse",
                    "tabName": "fulltext",
                    "searchkey": key,
                    "isHLtitle": "true",
                }
            ).encode()
            body = get_json(
                "http://www.cninfo.com.cn/new/hisAnnouncement/query",
                data=data,
                headers=CNINFO_HEADERS,
            )
            rows = body.get("announcements") or []
            if not rows:
                break
            for item in rows:
                if clean(item.get("secCode")) != sec_code:
                    continue
                title = clean(item.get("announcementTitle"))
                if "经营情况简报" not in title or "非经营" in title:
                    continue
                announcement_id = item.get("announcementId") or ""
                if not announcement_id:
                    continue
                adjunct = item.get("adjunctUrl") or ""
                found[announcement_id] = {
                    "sec_code": sec_code,
                    "sec_name": clean(item.get("secName")) or sec_name,
                    "org_id": item.get("orgId") or "",
                    "announcement_id": announcement_id,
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
            has_more = bool(body.get("hasMore"))
            page_count = body.get("totalpages") or 0
            if has_more or (page_count and page < page_count):
                page += 1
                time.sleep(0.1)
                continue
            break
        time.sleep(0.08)
    return found


def main():
    existing = {}
    if ANN.exists():
        for line in ANN.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                existing[row["announcement_id"]] = row
    added = 0
    with COMPANIES.open(encoding="utf-8-sig", newline="") as handle:
        companies = list(csv.DictReader(handle))
    for index, company in enumerate(companies, start=1):
        found = search_briefs(company["sec_code"], company["sec_name"])
        new = [row for key, row in found.items() if key not in existing]
        for row in new:
            existing[row["announcement_id"]] = row
            added += 1
        if new:
            print(f"{index}/{len(companies)} {company['sec_code']} {company['sec_name']} +{len(new)}", flush=True)
    ordered = sorted(existing.values(), key=lambda item: (item["publish_date"], item["sec_code"], item["announcement_id"]))
    with ANN.open("w", encoding="utf-8") as handle:
        for row in ordered:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"added {added} total {len(existing)}", flush=True)


if __name__ == "__main__":
    main()
