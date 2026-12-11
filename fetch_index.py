# Pull the cninfo index of retail operating-data announcements.
# One line per announcement. Titles must contain 经营数据.

import csv
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT_COMPANIES = ROOT / "companies.csv"
OUT_ANN = ROOT / "announcements.jsonl"
OUT_LOG = ROOT / "fetch-log.jsonl"

# Sina industry nodes. 证监会零售业 is the exchange retail class.
# Shenwan leaves add department stores, supermarkets, chains and duty-free
# that the Shenwan tree splits out of the CSRC class.
NODES = {
    "hangye_ZF52": "证监会零售业",
    "sw3_450301": "百货",
    "sw3_450302": "超市",
    "sw3_450303": "多业态零售",
    "sw3_450401": "专业连锁",
    "sw3_450701": "旅游零售",
    "sw2_450600": "互联网电商",
}

# Consumer chains that file the same operating-data notice but sit
# outside the Shenwan retail boards (food, gold, duty-free, e-commerce).
EXTRA_CODES = [
    "603719",  # 良品铺子
    "603777",  # 来伊份
    "300783",  # 三只松鼠
    "601888",  # 中国中免
    "605599",  # 菜百股份
    "600612",  # 老凤祥
    "002867",  # 周大生
    "600916",  # 中国黄金
    "002345",  # 潮宏基
    "600655",  # 豫园股份
    "301078",  # 孩子王
    "603214",  # 爱婴室
    "002024",  # 苏宁易购
    "002251",  # 步步高
    "601116",  # 三江购物
    "603708",  # 家家悦
    "000759",  # 中百集团
    "002419",  # 天虹股份
    "600729",  # 重庆百货
    "600827",  # 百联股份
    "600694",  # 大商股份
    "600785",  # 新华百货
    "600858",  # 银座股份
    "600828",  # 茂业商业
    "002277",  # 友阿股份
    "600697",  # 欧亚集团
    "600682",  # 南京新百
    "002187",  # 广百股份
    "600865",  # 百大集团
    "600814",  # 杭州解百
    "600693",  # 东百集团
    "600280",  # 中央商场
    "000419",  # 通程控股
    "000417",  # 合百集团
    "600857",  # 宁波中百
    "600778",  # 友好集团
    "000715",  # 中兴商业
    "000679",  # 大连友谊
    "600838",  # 上海九百
    "600824",  # 益民集团
    "600628",  # 新世界
    "603123",  # 翠微股份
    "000564",  # 供销大集
    "000501",  # 武商集团
    "002697",  # 红旗连锁
    "601933",  # 永辉超市
    "600738",  # 兰州民百
    "002264",  # 新华都
    "002336",  # 人人乐
    "002344",  # 海宁皮城
    "600327",  # 大东方
    "600774",  # 汉商集团
    "601366",  # 利群股份
    "600861",  # 北京城乡
]

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://quote.eastmoney.com/",
}

CNINFO_HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Content-Type": "application/x-www-form-urlencoded",
    "Accept": "application/json",
    "Referer": "http://www.cninfo.com.cn/new/commonUrl/pageOfSearch?url=disclosure/list/search",
}

DROP_TITLE = (
    "问询",
    "回复",
    "核查意见",
    "保荐",
    "法律意见",
    "审计报告",
    "独立董事",
    "意见书",
)


def get_json(url, data=None, headers=None, timeout=40):
    last = None
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, data=data, headers=headers or HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            last = exc
            time.sleep(0.8 * (attempt + 1))
    raise last


def clean(text):
    return (text or "").replace("<em>", "").replace("</em>", "").strip()


def node_stocks(node):
    rows = []
    page = 1
    while page <= 30:
        query = urllib.parse.urlencode(
            {
                "page": page,
                "num": 100,
                "sort": "symbol",
                "asc": 1,
                "node": node,
                "symbol": "",
                "_s_r_a": "init",
            }
        )
        url = "http://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData?" + query
        req_headers = dict(HEADERS)
        req_headers["Referer"] = "https://vip.stock.finance.sina.com.cn/"
        body = get_json(url, headers=req_headers)
        if not isinstance(body, list) or not body:
            break
        for item in body:
            rows.append((str(item["code"]).zfill(6), item.get("name") or ""))
        if len(body) < 100:
            break
        page += 1
        time.sleep(0.15)
    return rows


