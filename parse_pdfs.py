# Read retail operating-data PDFs into cell and statement tables.
# Numbers are taken from the words inside each detected cell, not from
# PyMuPDF's comma-stripped table export.

import csv
import json
import re
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent
INDEX = ROOT / "announcements.jsonl"
PDF_DIR = ROOT / "pdf"
CELLS = ROOT / "cells.csv"
STATEMENTS = ROOT / "statements.csv"
PARSED = ROOT / "parsed_announcements.csv"

CELL_FIELDS = [
    "announcement_id",
    "sec_code",
    "sec_name",
    "publish_date",
    "title",
    "pdf_url",
    "page",
    "table_index",
    "section",
    "unit_note",
    "row_index",
    "col_index",
    "row_label",
    "col_label",
    "value_raw",
    "value_number",
    "direction",
    "unit",
]

STATEMENT_FIELDS = [
    "announcement_id",
    "sec_code",
    "sec_name",
    "publish_date",
    "title",
    "pdf_url",
    "page",
    "section",
    "kind",
    "text",
]

PARSED_FIELDS = [
    "announcement_id",
    "sec_code",
    "sec_name",
    "publish_date",
    "title",
    "pdf_url",
    "pages",
    "text_chars",
    "tables",
    "cells",
    "statements",
    "cites_retail_rule",
    "unaudited",
    "doc_no",
    "status",
]

MEASURE_WORDS = (
    "收入",
    "成本",
    "毛利",
    "销售",
    "销售额",
    "增减",
    "同比",
    "环比",
    "数量",
    "面积",
    "家数",
    "金额",
    "占比",
    "％",
    "%",
    "元",
    "㎡",
    "平方米",
    "个百分点",
    "坪效",
    "客单",
    "会员",
    "单店",
    "增长率",
    "变动",
    "销量",
    "客流",
    "周转",
    "本月",
    "当月",
    "上月",
    "累计",
    "本年",
    "上年",
    "本期",
    "同期",
    "月度",
    "完成",
    "产量",
    "利润",
    "每股",
    "旅客",
    "运量",
    "客运",
    "货运",
    "发电",
    "售电",
)
ATTRIBUTE_WORDS = ("来源", "权属", "时间", "日期", "备注", "说明", "地址", "地点", "城市", "模式")
DIRECTION_WORDS = ("增加", "减少", "下降", "上升", "提高", "降低", "增长", "下滑")
NUMBER_RE = re.compile(r"^[（(]?[-+]?\d[\d,]*(?:\.\d+)?[)）]?$")
CHANGE_RE = re.compile(
    r"^(增加|减少|下降|上升|提高|降低|增长|下滑)([-+]?\d+(?:\.\d+)?)个百分点$"
)
HEADING_RE = re.compile(
    r"^(附表|（[一二三四五六七八九十]+）|[一二三四五六七八九十]+[、.．]|[1-9]\d*[、.．](?!\d))"
)
KEEP_STATEMENT = (
    "门店",
    "城市",
    "面积",
    "租赁",
    "会员",
    "坪效",
    "客单",
    "同店",
    "销售",
    "收入",
    "闭店",
    "开业",
    "新开",
    "加盟",
    "直营",
    "购物",
    "超市",
    "百货",
    "免税",
    "平方米",
    "物业",
    "第四号",
    "亿元",
    "万元",
    "客流",
    "复购",
    "SKU",
    "sku",
    "产量",
    "万吨",
    "利润",
    "旅客",
    "客运",
    "货运",
    "售电",
    "发电",
    "用户",
    "销量",
    "产销",
    "运营",
)
DROP_STATEMENT = ("虚假记载", "特此公告", "证券代码", "公告编号", "股票代码")


def clean_join(parts):
    text = "".join(parts)
    text = text.replace("\u3000", "").replace("\n", "")
    text = re.sub(r"\s+", "", text)
    return text.strip()


def cell_text(words, bbox):
    if bbox is None:
        return ""
    x0, y0, x1, y1 = bbox
    picked = []
    for word in words:
        cx = (word[0] + word[2]) / 2
        cy = (word[1] + word[3]) / 2
        if x0 - 1 <= cx <= x1 + 1 and y0 - 1 <= cy <= y1 + 1:
            picked.append(word)
    picked.sort(key=lambda word: (round(word[1], 1), word[0]))
    return clean_join(word[4] for word in picked)


def is_data_value(text):
    if not text:
        return False
    if NUMBER_RE.match(text):
        return True
    if CHANGE_RE.match(text):
        return True
    if text in {"/", "／", "-", "—", "租赁", "自有", "自营", "加盟", "直营"}:
        return True
    if re.match(r"^\d{4}年", text) and len(text) <= 18 and any(mark in text for mark in ("月", "季", "日")):
        return True
    return False


def column_kind(label):
    if any(word in label for word in MEASURE_WORDS):
        return "measure"
    if any(word in label for word in ATTRIBUTE_WORDS):
        return "attribute"
    return "dimension"


