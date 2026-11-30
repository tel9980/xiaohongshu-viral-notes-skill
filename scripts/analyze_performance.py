#!/usr/bin/env python3
"""analyze_performance.py — 小红书笔记数据复盘

用法:
    python analyze_performance.py --csv notes.csv
    python analyze_performance.py --csv notes.csv --json

CSV 列（支持中英文列名，v1.2 起宽容缺列）:
    核心必需: title/标题
    可选: date/日期, impressions/曝光, reads/阅读, likes/点赞,
          collects/收藏, comments/评论, new_followers/涨粉
    缺哪些列就跳过对应归因诊断，不再整表拒收。

输出:
    账号基线指标、每篇指标、低于基线的归因标签与建议（含收藏率/评论率）。
    样本少于 5 篇时标注「样本不足」，结论仅供参考。

退出码:
    0  分析完成
    2  参数错误、文件不可读或 CSV 没有数据行
    4  CSV 缺少核心列「标题」
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from pathlib import Path

VERSION = "1.2.0"
MIN_SAMPLES = 5
LOW_RATIO = 0.7

COLUMN_ALIASES = {
    "title": ("title", "标题", "笔记标题", "笔记名称", "作品标题"),
    "date": ("date", "日期", "发布时间", "发布日", "时间"),
    "impressions": ("impressions", "曝光", "曝光量", "展现", "展现量", "展示量",
                    "曝光次数", "浏览量", "浏览", "观看量", "播放量", "展现次数"),
    "reads": ("reads", "阅读", "阅读量", "阅读数", "观看数",
              "笔记阅读", "阅读人数", "点击量"),
    "likes": ("likes", "点赞", "赞", "点赞量", "点赞数", "获赞", "红心"),
    "collects": ("collects", "收藏", "藏", "收藏量", "收藏数", "已收藏"),
    "comments": ("comments", "评论", "评", "评论量", "评论数", "留言"),
    "new_followers": ("new_followers", "涨粉", "新增关注", "新增粉丝", "涨粉数",
                      "新增关注数", "粉丝增量", "关注", "涨粉量"),
}

SUGGESTIONS = {
    "LOW_EXPOSURE": "收缩垂类、统一人群与标签，暂停跨领域选题；检查近期是否有违规记录。",
    "LOW_CTR": "优先换封面模板，标题加入具体数字或人群词；确认封面承诺与正文一致。",
    "LOW_ENGAGEMENT": "增加可执行信息点或明确立场，结尾补一个低门槛 CTA。",
    "LOW_COLLECT": "补充可保存的干货（清单/步骤/模板），标题点明「值得收藏」。",
    "LOW_COMMENT": "结尾抛一个具体问题或选择题，降低互动门槛，别用泛泛的「你怎么看」。",
    "LOW_FOLLOW": "增加系列编号与人设署名，结尾预告下一篇，提高系列感。",
}

# 必需列：只有「标题」是硬性的，其余按可用性裁剪（①宽容缺列）
CORE_COLUMN = "title"
# 各种归因需要的列；缺哪列就跳过对应诊断，不整表拒收
FLAG_REQUIREMENTS = {
    "LOW_EXPOSURE": {"impressions"},
    "LOW_CTR": {"reads", "impressions"},
    "LOW_ENGAGEMENT": {"reads", "likes", "collects", "comments"},
    "LOW_COLLECT": {"reads", "collects"},
    "LOW_COMMENT": {"reads", "comments"},
    "LOW_FOLLOW": {"reads", "new_followers"},
}


def safe_stdout() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


def normalize_header(value: str) -> str:
    return value.strip().lower().replace(" ", "").replace("_", "")


def resolve_columns(fieldnames: list) -> dict:
    available = {normalize_header(name): name for name in fieldnames}
    resolved = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            key = normalize_header(alias)
            if key in available:
                resolved[canonical] = available[key]
                break
    return resolved


UNIT_FACTORS = {
    "万": 10000.0, "w": 10000.0, "W": 10000.0,
    "千": 1000.0, "k": 1000.0, "K": 1000.0,
    "亿": 100000000.0, "m": 1000000.0, "M": 1000000.0,
}


def to_number(value: str) -> float:
    if value is None:
        return 0.0
    text = str(value).strip().replace(",", "").replace(" ", "")
    if not text:
        return 0.0
    if text.endswith("%"):
        try:
            return float(text[:-1]) / 100.0
        except ValueError:
            return 0.0
    factor = 1.0
    if text[-1] in UNIT_FACTORS:
        factor = UNIT_FACTORS[text[-1]]
        text = text[:-1]
    try:
        return float(text) * factor
    except ValueError:
        return 0.0


def ratio(numerator: float, denominator: float) -> float:
    if denominator <= 0:
        return 0.0
    return numerator / denominator


def median(values: list) -> float:
    values = [value for value in values if value >= 0]
    if not values:
        return 0.0
    return statistics.median(values)


def analyze(rows: list, available: set | None = None) -> dict:
    """available = 实际存在的规范列名集合；缺省认为全部可用。"""
    import math
    if available is None:
        available = set(FLAG_REQUIREMENTS and {
            "title", "date", "impressions", "reads", "likes", "collects",
            "comments", "new_followers",
        })
    has = lambda col: col in available

    def num(row, col):
        return to_number(row.get(col, "")) if has(col) else 0.0

    notes = []
    for row in rows:
        impressions = num(row, "impressions")
        reads = num(row, "reads")
        likes = num(row, "likes")
        collects = num(row, "collects")
        comments = num(row, "comments")
        followers = num(row, "new_followers")
        interactions = likes + collects + comments
        notes.append({
            "title": str(row.get("title", "")).strip(),
            "date": str(row.get("date", "")).strip(),
            "impressions": impressions,
            "reads": reads,
            "ctr": ratio(reads, impressions),
            "engagement_rate": ratio(interactions, reads),
            "collect_rate": ratio(collects, reads),
            "follow_rate": ratio(followers, reads),
            "comment_rate": ratio(comments, reads),
            "interactions": interactions,
        })

    def med(key):
        # 全 0/无数据时返回 None，避免拿 0 基线误判所有笔记
        vals = [note[key] for note in notes]
        if not any(v > 0 for v in vals):
            return None
        return median(vals)

    baseline = {
        "ctr": med("ctr"),
        "engagement_rate": med("engagement_rate"),
        "collect_rate": med("collect_rate"),
        "comment_rate": med("comment_rate"),
        "follow_rate": med("follow_rate"),
        "impressions": med("impressions"),
    }

    for note in notes:
        flags = []
        for flag, needed in FLAG_REQUIREMENTS.items():
            if not needed.issubset(available):
                continue
            key = {
                "LOW_EXPOSURE": "impressions", "LOW_CTR": "ctr",
                "LOW_ENGAGEMENT": "engagement_rate", "LOW_COLLECT": "collect_rate",
                "LOW_COMMENT": "comment_rate", "LOW_FOLLOW": "follow_rate",
            }[flag]
            base_val = baseline.get(key)
            if base_val and base_val > 0 and note[key] < base_val * LOW_RATIO:
                flags.append(flag)
        note["flags"] = flags
        note["suggestions"] = [SUGGESTIONS[flag] for flag in flags]

    weaknesses = sorted(
        (note for note in notes if note["flags"]),
        key=lambda note: len(note["flags"]),
        reverse=True,
    )
    strengths = sorted(notes, key=lambda note: note["engagement_rate"], reverse=True)

    return {
        "sample_size": len(notes),
        "sample_sufficient": len(notes) >= MIN_SAMPLES,
        "available_columns": sorted(available),
        "baseline": baseline,
        "notes": notes,
        "weakest": weaknesses[:3],
        "strongest": strengths[:3],
    }


def percent(value: float) -> str:
    return f"{value * 100:.2f}%"


def fmt_rate(baseline, key, label):
    v = baseline.get(key)
    return f"{label} {percent(v)}" if v is not None else None


def print_report(result: dict, source: str) -> None:
    print("=" * 62)
    print(f"文件: {source}")
    print(f"样本: {result['sample_size']} 篇" + ("" if result["sample_sufficient"] else "（样本不足，结论仅供参考）"))
    baseline = result["baseline"]
    rates = [fmt_rate(baseline, k, lab) for k, lab in (
        ("ctr", "点击率"), ("engagement_rate", "互动率"),
        ("collect_rate", "收藏率"), ("comment_rate", "评论率"),
        ("follow_rate", "涨粉率"),
    )]
    print("基线: " + " | ".join(r for r in rates if r))
    print("-" * 62)
    for note in result["notes"]:
        status = "、".join(note["flags"]) if note["flags"] else "正常"
        print(
            f"{note['date']} | {note['title']} | "
            f"CTR {percent(note['ctr'])} | 互动 {percent(note['engagement_rate'])} | "
            f"涨粉 {percent(note['follow_rate'])} | {status}"
        )
    if result["weakest"]:
        print("-" * 62)
        print("优先复盘:")
        for note in result["weakest"]:
            print(f"[{note['title']}] {' / '.join(note['flags'])}")
            for suggestion in note["suggestions"]:
                print(f"  → {suggestion}")
    print("=" * 62)


def load_rows(path: Path) -> tuple:
    if not path.is_file():
        print(f"ERROR: 文件不存在或不可读: {path}", file=sys.stderr)
        return [], {}
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            fieldnames = reader.fieldnames or []
            columns = resolve_columns(fieldnames)
            if CORE_COLUMN not in columns:
                print(f"ERROR: CSV 缺少核心列「标题」(title)，无法确定笔记", file=sys.stderr)
                print(f"实际列: {', '.join(fieldnames)}", file=sys.stderr)
                return [], set()
            # 缺列不再整表拒收：只提示哪些诊断会被跳过
            missing = [name for name in COLUMN_ALIASES if name not in columns]
            if missing:
                skipped = []
                for col in missing:
                    affected = [f for f, cols in FLAG_REQUIREMENTS.items() if col in cols]
                    skipped.extend(affected)
                print(f"提示: 缺少列 {', '.join(missing)}，将跳过对应诊断"
                      + (f"（{', '.join(dict.fromkeys(skipped))}）" if skipped else ""), file=sys.stderr)
            rows = []
            for raw in reader:
                rows.append({canonical: raw.get(original, "") for canonical, original in columns.items()})
    except UnicodeDecodeError:
        print(f"ERROR: 文件不是 UTF-8 编码: {path}", file=sys.stderr)
        return [], {}
    return rows, columns


def main() -> int:
    safe_stdout()
    parser = argparse.ArgumentParser(
        description="小红书笔记数据复盘：计算指标基线并给出低于基线的归因建议",
    )
    parser.add_argument("--csv", required=True, help="笔记数据 CSV 路径")
    parser.add_argument("--json", action="store_true", help="输出 JSON 结果")
    parser.add_argument("--version", action="version", version=f"analyze_performance.py {VERSION}")
    args = parser.parse_args()

    path = Path(args.csv)
    rows, columns = load_rows(path)
    if not columns:
        return 4 if path.is_file() else 2
    if not rows:
        print("ERROR: CSV 没有数据行", file=sys.stderr)
        return 2

    result = analyze(rows, set(columns))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_report(result, str(path))
    return 0


if __name__ == "__main__":
    sys.exit(main())