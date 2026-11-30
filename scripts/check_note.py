#!/usr/bin/env python3
"""check_note.py — 小红书笔记确定性校验

用法:
    python check_note.py --file notes/2026-11-26/demo.md --niche 职场
    python check_note.py --text "..." --json
    python check_note.py --file a.md --file b.md --wordlist-dir assets/wordlists

检查项:
    1. 标题长度与信息量
    2. 正文字数、段落行数
    3. 标签数量
    4. 广告法绝对化用语
    5. 垂类高风险宣称
    6. 站外导流痕迹
    7. emoji 密度、中文半角标点
    8. 结构完整性（标题/正文/标签/封面/配图脚本）
    9. 开头钩子与结尾 CTA 信号

退出码:
    0  无 HIGH 级问题
    1  存在 HIGH 级问题
    2  参数错误或文件不可读
    3  --strict 模式下存在 MEDIUM 级问题
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
DEFAULT_WORDLIST_DIR = SKILL_ROOT / "assets" / "wordlists"

VERSION = "1.2.0"

INVISIBLE_CHARS = "\ufeff\u200b\u200c\u200d\u2060"

TITLE_MAX_CHARS = 20
TITLE_MIN_CHARS = 6
BODY_MAX_CHARS = 1000
BODY_MIN_CHARS = 80
TAG_MIN = 5
TAG_MAX = 10
PARAGRAPH_MAX_LINES = 4
COVER_MAX_CHARS = 12
# emoji 按密度判断：每 100 字正文不超过 EMOJI_PER_100_CHARS 个，
# 短笔记允许 EMOJI_MIN_FLOOR 个，避免 80 字和 1000 字用一个绝对数误判。
EMOJI_PER_100_CHARS = 3
EMOJI_MIN_FLOOR = 6

EXIT_OK = 0
EXIT_HIGH = 1
EXIT_USAGE = 2
EXIT_STRICT = 3

SECTION_RE = re.compile(r"^##\s+(.+?)\s*$")
H1_RE = re.compile(r"^#\s+(.+?)\s*$")
TAG_RE = re.compile(r"[#＃][^\s#＃，,。.！!？?；;：:、]+")
EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F\u2B00-\u2BFF]")
CJK_HALF_PUNCT_RE = re.compile(r"[\u4e00-\u9fff][,\.!?;:]")
CONTACT_RE = re.compile(
    r"(微信(?!读书|支付|运动|公众号|小程序|视频号|表情|输入法|文件传输|企业版|团队版)"
    r"|(?<![a-zA-Z])vx(?![a-zA-Z])|v信|威信|加我|加V|关注公众号|私信我领取|私信领取"
    r"|扫码|二维码|[\w.+-]+@[\w-]+\.[\w.]+|(?<!\d)1[3-9]\d{9}(?!\d))",
    re.IGNORECASE,
)

SECTION_ALIASES = {
    "alt_titles": ["标题备选", "备选标题", "标题方案"],
    "body": ["正文", "笔记正文"],
    "tags": ["标签", "话题标签"],
    "cover": ["封面文案", "封面"],
    "images": ["配图脚本", "图文脚本", "配图"],
    "pinned": ["置顶评论", "评论区置顶"],
}

RESERVED_HEADINGS = tuple(
    alias for aliases in SECTION_ALIASES.values() for alias in aliases
)
HEADING_SUFFIX_SEPARATORS = ("（", "(", "：", ":", " ", "-", "—", "【", "[")

HOOK_SIGNALS = [
    "？", "?", "你是不是", "别再", "千万不要", "千万别", "为什么", "怎么",
    "终于", "才发现", "后悔", "3个", "三个", "5个", "五个", "！", "!",
]
CTA_SIGNALS = [
    "评论区", "收藏", "关注", "点赞", "留言", "告诉我", "你们", "需要的话",
    "下一篇", "蹲", "码住", "转发", "私信", "讨论", "选一个",
]

LEVEL_WEIGHT = {"HIGH": 20, "MEDIUM": 10, "LOW": 3, "INFO": 0}

# 第一人称体验话术：这些前缀出现时，「首选/唯一/最…」多为个人体验而非绝对化宣传，
# 从 HIGH 降为 LOW（仍提示复核，但不误判为违规）。命中词本身仍需人工确认。
EXPERIENCE_PREFIXES = (
    "我用", "我选", "我首选", "我个人", "我个人觉得", "我觉得", "我认为",
    "对我来说", "我目前", "我用的", "我用下来", "我自己", "我的首选",
    "亲测", "实测", "自测", "仅代表个人", "个人感受", "个人体验",
)

ORDINAL_EXEMPT_WORDS = {"第一"}
ORDINAL_SAFE_FOLLOWERS = (
    "行", "步", "次", "天", "个", "章", "条", "页", "段", "句", "层", "轮",
    "反应", "印象", "感觉", "眼", "时间", "件事", "桶金", "批",
    "期", "种", "款", "本", "张", "套", "招", "课", "版", "季", "集", "篇",
    "梯队", "性原理", "人称", "手", "线", "责任", "作者", "信号", "现场",
    "故乡", "顺位", "优先", "位", "名",
)
ORDINAL_BOOST_PREFIXES = (
    "销量", "行业", "全网", "全国", "全球", "排名", "口碑", "人气",
    "品牌", "市场", "同类", "榜单", "业绩", "平台", "渠道", "类目",
    "店铺", "门店", "天猫", "淘宝", "京东", "抖音", "全类",
)


def find_occurrences(text: str, word: str) -> list:
    """返回词在文本中的命中片段，序数用法（如「第一行」）不计入。"""
    lowered = text.lower()
    target = word.lower()
    hits = []
    start = 0
    while True:
        index = lowered.find(target, start)
        if index == -1:
            break
        start = index + len(target)
        if word in ORDINAL_EXEMPT_WORDS:
            follower = text[index + len(word): index + len(word) + 3]
            prefix = text[max(0, index - 4): index]
            boosted = any(item in prefix for item in ORDINAL_BOOST_PREFIXES)
            if not boosted and any(follower.startswith(item) for item in ORDINAL_SAFE_FOLLOWERS):
                continue
        left = max(0, index - 6)
        right = min(len(text), index + len(word) + 6)
        hits.append(text[left:right].replace("\n", " "))
    return hits


def safe_stdout() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


def normalize_key(key: str) -> str:
    return key.strip().replace(" ", "").replace("\u3000", "")


def clean_invisible(text: str) -> str:
    """移除 BOM 与零宽字符，避免污染标题和字数统计。"""
    for ch in INVISIBLE_CHARS:
        text = text.replace(ch, "")
    return text


def char_len(text: str) -> int:
    return len(clean_invisible(text).strip())


def matches_alias(heading: str, alias: str) -> bool:
    if heading == alias:
        return True
    if heading.startswith(alias) and heading[len(alias):len(alias) + 1] in HEADING_SUFFIX_SEPARATORS:
        return True
    return False


def is_reserved_heading(key: str) -> bool:
    return any(matches_alias(key, alias) for alias in RESERVED_HEADINGS)


def parse_sections(text: str) -> tuple:
    """只把已知字段标题当作分隔，正文内的小标题（如「## 第一步」）保留在正文中。"""
    sections = {"_head": []}
    current = "_head"
    recognized = False
    for line in text.splitlines():
        match = SECTION_RE.match(line)
        if match:
            key = normalize_key(match.group(1))
            if is_reserved_heading(key):
                current = key
                sections.setdefault(current, [])
                recognized = True
                continue
        sections.setdefault(current, []).append(line)
    return sections, recognized


