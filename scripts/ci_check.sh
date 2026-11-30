#!/usr/bin/env bash
# 仓库 CI 入口：语法检查 + 全量测试
# 用法: bash scripts/ci_check.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "== syntax check =="
python3 -m py_compile "$ROOT/scripts/check_note.py" "$ROOT/scripts/analyze_performance.py"

echo "== creator tests =="
python3 "$ROOT/evals/run_tests.py"

echo "== versions =="
python3 "$ROOT/scripts/check_note.py" --version
python3 "$ROOT/scripts/analyze_performance.py" --version