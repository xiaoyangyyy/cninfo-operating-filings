# Spot-check cells against filings already read by hand.

import csv
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def rows(name):
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def main():
    cells = rows("cells.csv")
    statements = rows("statements.csv")
    parsed = rows("parsed_announcements.csv")
    checks = [
        ("1225649280", "奥特莱斯", "营业收入（元）", "1,770,800,717.91"),
        ("1224773631", "百货", "主营业务收入", "504,780,896.33"),
        ("1225231614", "电子商务业务", "销售额（元）", "1,234,194,062.25"),
        ("1225231614", "华中 | 零售 | 加盟", "期初门店 门店数量（家）", "806"),
        ("1225649280", "华南地区", "毛利率（％）", "-11.00"),
    ]
    failed = 0
    for announcement_id, row_label, col_label, raw in checks:
        hit = [
            cell
            for cell in cells
            if cell["announcement_id"] == announcement_id
            and cell["row_label"] == row_label
            and cell["col_label"] == col_label
            and cell["value_raw"] == raw
        ]
        print(("OK" if hit else "FAIL"), announcement_id, row_label, col_label, raw)
        failed += not hit
    narrative = [
        row["text"]
        for row in statements
        if row["announcement_id"] == "1225649280" and "79家" in row["text"] and "571.7万平方米" in row["text"]
    ]
    print(("OK" if narrative else "FAIL"), "王府井 79家 / 571.7万平方米")
    failed += not narrative
    status = Counter(row["status"] for row in parsed)
    print("announcements", len(parsed), dict(status))
    print("cells", len(cells), "statements", len(statements))
    companies = {row["sec_code"] for row in parsed}
    print("companies", len(companies))
    dates = sorted(row["publish_date"] for row in parsed if row["publish_date"])
    if dates:
        print("publish", dates[0], dates[-1])
    cited = sum(1 for row in parsed if row["cites_retail_rule"] == "True")
    print("cites_retail_rule", cited)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
