---
name: xiaohongshu-viral-notes
description: |
  为小红书账号生产符合爆款结构与平台规范的笔记初稿，并做确定性合规校验与发布后数据复盘。
  适用：每日选题、单篇精修、对标爆款拆解、旧稿限流体检、笔记数据复盘。
  不提供实时热榜或平台爆款数据库，热点与对标素材由用户提供。
  触发词：小红书爆款、每日选题、小红书笔记、爆款文案、种草文案、对标拆解、小红书限流、笔记复盘。
allowed-tools: Read Write Bash(python:*)
version: 1.2.0
---

# 小红书每日爆款笔记

> 把零散 Brief 转成可点击、可读完、可互动的笔记，发布前拦掉格式与合规硬伤。

## 原则

1. 只承诺结构、信息密度、合规，不承诺流量。
2. 不伪造热点与数据，素材来自用户，缺失则降级说明。
3. 标题、封面、钩子、骨架、标签、CTA 六件套齐全。
4. 确定性检查交给脚本，创作交给模型。

## 工作流

**1 Brief**：读 `assets/brief-template.md`，必填垂类、人群、价值、人设、目标；缺失最多问 5 项，其余按默认值并标注。

**2 选题**：按「人群 × 场景 × 情绪」出 5 个角度。对标笔记按标题/开头/结构/CTA 拆解后迁移结构，禁止照搬。

**3 生产**：按 `assets/note-template.md` 输出标题 ×3、正文 ≤1000 字、标签 5–10 个、封面大字 ≤12 字、配图脚本、置顶评论。方法见 `references/copywriting-playbook.md`，红线见 `references/platform-rules.md`。

**4 校验**：

```bash
SK=/root/.dsh/skills/xiaohongshu-viral-notes   # 本机安装路径；换机器时改成实际路径
python3 "$SK/scripts/check_note.py" --file <note.md> --niche <垂类> --json
python3 "$SK/scripts/check_note.py" --dir <目录> --niche <垂类>
```

退出码 1 = 有 HIGH，修复后重跑，最多 2 轮。字数与标签可自动调整；资质、成分、价格、地址、评价不得编造。

> 本机 DSH 未注入 `$SKILL_ROOT`，所以上面用明确的 `SK` 变量指向安装目录。脚本本身不需要任何环境变量——只有在别处安装时才改这一行。

**5 交付**：结构见 `references/output-contract.md`，输出 `<slug>.md` + `check-report.json` + `publish-checklist.md`。

**6 复盘**（有数据才做）：

```bash
python3 "$SK/scripts/analyze_performance.py" --csv <data.csv> --json
```

CSV 需 8 列（标题/日期/曝光/阅读/点赞/收藏/评论/涨粉），列名支持常见变体（浏览量→阅读、新增粉丝→涨粉等），带"万/w/千/k"单位自动换算。按 `references/iteration-playbook.md` 归因；无数据不出结论。

## 资源

| 资源 | 路径 |
|------|------|
| 爆款方法 | `references/copywriting-playbook.md` |
| 平台规则 | `references/platform-rules.md` |
| 数据复盘 | `references/iteration-playbook.md` |
| 输出契约 | `references/output-contract.md` |
| Brief 模板 | `assets/brief-template.md` |
| 笔记模板 | `assets/note-template.md` |
| 笔记校验 | `scripts/check_note.py` |
| 复盘脚本 | `scripts/analyze_performance.py` |
| 词库 | `assets/wordlists/` |

## 边界

- 无实时热榜、爆款库、竞品抓取；热点由用户提供。
- 不生成封面图与配图，只出文案与配图脚本。
- 不提供刷量、养号、规避审核、站外导流方法。
- 不编造实体、资质、成分、价格、地址、用户评价。
- 医疗、金融、教育高风险宣称改为合规表达并提示资质。
- 脚本路径用上面的 `SK` 变量，不依赖 `$SKILL_ROOT`。

## 与其它写作技能串用（本机链路）

本机已装 `one-person-viral-writing-engine`（爆款写作）与 `fupan-publish`（排版发布），可串成一条链：

1. 用爆款引擎做选题拆解与骨架；
2. 用本技能按骨架产出笔记六件套并跑 `check_note.py` 体检（HIGH 必须清零）；
3. 文案定稿后，若要发公众号/头条长文，用 `fupan-publish` 排版导出；纯小红书笔记直接复制即可（本技能**不自动发布**）。

三步各自独立，需要哪步用哪步，不必每次都跑全套。