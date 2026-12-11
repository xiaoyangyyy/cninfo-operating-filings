# Another pass over title wordings that were not in the earlier searches.

from fetch_national import COLUMNS, OUT, load_seen, noisy, walk


def keep_throughput(title):
    return "吞吐量" in title and "租" not in title and not noisy(title)


def keep_contract(title):
    if "新签合同" not in title or noisy(title):
        return False
    if "房屋租赁" in title or "租赁合同" in title:
        return False
    return True


def keep_orders(title):
    return "订单" in title and any(word in title for word in ("情况", "在手", "金额")) and not noisy(title)


def keep_product_sales(title):
    return "主要产品销量" in title and not noisy(title)


def keep_kpi(title):
    return "经营指标" in title and not noisy(title)


def keep_toll(title):
    return "路费收入" in title and not noisy(title)


def keep_power(title):
    return "电量" in title and "完成" in title and not noisy(title)


def keep_sales_brief(title):
    return "销售情况简报" in title and not noisy(title)


JOBS = (
    ("吞吐量", "吞吐量", keep_throughput),
    ("新签合同", "新签合同", keep_contract),
    ("订单情况", "订单", keep_orders),
    ("主要产品销量", "主要产品销量", keep_product_sales),
    ("经营指标", "经营指标", keep_kpi),
    ("路费收入", "路费收入", keep_toll),
    ("电量完成", "电量完成", keep_power),
    ("销售情况简报", "销售情况", keep_sales_brief),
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