def header_labels(rows):
    filled = []
    width = max(len(row) for row in rows)
    for row_index, row in enumerate(rows):
        padded = list(row) + [""] * (width - len(row))
        out = []
        for col_index, cell in enumerate(padded):
            if cell:
                out.append(cell)
            elif row_index > 0 and filled[row_index - 1][col_index]:
                out.append(filled[row_index - 1][col_index])
            elif out and out[-1] and len(out[-1]) <= 12:
                out.append(out[-1])
            else:
                out.append("")
        filled.append(out)
    labels = []
    for col_index in range(width):
        parts = []
        for row in filled:
            value = row[col_index]
            if value and value not in parts:
                parts.append(value)
        labels.append(" ".join(parts))
    return labels


def unit_of(label):
    if "个百分点" in label:
        return "个百分点"
    for unit in ("万平方米", "平方米", "万元", "亿元", "元", "％", "%", "㎡", "家", "个"):
        if unit in label:
            return unit
    return ""


def split_number(text):
    match = CHANGE_RE.match(text)
    if match:
        return match.group(2), match.group(1)
    if NUMBER_RE.match(text):
        negative = text.startswith("（") or text.startswith("(")
        digits = text.replace(",", "").replace("，", "").replace("（", "").replace("）", "").replace("(", "").replace(")", "")
        if negative and not digits.startswith("-"):
            digits = "-" + digits
        return digits, ""
    return "", ""


def lines_of(page):
    lines = []
    for block in page.get_text("blocks"):
        if len(block) < 5 or not isinstance(block[4], str):
            continue
        x0, y0, x1, y1, text = block[:5]
        for raw in text.splitlines():
            cleaned = re.sub(r"\s+", "", raw)
            if cleaned:
                lines.append((y0, y1, cleaned))
                y0 = y1
    return lines


def section_above(lines, top):
    heading = ""
    unit_note = ""
    for y0, y1, text in lines:
        if y1 > top + 2:
            break
        if y0 < top - 90:
            continue
        if text.startswith("单位") or text.startswith("币种") or "单位：" in text or "单位:" in text:
            unit_note = text
            continue
        if HEADING_RE.match(text) or any(word in text for word in ("情况", "门店", "附表", "分业态", "分地区", "分产品", "分行业", "分渠道")):
            heading = text
    return heading, unit_note


def overlaps_table(block, tables):
    x0, y0, x1, y1 = block[:4]
    for table in tables:
        tx0, ty0, tx1, ty1 = table.bbox
        ix0 = max(x0, tx0)
        iy0 = max(y0, ty0)
        ix1 = min(x1, tx1)
        iy1 = min(y1, ty1)
        if ix1 - ix0 > 8 and iy1 - iy0 > 4:
            return True
    return False


def paragraph_texts(page, tables):
    items = []
    for block in page.get_text("blocks"):
        if len(block) < 5 or not isinstance(block[4], str):
            continue
        if overlaps_table(block, tables):
            continue
        text = re.sub(r"\s+", "", block[4])
        if text:
            items.append((block[1], block[3], text))
    items.sort()
    paragraphs = []
    buffer = ""
    last_bottom = None
    for top, bottom, text in items:
        starts_note = text.startswith("注")
        starts_heading = HEADING_RE.match(text) is not None
        gap = last_bottom is not None and top - last_bottom > 16
        if buffer and (starts_heading or (starts_note and not buffer.startswith("注")) or gap):
            paragraphs.append(buffer)
            buffer = ""
        buffer += text
        last_bottom = bottom
    if buffer:
        paragraphs.append(buffer)
    return paragraphs


def keep_statement(text):
    if not re.search(r"\d", text):
        return False
    if any(word in text for word in DROP_STATEMENT):
        return False
    if "虚假记载" in text or "完整性承担" in text:
        return False
    return any(word in text for word in KEEP_STATEMENT)