def get_section(sections: dict, key: str) -> str:
    aliases = SECTION_ALIASES.get(key, [])
    for alias in aliases:
        for section_key, lines in sections.items():
            if section_key == "_head":
                continue
            if section_key == alias or matches_alias(section_key, alias):
                return "\n".join(lines).strip()
    return ""


def get_title(sections: dict) -> str:
    for line in sections.get("_head", []):
        cleaned = clean_invisible(line).strip()
        if cleaned.startswith("<!--"):
            continue
        match = H1_RE.match(cleaned)
        if match:
            return match.group(1).strip()
    for line in sections.get("_head", []):
        cleaned = clean_invisible(line).strip()
        if not cleaned or cleaned.startswith("<!--"):
            continue
        candidate = cleaned.lstrip("#").strip()
        if candidate:
            return candidate
    return ""


def get_body(sections: dict) -> str:
    body = get_section(sections, "body")
    if body:
        return body
    head_lines = sections.get("_head", [])
    if len(head_lines) > 1:
        return "\n".join(head_lines[1:]).strip()
    return ""


def get_cover_big(sections: dict) -> str:
    cover = get_section(sections, "cover")
    if not cover:
        return ""
    match = re.search(r"大字\s*[:：]\s*(.+)", cover)
    if match:
        return match.group(1).strip()
    return cover.strip()


