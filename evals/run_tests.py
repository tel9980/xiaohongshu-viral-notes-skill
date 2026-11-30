#!/usr/bin/env python3
"""Creator tests for check_note.py (TEST DATA ONLY)

运行:
    python3 evals/run_tests.py

测试数据仅用于验证脚本行为，不进入生产内容路径。
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

EVALS_DIR = Path(__file__).resolve().parent
SKILL_ROOT = EVALS_DIR.parent
SCRIPT = SKILL_ROOT / "scripts" / "check_note.py"
PERF_SCRIPT = SKILL_ROOT / "scripts" / "analyze_performance.py"
CASES = EVALS_DIR / "cases"

passed = 0
failed = 0
failures = []


def run(args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def run_perf(args):
    return subprocess.run(
        [sys.executable, str(PERF_SCRIPT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def assert_true(condition, label, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"  [PASS] {label}")
    else:
        failed += 1
        failures.append(label)
        print(f"  [FAIL] {label} {detail}")


def codes_of(payload):
    if isinstance(payload, list):
        payload = payload[0]
    return {item["code"] for item in payload["findings"]}


def test_good_note():
    result = run(["--file", str(CASES / "good-note.md"), "--niche", "职场", "--json"])
    payload = json.loads(result.stdout)
    assert_true(result.returncode == 0, "good-note 退出码为 0", result.stderr)
    assert_true(payload["status"] == "PASS", "good-note 状态为 PASS", payload["status"])
    assert_true(payload["score"] == 100, "good-note 评分 100", payload["score"])
    assert_true(payload["metrics"]["tag_count"] >= 5, "good-note 标签数量达标")
    assert_true(not any(f["level"] == "HIGH" for f in payload["findings"]), "good-note 无 HIGH")


def test_bad_note():
    result = run(["--file", str(CASES / "bad-note.md"), "--niche", "美妆", "--json"])
    payload = json.loads(result.stdout)
    codes = codes_of(payload)
    assert_true(result.returncode == 1, "bad-note 退出码为 1", result.stderr)
    assert_true(payload["status"] == "FAIL", "bad-note 状态为 FAIL")
    for expected in ["TITLE_TOO_LONG", "ABSOLUTE_TERM", "EXTERNAL_CONTACT", "STRUCT_TAGS_MISSING", "RISKY_CLAIM"]:
        assert_true(expected in codes, f"bad-note 命中 {expected}", sorted(codes))


def test_text_input():
    result = run(["--text", "随便写点内容", "--json"])
    payload = json.loads(result.stdout)
    codes = codes_of(payload)
    assert_true(result.returncode == 1, "纯文本短输入退出码为 1")
    assert_true("STRUCT_BODY_MISSING" in codes, "纯文本输入命中正文缺失", sorted(codes))


def test_strict_mode():
    with tempfile.TemporaryDirectory() as tmp:
        note = Path(tmp) / "medium.md"
        note.write_text(
            "# 周报三段结构写法\n\n## 正文\n" + "你是不是也遇到过这种情况。" * 8
            + "\n\n## 标签\n#a #b #c\n\n## 封面\n大字：周报三段\n构图：三段式\n配色：米白\n\n## 配图脚本\n1. 首图\n",
            encoding="utf-8",
        )
        normal = run(["--file", str(note), "--json"])
        strict = run(["--file", str(note), "--strict"])
        payload = json.loads(normal.stdout)
        assert_true(payload["status"] == "WARNING", "MEDIUM-only 笔记状态为 WARNING", payload["status"])
        assert_true(normal.returncode == 0, "非 strict 下 MEDIUM 返回 0", normal.returncode)
        assert_true(strict.returncode == 3, "strict 下 MEDIUM 返回 3", strict.returncode)


def test_bom_and_zero_width():
    with tempfile.TemporaryDirectory() as tmp:
        note = Path(tmp) / "bom.md"
        title = "周报总被打回问题不在内容上啊"
        note.write_text(
            "\ufeff# " + title + "\u200b\n\n## 正文\n" + "你是不是也遇到过。".ljust(60, "？")
            + "\n\n## 标签\n#a #b #c #d #e\n",
            encoding="utf-8",
        )
        result = run(["--file", str(note), "--niche", "职场", "--json"])
        payload = json.loads(result.stdout)
        assert_true(payload["metrics"]["title_chars"] == len(title), "BOM/零宽字符不计入标题字数", payload["metrics"]["title_chars"])
        assert_true("TITLE_TOO_LONG" not in codes_of(payload), "BOM 不触发标题超长误判")
        assert_true(not any(f["code"] == "STRUCT_TITLE_MISSING" for f in payload["findings"]), "BOM 不影响标题识别")


def test_ordinal_exemption():
    base = "# 测试标题内容如下\n\n## 正文\n你是不是也遇到过这种情况。{}\n\n## 标签\n#a #b #c #d #e\n"
    safe = run(["--text", base.format("第一行写结论。"), "--niche", "通用", "--json"])
    rank = run(["--text", base.format("今天比赛拿了第一名。"), "--niche", "通用", "--json"])
    risky = run(["--text", base.format("这个品牌全网第一位。"), "--niche", "通用", "--json"])
    platform = run(["--text", base.format("这个产品全平台第一名。"), "--niche", "通用", "--json"])
    assert_true("ABSOLUTE_TERM" not in codes_of(json.loads(safe.stdout)), "「第一行」不误报")
    assert_true("ABSOLUTE_TERM" not in codes_of(json.loads(rank.stdout)), "「第一名」事实表达不误报")
    assert_true("ABSOLUTE_TERM" in codes_of(json.loads(risky.stdout)), "「全网第一位」命中")
    assert_true("ABSOLUTE_TERM" in codes_of(json.loads(platform.stdout)), "「全平台第一名」命中")


def test_empty_file():
    with tempfile.TemporaryDirectory() as tmp:
        note = Path(tmp) / "empty.md"
        note.write_text("", encoding="utf-8")
        result = run(["--file", str(note), "--json"])
        payload = json.loads(result.stdout)
        assert_true(result.returncode == 1, "空文件退出码为 1")
        assert_true("STRUCT_TITLE_MISSING" in codes_of(payload), "空文件命中标题缺失")
        assert_true("STRUCT_BODY_MISSING" in codes_of(payload), "空文件命中正文缺失")


def test_multi_file_json():
    result = run(["--file", str(CASES / "good-note.md"), "--file", str(CASES / "bad-note.md"), "--json"])
    payload = json.loads(result.stdout)
    assert_true(isinstance(payload, list), "多文件 JSON 输出为数组")
    assert_true(len(payload) == 2, "多文件 JSON 条目数为 2", len(payload) if isinstance(payload, list) else "n/a")


def test_dir_mode():
    result = run(["--dir", str(CASES), "--niche", "职场", "--json"])
    payload = json.loads(result.stdout)
    assert_true(isinstance(payload, list) and len(payload) == 2, "--dir 批量返回 2 篇")
    assert_true(result.returncode == 1, "--dir 批量含硬伤时退出码为 1")


def test_niche_risk_fallback():
    base = "# 测试标题内容如下\n\n## 正文\n你是不是也遇到过这种情况。{}。\n\n## 标签\n#a #b #c #d #e\n"
    no_niche = run(["--text", base.format("用了三天美白"), "--json"])
    with_niche = run(["--text", base.format("用了三天美白"), "--niche", "美妆", "--json"])
    codes_no = codes_of(json.loads(no_niche.stdout))
    codes_with = codes_of(json.loads(with_niche.stdout))
    assert_true("RISKY_CLAIM_UNVERIFIED" in codes_no, "未指定垂类时风险词不静默", sorted(codes_no))
    assert_true("RISKY_CLAIM" not in codes_no, "未指定垂类时不直接判违规")
    assert_true("RISKY_CLAIM" in codes_with, "指定美妆时判为高风险")


def test_body_subheading():
    text = (
        "# 换季护肤三步走\n\n## 正文\n你是不是也遇到过换季爆皮。\n\n## 第一步\n先停掉所有酸类，只保留温和洁面和基础保湿。\n\n"
        "## 第二步\n连续三天只做保湿，观察泛红有没有减轻。\n\n## 第三步\n稳定后再逐项加回功效产品，每次只加一个。\n\n"
        "## 标签\n#护肤 #换季 #敏感肌 #保湿 #屏障\n\n## 封面\n大字：换季先停酸\n\n## 配图脚本\n1. 首图\n"
    )
    payload = json.loads(run(["--text", text, "--niche", "美妆", "--json"]).stdout)
    assert_true(payload["metrics"]["body_chars"] > 60, "正文内小标题不截断正文", payload["metrics"]["body_chars"])
    assert_true("BODY_TOO_SHORT" not in codes_of(payload), "正文内小标题不触发正文过短")

    polluted = (
        "# 换季护肤三步走\n\n## 正文\n你是不是也遇到过换季爆皮。" + "先停掉酸类，只做基础保湿。" * 5
        + "\n\n## 标签来源\n参考同类笔记整理。\n\n## 标签\n#护肤 #换季 #敏感肌 #保湿 #屏障\n\n## 封面\n大字：换季先停酸\n\n## 配图脚本\n1. 首图\n"
    )
    payload2 = json.loads(run(["--text", polluted, "--niche", "美妆", "--json"]).stdout)
    assert_true(payload2["metrics"]["tag_count"] >= 5, "「## 标签来源」不污染标签解析", payload2["metrics"]["tag_count"])
    assert_true("STRUCT_TAGS_MISSING" not in codes_of(payload2), "「## 标签来源」不触发标签缺失")


def test_contact_false_positive():
    text = (
        "# 微信读书年度总结\n\n## 正文\n你是不是也好奇。我最近在微信读书上看完了 8 本书，用微信支付买了会员。\n\n"
        "## 标签\n#阅读 #读书 #年度总结 #书单 #自律\n\n## 封面\n大字：年度书单\n\n## 配图脚本\n1. 首图\n"
    )
    codes = codes_of(json.loads(run(["--text", text, "--niche", "职场", "--json"]).stdout))
    assert_true("EXTERNAL_CONTACT" not in codes, "微信读书/微信支付不误判导流", sorted(codes))

    positive = (
        "# 资料领取入口\n\n## 正文\n你是不是也想系统学。关注公众号领资料，或发邮件到 abc@example.com。\n\n"
        "## 标签\n#a #b #c #d #e\n\n## 封面\n大字：系统学习\n\n## 配图脚本\n1. 首图\n"
    )
    positive_codes = codes_of(json.loads(run(["--text", positive, "--niche", "职场", "--json"]).stdout))
    assert_true("EXTERNAL_CONTACT" in positive_codes, "关注公众号/邮箱命中导流", sorted(positive_codes))


def test_legacy_plain_text():
    text = (
        "# 去年我踩过的三个坑\n\n第一个坑是盲目报课，第二个坑是熬夜赶工，第三个坑是不做复盘。"
        "后来我调整了节奏，把每周复盘固定下来，返工明显减少。\n"
    )
    result = run(["--text", text, "--json"])
    payload = json.loads(result.stdout)
    codes = codes_of(payload)
    assert_true("LEGACY_PLAIN_TEXT" in codes, "纯旧稿进入纯文本体检模式", sorted(codes))
    assert_true("STRUCT_TAGS_MISSING" not in codes, "纯旧稿不报标签结构缺失")
    assert_true(payload["status"] != "FAIL", "纯旧稿不因结构缺失判 FAIL", payload["status"])


def test_non_utf8_file():
    with tempfile.TemporaryDirectory() as tmp:
        note = Path(tmp) / "gbk.md"
        note.write_bytes("# 标题\n\n正文内容".encode("gbk"))
        result = run(["--file", str(note), "--json"])
        assert_true(result.returncode == 2, "非 UTF-8 文件返回退出码 2", result.returncode)


def test_long_text_performance():
    with tempfile.TemporaryDirectory() as tmp:
        note = Path(tmp) / "big.md"
        note.write_text(
            "# 大文本压测标题\n\n## 正文\n" + ("这是一段普通内容，用来测试脚本在长文本下的表现。" * 1200)
            + "\n\n## 标签\n#a #b #c #d #e\n",
            encoding="utf-8",
        )
        start = time.time()
        result = run(["--file", str(note), "--json"])
        elapsed = time.time() - start
        assert_true(result.returncode in (0, 1), "长文本正常返回")
        assert_true(elapsed < 3.0, f"86KB 文本耗时低于 3s（实际 {elapsed:.2f}s）")


def test_version():
    result = run(["--version"])
    assert_true(result.returncode == 0, "--version 正常退出")
    assert_true("check_note.py 1.2.0" in result.stdout, "--version 输出版本号", result.stdout.strip())


def test_missing_wordlist():
    with tempfile.TemporaryDirectory() as empty_dir:
        result = run([
            "--file", str(CASES / "good-note.md"),
            "--wordlist-dir", empty_dir,
            "--json",
        ])
        payload = json.loads(result.stdout)
        codes = codes_of(payload)
        assert_true(result.returncode == 0, "词库缺失时脚本不崩溃")
        assert_true("WORDLIST_ABSOLUTE_MISSING" in codes, "词库缺失时输出 INFO 提示", sorted(codes))


def test_performance_analysis():
    result = run_perf(["--csv", str(CASES / "performance-sample.csv"), "--json"])
    payload = json.loads(result.stdout)
    assert_true(result.returncode == 0, "复盘脚本正常退出", result.stderr)
    assert_true(payload["sample_size"] == 6, "复盘脚本读取 6 行")
    assert_true(payload["sample_sufficient"] is True, "样本量 6 判定为充足")
    weak = [note for note in payload["notes"] if note["flags"]]
    assert_true(len(weak) == 1, "仅 1 篇低于基线", len(weak))
    assert_true("LOW_CTR" in weak[0]["flags"], "低点击笔记命中 LOW_CTR", weak[0]["flags"])
    assert_true(payload["baseline"]["ctr"] > 0, "基线点击率计算正常")


def test_performance_missing_column():
    # v1.2 起宽容缺列：只有 title 缺失才返回 4；其余列缺失应仍能分析
    with tempfile.TemporaryDirectory() as tmp:
        no_title = Path(tmp) / "no_title.csv"
        no_title.write_text("date,likes\n2026-11-20,10\n", encoding="utf-8")
        result = run_perf(["--csv", str(no_title), "--json"])
        assert_true(result.returncode == 4, "缺标题列返回退出码 4", result.returncode)

        partial = Path(tmp) / "partial.csv"
        partial.write_text(
            "title,likes,collects,comments\nA,10,5,2\nB,20,8,3\nC,15,6,1\n",
            encoding="utf-8",
        )
        result2 = run_perf(["--csv", str(partial), "--json"])
        assert_true(result2.returncode == 0, "部分列 CSV 仍能分析", result2.stderr)
        payload = json.loads(result2.stdout)
        assert_true(payload["sample_size"] == 3, "部分列 CSV 读取 3 行", payload["sample_size"])
        assert_true("collect_rate" in payload["baseline"], "有收藏列时算收藏率基线")
        assert_true(
            "collect_rate" not in [f for n in payload["notes"] for f in n["flags"]],
            "缺 reads 列时不误判收藏率诊断",
        )


def test_performance_units():
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "units.csv"
        data.write_text(
            "title,date,impressions,reads,likes,collects,comments,new_followers\n"
            "A,2026-11-20,1.2万,800,50,30,10,5\n"
            "B,2026-11-21,9000,700,40,25,8,4\n",
            encoding="utf-8",
        )
        payload = json.loads(run_perf(["--csv", str(data), "--json"]).stdout)
        assert_true(
            payload["notes"][0]["impressions"] == 12000,
            "「1.2万」解析为 12000",
            payload["notes"][0]["impressions"],
        )


def main():
    print("Running creator tests...")
    for test in [
        test_good_note,
        test_bad_note,
        test_text_input,
        test_strict_mode,
        test_bom_and_zero_width,
        test_ordinal_exemption,
        test_empty_file,
        test_multi_file_json,
        test_dir_mode,
        test_niche_risk_fallback,
        test_body_subheading,
        test_contact_false_positive,
        test_legacy_plain_text,
        test_non_utf8_file,
        test_long_text_performance,
        test_version,
        test_missing_wordlist,
        test_performance_analysis,
        test_performance_missing_column,
        test_performance_units,
    ]:
        test()
    print(f"\nResult: {passed} passed, {failed} failed")
    if failures:
        print("Failed:", ", ".join(failures))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())