def load_companies():
    companies = {}
    for node, board in NODES.items():
        for sec_code, name in node_stocks(node):
            row = companies.setdefault(
                sec_code, {"sec_code": sec_code, "sec_name": name, "boards": [], "source": "sina-industry"}
            )
            if name:
                row["sec_name"] = name
            if board not in row["boards"]:
                row["boards"].append(board)
        print(f"node {board} running total {len(companies)}", flush=True)
    for sec_code in EXTRA_CODES:
        sec_code = sec_code.zfill(6)
        if sec_code not in companies:
            companies[sec_code] = {
                "sec_code": sec_code,
                "sec_name": "",
                "boards": [],
                "source": "extra",
            }
    return companies


def publish_date(adjunct_url, announcement_time):
    text = adjunct_url or ""
    marker = "finalpage/"
    if marker in text:
        rest = text.split(marker, 1)[1]
        day = rest.split("/", 1)[0]
        if len(day) == 10 and day[4] == "-" and day[7] == "-":
            return day
    if announcement_time:
        import datetime
        # cninfo stamps midnight China time. Shift +8h so the calendar day matches the filing.
        moment = datetime.datetime.utcfromtimestamp(announcement_time / 1000) + datetime.timedelta(hours=8)
        return moment.date().isoformat()
    return ""


def search_key(sec_code, key):
    found = []
    seen = set()
    page = 1
    while page <= 15:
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
            if "经营数据" not in title:
                continue
            if any(word in title for word in DROP_TITLE):
                continue
            announcement_id = item.get("announcementId") or ""
            if not announcement_id or announcement_id in seen:
                continue
            seen.add(announcement_id)
            adjunct = item.get("adjunctUrl") or ""
            found.append(
                {
                    "sec_code": sec_code,
                    "sec_name": clean(item.get("secName")),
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
            )
        page_count = body.get("totalpages") or 0
        has_more = bool(body.get("hasMore"))
        if has_more or (page_count and page < page_count):
            page += 1
            time.sleep(0.12)
            continue
        break
    return found


def search_announcements(sec_code, sec_name):
    found = {}
    keys = [f"{sec_code} 经营数据"]
    name = (sec_name or "").strip()
    if name and name not in keys[0]:
        keys.append(f"{name} 经营数据")
    for key in keys:
        for row in search_key(sec_code, key):
            found[row["announcement_id"]] = row
        time.sleep(0.08)
    return list(found.values())


def main():
    companies = load_companies()
    announcements = {}
    codes = sorted(companies)
    for index, sec_code in enumerate(codes, start=1):
        try:
            rows = search_announcements(sec_code, companies[sec_code]["sec_name"])
        except Exception as exc:
            with OUT_LOG.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"sec_code": sec_code, "error": str(exc)}, ensure_ascii=False) + "\n")
            print(f"{index}/{len(codes)} {sec_code} ERROR {exc}", flush=True)
            continue
        name = ""
        for row in rows:
            announcements[row["announcement_id"]] = row
            name = row["sec_name"] or name
        if name and not companies[sec_code]["sec_name"]:
            companies[sec_code]["sec_name"] = name
        companies[sec_code]["announcements"] = len(rows)
        print(f"{index}/{len(codes)} {sec_code} {companies[sec_code]['sec_name']} {len(rows)}", flush=True)
        time.sleep(0.12)

    with OUT_COMPANIES.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["sec_code", "sec_name", "boards", "source", "announcements"],
        )
        writer.writeheader()
        for sec_code in sorted(companies):
            row = companies[sec_code]
            writer.writerow(
                {
                    "sec_code": sec_code,
                    "sec_name": row["sec_name"],
                    "boards": "|".join(row["boards"]),
                    "source": row["source"],
                    "announcements": row.get("announcements", 0),
                }
            )

    with OUT_ANN.open("w", encoding="utf-8") as handle:
        for row in sorted(announcements.values(), key=lambda item: (item["publish_date"], item["sec_code"], item["announcement_id"])):
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"companies {len(companies)} announcements {len(announcements)}", flush=True)


if __name__ == "__main__":
    main()