def parse_pdf(path, meta):
    cells = []
    statements = []
    doc = pymupdf.open(path)
    text_chars = 0
    table_count = 0
    full_text_parts = []
    for page_index, page in enumerate(doc):
        page_text = page.get_text()
        text_chars += len(page_text)
        full_text_parts.append(page_text)
        words = page.get_text("words")
        found = page.find_tables(use_layout=False)
        tables = [] if found is None else list(found.tables)
        table_count += len(tables)
        page_lines = lines_of(page)
        for table_index, table in enumerate(tables):
            section, unit_note = section_above(page_lines, table.bbox[1])
            grid = []
            for row in table.rows:
                parsed = []
                for bbox in row.cells:
                    if bbox is None:
                        parsed.append(None)
                    else:
                        parsed.append(cell_text(words, bbox))
                grid.append(parsed)
            if not grid:
                continue
            width = max(len(row) for row in grid)
            for row in grid:
                if len(row) < width:
                    row.extend([None] * (width - len(row)))
            header_end = 0
            for row in grid:
                if any(is_data_value(cell) for cell in row if cell):
                    break
                header_end += 1
            if header_end == 0:
                labels = [f"列{i + 1}" for i in range(width)]
                kinds = ["dimension"] + ["measure"] * (width - 1)
            elif header_end == len(grid):
                continue
            else:
                labels = header_labels(grid[:header_end])
                kinds = [column_kind(label) for label in labels]
            carried = [""] * width
            data_row_index = 0
            for row in grid[header_end:]:
                data_row_index += 1
                explicit = [(cell or "") for cell in row]
                is_total = any(cell in {"合计", "小计", "总计", "汇总"} for cell in explicit)
                values = []
                for col_index, cell in enumerate(row):
                    if cell is None and kinds[col_index] == "dimension" and not is_total:
                        values.append(carried[col_index])
                    else:
                        values.append(cell or "")
                        if cell and not is_total:
                            carried[col_index] = cell
                dimensions = [
                    values[col_index]
                    for col_index, kind in enumerate(kinds)
                    if kind == "dimension" and values[col_index]
                ]
                row_label = " | ".join(dimensions)
                for col_index, kind in enumerate(kinds):
                    if kind == "dimension":
                        continue
                    raw = values[col_index]
                    if not raw or raw in {"/", "／", "-", "—"}:
                        if raw in {"/", "／"}:
                            cells.append(base_cell(meta, page_index, table_index, section, unit_note, data_row_index, col_index, row_label, labels[col_index], raw, "", "", unit_of(labels[col_index])))
                        continue
                    number, direction = split_number(raw)
                    cells.append(
                        base_cell(
                            meta,
                            page_index,
                            table_index,
                            section,
                            unit_note,
                            data_row_index,
                            col_index,
                            row_label,
                            labels[col_index],
                            raw,
                            number,
                            direction,
                            unit_of(labels[col_index]),
                        )
                    )
        for text in paragraph_texts(page, tables):
            if not keep_statement(text):
                continue
            kind = "note" if text.startswith("注") else "statement"
            statements.append(
                {
                    "announcement_id": meta["announcement_id"],
                    "sec_code": meta["sec_code"],
                    "sec_name": meta["sec_name"],
                    "publish_date": meta["publish_date"],
                    "title": meta["title"],
                    "pdf_url": meta["pdf_url"],
                    "page": page_index + 1,
                    "section": "",
                    "kind": kind,
                    "text": text,
                }
            )
    full_text = "\n".join(full_text_parts)
    doc_no = ""
    match = re.search(r"(?:公告)?编号[：:]([临\d\-—]+)", full_text.replace(" ", ""))
    if match:
        doc_no = match.group(1)
    if text_chars < 40:
        status = "no-text"
    elif table_count == 0 and not statements:
        status = "no-table"
    else:
        status = "ok"
    summary = {
        "announcement_id": meta["announcement_id"],
        "sec_code": meta["sec_code"],
        "sec_name": meta["sec_name"],
        "publish_date": meta["publish_date"],
        "title": meta["title"],
        "pdf_url": meta["pdf_url"],
        "pages": doc.page_count,
        "text_chars": text_chars,
        "tables": table_count,
        "cells": len(cells),
        "statements": len(statements),
        "cites_retail_rule": "第四号" in full_text and "零售" in full_text,
        "unaudited": "未经审计" in full_text,
        "doc_no": doc_no,
        "status": status,
    }
    doc.close()
    return cells, statements, summary


def base_cell(meta, page_index, table_index, section, unit_note, row_index, col_index, row_label, col_label, raw, number, direction, unit):
    return {
        "announcement_id": meta["announcement_id"],
        "sec_code": meta["sec_code"],
        "sec_name": meta["sec_name"],
        "publish_date": meta["publish_date"],
        "title": meta["title"],
        "pdf_url": meta["pdf_url"],
        "page": page_index + 1,
        "table_index": table_index + 1,
        "section": section,
        "unit_note": unit_note,
        "row_index": row_index,
        "col_index": col_index + 1,
        "row_label": row_label,
        "col_label": col_label,
        "value_raw": raw,
        "value_number": number,
        "direction": direction,
        "unit": unit,
    }


def write_csv(path, fieldnames, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main():
    rows = [json.loads(line) for line in INDEX.read_text(encoding="utf-8").splitlines() if line.strip()]
    all_cells = []
    all_statements = []
    summaries = []
    missing = 0
    for index, meta in enumerate(rows, start=1):
        path = PDF_DIR / f"{meta['announcement_id']}.pdf"
        if not path.exists():
            missing += 1
            summaries.append(
                {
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
                    "status": "missing-pdf",
                }
            )
            continue
        try:
            cells, statements, summary = parse_pdf(path, meta)
        except Exception as exc:
            summary = {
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
                "status": f"error:{exc}",
            }
            cells, statements = [], []
        all_cells.extend(cells)
        all_statements.extend(statements)
        summaries.append(summary)
        if index % 25 == 0 or index == len(rows):
            print(f"{index}/{len(rows)} cells={len(all_cells)} statements={len(all_statements)} missing={missing}", flush=True)
    write_csv(CELLS, CELL_FIELDS, all_cells)
    write_csv(STATEMENTS, STATEMENT_FIELDS, all_statements)
    write_csv(PARSED, PARSED_FIELDS, summaries)
    print(f"wrote cells={len(all_cells)} statements={len(all_statements)} files={len(summaries)}", flush=True)


if __name__ == "__main__":
    main()