def collect_tags(tags_text: str, full_text: str) -> list:
    source = tags_text if tags_text else full_text
    seen = []
    for tag in TAG_RE.findall(source):
        if tag not in seen:
            seen.append(tag)
    return seen


def max_paragraph_lines(body: str) -> int:
    paragraphs = re.split(r"\n\s*\n", body.strip())
    longest = 0
    for paragraph in paragraphs:
        lines = [line for line in paragraph.splitlines() if line.strip()]
        longest = max(longest, len(lines))
    return longest


def load_absolute_terms(path: Path) -> tuple:
    terms = []
    if not path.exists():
        return terms, False
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [part.strip() for part in line.split("|")]
        word = parts[0]
        if not word:
            continue
        terms.append({"word": word, "advice": parts[1] if len(parts) > 1 else ""})
    return terms, True


def load_risky_terms(path: Path) -> tuple:
    terms = []
    if not path.exists():
        return terms, False
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [part.strip() for part in line.split("|")]
        word = parts[0]
        if not word:
            continue
        niches = []
        if len(parts) > 1 and parts[1]:
            niches = [item.strip() for item in parts[1].split(",") if item.strip()]
        else:
            niches = ["general"]
        terms.append({
            "word": word,
            "niches": niches,
            "note": parts[2] if len(parts) > 2 else "",
        })
    return terms, True


def niche_matches(niches: list, niche: str) -> bool:
    if not niche:
        return False
    target = niche.lower()
    for item in niches:
        low = item.lower()
        if low in ("general", "通用", "all"):
            return True
        if low in target or target in low:
            return True
    return False


def add_finding(findings, level, code, message, evidence=""):
    findings.append({
        "level": level,
        "code": code,
        "message": message,
        "evidence": evidence[:80],
    })


