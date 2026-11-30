# 小红书每日爆款笔记 Skill

把零散 Brief 稳定转成符合爆款结构与平台规范的笔记初稿，并在发布前拦掉字数、标签、敏感词、结构、排版方面的硬伤。

> 本项目是 Skill，不是爆款生成器。它提供选题方法、写作规则、合规检查和数据复盘流程，不承诺流量结果。

## 能做什么

- **每日选题**：按人群 × 场景 × 情绪矩阵产出 5 个可选角度
- **笔记生产**：标题 ×3、正文、标签、封面大字、配图脚本、置顶评论
- **对标拆解**：按标题 / 开头 / 结构 / CTA 四层拆解后迁移结构，不照搬原文
- **发布前体检**：确定性校验字数、标签、极限词、风险宣称、导流痕迹、排版
- **数据复盘**：CSV 导入后计算基线，给出低于基线的归因与下一步动作

## 不做什么

- 不提供实时热榜、平台爆款数据库、竞品抓取
- 不生成封面图或配图，只输出文案与配图脚本
- 不提供刷量、养号、规避审核、站外导流的操作方法
- 不编造真实实体、资质编号、成分含量、价格、地址、用户评价

## 安装

将仓库目录整体放入宿主的 skills 目录即可：

```bash
cp -r xiaohongshu-viral-notes ~/.codeartsdoer/skills/
```

或使用 skill-authoring 的安装脚本：

```bash
python "$SKILL_AUTHORING/scripts/install_skill.py" \
  --skill-zip ./xiaohongshu-viral-notes.zip \
  --target ~/.codeartsdoer/skills
```

## 快速开始

校验一篇笔记：

```bash
python scripts/check_note.py --file notes/2026-11-26/demo.md --niche 职场
```

批量校验当天所有笔记：

```bash
python scripts/check_note.py --dir notes/2026-11-26 --niche 职场 --json
```

复盘一周数据：

```bash
python scripts/analyze_performance.py --csv notes/week.csv
```

## 笔记格式

校验脚本按固定二级标题解析，格式见 `assets/note-template.md`：

```markdown
# 主标题

## 标题备选
## 正文
## 标签
## 封面
## 配图脚本
## 置顶评论
```

缺失字段会按结构问题报出。字段契约见 `references/output-contract.md`。

## 目录结构

```text
xiaohongshu-viral-notes/
├── SKILL.md                          # 工作流与资源导航
├── references/
│   ├── copywriting-playbook.md       # 标题、钩子、骨架、标签、封面、评论区
│   ├── platform-rules.md             # 限流红线、垂类资质、排版发布
│   ├── iteration-playbook.md         # 指标、归因树、A/B 规则
│   └── output-contract.md            # 目录、字段、JSON 契约
├── scripts/
│   ├── check_note.py                 # 笔记确定性校验
│   ├── analyze_performance.py        # 数据复盘
│   └── ci_check.sh                   # CI 入口
├── assets/
│   ├── brief-template.md
│   ├── note-template.md
│   └── wordlists/                    # 极限词与风险宣称词库
├── evals/                            # 自动化测试（TEST DATA ONLY）
├── CHANGELOG.md
└── LICENSE
```

## 校验项

| 检查 | 规则 |
|------|------|
| 标题 | ≤20 字；BOM 与零宽字符不计入 |
| 正文 | ≤1000 字，单段 ≤4 行 |
| 标签 | 5–10 个 |
| 极限词 | 命中 `absolute-terms.txt` 报 HIGH，序数用法自动豁免 |
| 风险宣称 | 按 `--niche` 匹配垂类词条；未指定时只判定通用词 |
| 导流 | 微信、二维码、手机号等报 HIGH |
| 结构 | 标题/正文/标签/封面/配图脚本完整性 |

退出码：`0` 无 HIGH，`1` 有 HIGH，`2` 参数错误，`3` strict 模式下有 MEDIUM。

## 开发与测试

```bash
python3 -m py_compile scripts/check_note.py scripts/analyze_performance.py
python3 evals/run_tests.py
bash scripts/ci_check.sh
```

`evals/cases/` 中的样本均标记 `TEST DATA ONLY`，只用于验证脚本行为，不进入生产内容路径。

词库是静态提示库，标准以平台官方规则和监管要求为准：

- 新增监管案例或平台公告后补充词条
- 每季度复核一次，删除失效或高误伤词条
- 命中只代表需要人工复核，不代表一定违规

## 许可证

MIT，见 [LICENSE](LICENSE)。