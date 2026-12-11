# Titles the first nationwide pass did not search. Dedupes against every
# announcement id already stored.

from fetch_national import COLUMNS, OUT, load_seen, noisy, walk


def keep_brief(title):
    return "经营简报" in title and "非经营" not in title and not noisy(title)


def keep_power(title):
    return any(word in title for word in ("发电量", "售电量", "上网电量")) and not noisy(title)


def keep_toll(title):
    return ("通行费" in title or "交通量" in title) and not noisy(title)


def keep_kpi(title):
    return "主要经营指标" in title and not noisy(title)


def keep_financial(title):
    return "主要财务数据" in title and not noisy(title)


def keep_stores(title):
    if "门店" not in title or noisy(title):
        return False
    if any(word in title for word in ("拍卖", "借款", "许可证", "股权")):
        return False
    return any(word in title for word in ("简报", "情况", "数量", "新增", "开业", "关闭", "闭店"))


def keep_volume(title):
    return "销量数据" in title and not noisy(title)


JOBS = (
    ("经营简报", "经营简报", keep_brief),
    ("发电量", "发电量", keep_power),
    ("售电量", "发电量", keep_power),
    ("上网电量", "发电量", keep_power),
    ("通行费", "通行费", keep_toll),
    ("交通量", "通行费", keep_toll),
    ("主要经营指标", "主要经营指标", keep_kpi),
    ("主要财务数据", "主要财务数据", keep_financial),
    ("门店情况", "门店", keep_stores),
    ("销量数据", "销量数据", keep_volume),
)


def main():
    seen = load_seen()
    before = len(seen)
    with OUT.open("a", encoding="utf-8") as handle:
        for column in COLUMNS:
            for searchkey, series, predicate in JOBS:
                added_key = 0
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
                    added_key += added
                    handle.flush()
                if added_key:
                    print(f"{column} {series} +{added_key} total_new {len(seen) - before}", flush=True)
    print(f"new {len(seen) - before} seen {len(seen)}", flush=True)


if __name__ == "__main__":
    main()