def check_text(text: str, niche: str, wordlist_dir: Path, file_label: str) -> dict:
    text = clean_invisible(text)
    sections, has_structure = parse_sections(text)
    title = get_title(sections)
    body = get_body(sections)
    alt_titles = get_section(sections, "alt_titles")
    tags_text = get_section(sections, "tags")
    tags = collect_tags(tags_text, text)
    cover_big = get_cover_big(sections)
    images = get_section(sections, "images")

    findings = []

    if not title:
        add_finding(findings, "HIGH", "STRUCT_TITLE_MISSING", "缺少主标题")
    if not body:
        add_finding(findings, "HIGH", "STRUCT_BODY_MISSING", "缺少正文段落")
    if has_structure:
        if not tags:
            add_finding(findings, "MEDIUM", "STRUCT_TAGS_MISSING", "缺少标签，流量入口不足")
        if not cover_big:
            add_finding(findings, "MEDIUM", "STRUCT_COVER_MISSING", "缺少封面大字")
        if not images:
            add_finding(findings, "MEDIUM", "STRUCT_IMAGES_MISSING", "缺少配图脚本")
        if not alt_titles:
            add_finding(findings, "LOW", "STRUCT_ALT_TITLES_MISSING", "缺少标题备选，无法做 A/B")
    elif title and body:
        add_finding(
            findings, "INFO", "LEGACY_PLAIN_TEXT",
            "未检测到模板字段，按纯文本体检：只检查长度、敏感词与排版，不判定结构缺失",
        )

    title_chars = char_len(title)
    if title and title_chars > TITLE_MAX_CHARS:
        add_finding(
            findings, "HIGH", "TITLE_TOO_LONG",
            f"标题 {title_chars} 字，超过 {TITLE_MAX_CHARS} 字上限，存在截断风险",
            title,
        )
    elif title and title_chars < TITLE_MIN_CHARS:
        add_finding(
            findings, "MEDIUM", "TITLE_TOO_SHORT",
            f"标题仅 {title_chars} 字，信息量可能不足",
            title,
        )

    body_chars = char_len(re.sub(r"\s", "", body))
    if body_chars > BODY_MAX_CHARS:
        add_finding(
            findings, "HIGH", "BODY_TOO_LONG",
            f"正文 {body_chars} 字（不含空白），超过 {BODY_MAX_CHARS} 字展示上限",
        )
    elif body and body_chars < BODY_MIN_CHARS:
        add_finding(
            findings, "MEDIUM", "BODY_TOO_SHORT",
            f"正文仅 {body_chars} 字，信息密度可能不足",
        )

    body_lines = len([line for line in body.splitlines() if line.strip()]) if body else 0
    longest_paragraph = max_paragraph_lines(body) if body else 0
    if longest_paragraph > PARAGRAPH_MAX_LINES:
        add_finding(
            findings, "MEDIUM", "PARAGRAPH_TOO_LONG",
            f"存在 {longest_paragraph} 行的长段落，移动端可读性差，建议拆到 4 行以内",
        )

    tag_count = len(tags)
    tag_evidence = " ".join(tags[:10])
    if tag_count and tag_count < TAG_MIN:
        add_finding(
            findings, "MEDIUM", "TAG_COUNT_LOW",
            f"标签数量 {tag_count}，建议 {TAG_MIN}-{TAG_MAX} 个",
            tag_evidence,
        )
    elif tag_count > TAG_MAX:
        add_finding(
            findings, "MEDIUM", "TAG_COUNT_HIGH",
            f"标签数量 {tag_count}，超过 {TAG_MAX} 个易被判堆砌",
            tag_evidence,
        )

    cover_chars = char_len(cover_big)
    if cover_big and cover_chars > COVER_MAX_CHARS:
        add_finding(
            findings, "MEDIUM", "COVER_TOO_LONG",
            f"封面大字 {cover_chars} 字，建议不超过 {COVER_MAX_CHARS} 字",
            cover_big,
        )

    if cover_big and title and cover_big == title:
        add_finding(
            findings, "LOW", "COVER_DUPLICATE_TITLE",
            "封面大字与主标题完全相同，浪费了一个信息位",
        )

    full_lower = text.lower()
    absolute_terms, absolute_loaded = load_absolute_terms(wordlist_dir / "absolute-terms.txt")
    if not absolute_loaded:
        add_finding(findings, "INFO", "WORDLIST_ABSOLUTE_MISSING", "未找到绝对化用语词库，跳过该项检查")
    # 段落级体验语境：小红书笔记通篇第一人称，只要出现明确体验标志，
    # 本篇的绝对化用语整体降为 LOW 提示（避免同段里前后词判定不一致）。
    # 纯宣传话术（「本产品100%安全」「全网第一」）没有这些标志，仍判 HIGH。
    is_experience_note = any(p in text for p in EXPERIENCE_PREFIXES)
    matched_absolute = []
    absolute_hits = []
    for term in absolute_terms:
        hits = find_occurrences(text, term["word"])
        if hits:
            absolute_hits.append((term["word"], hits))
    kept = []
    for word, hits in sorted(absolute_hits, key=lambda item: len(item[0]), reverse=True):
        if any(word != longer and word in longer for longer, _ in kept):
            continue
        kept.append((word, hits))
    matched_absolute = [word for word, _ in kept]
    if matched_absolute:
        evidence = "；".join(f"{word}（{' / '.join(hits[:2])}）" for word, hits in kept)
        if is_experience_note:
            add_finding(
                findings, "LOW", "ABSOLUTE_TERM_EXPERIENCE",
                "命中绝对化用语，但本篇是第一人称体验口吻（我首选/亲测等），通常可用；"
                "若面向公众宣传仍建议软化：" + "、".join(matched_absolute),
                evidence[:80],
            )
        else:
            add_finding(
                findings, "HIGH", "ABSOLUTE_TERM",
                "命中广告法风险用语，需替换或补充可核实依据：" + "、".join(matched_absolute),
                evidence[:80],
            )

    risky_terms, risky_loaded = load_risky_terms(wordlist_dir / "risky-claims.txt")
    if not risky_loaded:
        add_finding(findings, "INFO", "WORDLIST_RISKY_MISSING", "未找到风险宣称词库，跳过该项检查")

    present_risky = [term for term in risky_terms if term["word"].lower() in full_lower]
    if niche:
        matched_risky = [term for term in present_risky if niche_matches(term["niches"], niche)]
        other_risky = [term for term in present_risky if not niche_matches(term["niches"], niche)]
        if matched_risky:
            detail = "；".join(f"{item['word']}（{item['note']}）" for item in matched_risky[:5])
            add_finding(
                findings, "HIGH", "RISKY_CLAIM",
                "命中本垂类高风险宣称，需资质或改为体验描述：" + "、".join(item["word"] for item in matched_risky),
                detail,
            )
        if other_risky:
            add_finding(
                findings, "LOW", "RISKY_CLAIM_OTHER_NICHE",
                "命中其他垂类风险词，当前垂类通常不适用，可人工确认：" + "、".join(dict.fromkeys(item["word"] for item in other_risky)),
                f"当前垂类：{niche}",
            )
    elif present_risky:
        add_finding(
            findings, "MEDIUM", "RISKY_CLAIM_UNVERIFIED",
            "未指定垂类，命中风险宣称需人工确认：" + "、".join(dict.fromkeys(item["word"] for item in present_risky)),
            "建议补 --niche 以获得垂类精确判定",
        )
        add_finding(
            findings, "INFO", "NICHE_NOT_SPECIFIED",
            "未指定 --niche，风险词按人工复核处理，不直接判定为违规",
        )

    contact = CONTACT_RE.search(text)
    if contact:
        add_finding(
            findings, "HIGH", "EXTERNAL_CONTACT",
            "检测到疑似站外导流信息，平台限流高风险",
            contact.group(0),
        )

    emoji_count = len(EMOJI_RE.findall(text))
    body_len_for_density = len(re.sub(r"\s", "", body)) if body else 0
    emoji_limit = max(EMOJI_MIN_FLOOR, int(body_len_for_density * EMOJI_PER_100_CHARS / 100))
    if emoji_count > emoji_limit:
        add_finding(
            findings, "LOW", "EMOJI_DENSE",
            f"emoji 数量 {emoji_count}，正文 {body_len_for_density} 字，"
            f"建议不超过 {emoji_limit} 个（约每 100 字 {EMOJI_PER_100_CHARS} 个）",
        )

    half_punct = CJK_HALF_PUNCT_RE.findall(text)
    if half_punct:
        add_finding(
            findings, "LOW", "HALF_WIDTH_PUNCT",
            f"检测到 {len(half_punct)} 处中文后接半角标点，建议统一为全角",
            "".join(half_punct[:10]),
        )

    if re.search(r"\n\s*\n\s*\n", text.strip()):
        add_finding(findings, "LOW", "EXTRA_BLANK_LINE", "存在连续空行，影响排版紧凑度")

    hook_window = body[:60]
    has_hook = any(signal in hook_window for signal in HOOK_SIGNALS) if body else False
    if body and not has_hook:
        add_finding(
            findings, "LOW", "HOOK_WEAK",
            "正文开头 60 字内未检测到明显钩子信号，建议前 2 行直接给痛点、反常识或结果",
        )

    cta_window = body[-100:]
    has_cta = any(signal in cta_window for signal in CTA_SIGNALS) if body else False
    if body and not has_cta:
        add_finding(
            findings, "LOW", "CTA_MISSING",
            "结尾 100 字内未检测到互动引导，建议补一个低门槛 CTA",
        )

    score = 100 - sum(LEVEL_WEIGHT.get(item["level"], 0) for item in findings)
    score = max(0, score)
    has_high = any(item["level"] == "HIGH" for item in findings)
    has_medium = any(item["level"] == "MEDIUM" for item in findings)
    if has_high:
        status = "FAIL"
    elif has_medium:
        status = "WARNING"
    else:
        status = "PASS"

    level_order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "INFO": 3}
    findings.sort(key=lambda item: level_order.get(item["level"], 9))

    return {
        "file": file_label,
        "niche": niche,
        "status": status,
        "score": score,
        "metrics": {
            "title_chars": title_chars,
            "body_chars": body_chars,
            "body_lines": body_lines,
            "max_paragraph_lines": longest_paragraph,
            "tag_count": tag_count,
            "emoji_count": emoji_count,
            "has_hook": has_hook,
            "has_cta": has_cta,
        },
        "findings": findings,
    }


def print_text_report(results: list) -> None:
    for result in results:
        print("=" * 60)
        print(f"文件: {result['file']}")
        print(f"垂类: {result['niche'] or '未指定'}")
        print(f"状态: {result['status']}  评分: {result['score']}")
        metrics = result["metrics"]
        print(
            "指标: "
            f"标题 {metrics['title_chars']} 字 | "
            f"正文 {metrics['body_chars']} 字 | "
            f"标签 {metrics['tag_count']} 个 | "
            f"最长段 {metrics['max_paragraph_lines']} 行 | "
            f"emoji {metrics['emoji_count']}"
        )
        if not result["findings"]:
            print("问题: 无")
            continue
        print("问题:")
        for finding in result["findings"]:
            evidence = f" | 证据: {finding['evidence']}" if finding["evidence"] else ""
            print(f"  [{finding['level']}] {finding['code']}: {finding['message']}{evidence}")
    print("=" * 60)


def gather_targets(args) -> list:
    targets = []
    for path_str in args.file:
        path = Path(path_str)
        if not path.is_file():
            print(f"ERROR: 文件不存在或不可读: {path}", file=sys.stderr)
            sys.exit(EXIT_USAGE)
        try:
            content = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            print(f"ERROR: 文件不是 UTF-8 编码: {path}", file=sys.stderr)
            sys.exit(EXIT_USAGE)
        targets.append((path_str, content))
    for dir_str in args.dir:
        folder = Path(dir_str)
        if not folder.is_dir():
            print(f"ERROR: 目录不存在或不可读: {folder}", file=sys.stderr)
            sys.exit(EXIT_USAGE)
        for note in sorted(folder.rglob("*.md")):
            try:
                content = note.read_text(encoding="utf-8-sig")
            except UnicodeDecodeError:
                print(f"ERROR: 文件不是 UTF-8 编码: {note}", file=sys.stderr)
                sys.exit(EXIT_USAGE)
            targets.append((str(note), content))
    if args.text:
        targets.append(("<text>", args.text))
    return targets


def main() -> int:
    safe_stdout()
    parser = argparse.ArgumentParser(
        description="小红书笔记确定性校验：字数、标签、敏感词、结构、排版",
    )
    parser.add_argument("--file", "-f", action="append", default=[], help="笔记 md 路径，可重复传入")
    parser.add_argument("--dir", "-d", action="append", default=[], help="批量校验目录下的 .md，可重复传入")
    parser.add_argument("--text", "-t", default="", help="直接传入笔记文本")
    parser.add_argument("--niche", "-n", default="", help="垂类，例如 职场、美妆、本地生活")
    parser.add_argument(
        "--wordlist-dir",
        default=str(DEFAULT_WORDLIST_DIR),
        help="词库目录，默认使用 Skill 内置 assets/wordlists",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON 报告")
    parser.add_argument("--strict", action="store_true", help="存在 MEDIUM 级问题时也返回非零退出码")
    parser.add_argument("--version", action="version", version=f"check_note.py {VERSION}")
    args = parser.parse_args()

    targets = gather_targets(args)
    if not targets:
        parser.print_help()
        print("\nERROR: 至少需要 --file、--dir 或 --text", file=sys.stderr)
        return EXIT_USAGE

    wordlist_dir = Path(args.wordlist_dir)
    if not wordlist_dir.is_absolute():
        wordlist_dir = (Path.cwd() / wordlist_dir).resolve()

    results = [
        check_text(text, args.niche, wordlist_dir, label)
        for label, text in targets
    ]

    if args.json:
        payload = results[0] if len(results) == 1 else results
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print_text_report(results)

    if any(result["status"] == "FAIL" for result in results):
        return EXIT_HIGH
    if args.strict and any(result["status"] == "WARNING" for result in results):
        return EXIT_STRICT
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())