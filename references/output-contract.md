# 输出契约

> 保证模型输出可被 `scripts/check_note.py` 稳定解析，也方便用户直接复制发布。

## 一、目录结构

```text
notes/<YYYY-MM-DD>/
├── <slug>.md
├── check-report.json
└── publish-checklist.md
```

- `slug`：`<垂类>-<主题关键词>` 的小写英文或拼音，不含空格。
- 一次生成多篇时，同日目录下并列多个 `<slug>.md`，共用一份 `publish-checklist.md`。

## 二、笔记 Markdown 字段

必须使用以下二级标题，顺序固定。脚本按标题切段解析。

```markdown
# <主标题，≤20 字>

## 标题备选
1. <备选标题，≤20 字>
2. <备选标题，≤20 字>

## 正文
<开头 2 行钩子>

<正文段落>

<结尾 CTA>

## 标签
#品类词1 #品类词2 #场景词1 #场景词2 #长尾词1 #长尾词2

## 封面
大字：<≤12 字>
构图：<画面描述>
配色：<主色 + 点缀色>

## 配图脚本
1. <第 1 张图内容>
2. <第 2 张图内容>
3. <第 3 张图内容>

## 置顶评论
<补充信息或提问>
```

字段要求：

| 字段 | 必填 | 约束 |
|------|------|------|
| 主标题 | 是 | ≤20 字，不与封面大字重复 |
| 标题备选 | 是 | 2–3 条，公式各不相同 |
| 正文 | 是 | ≤1000 字，单段 ≤4 行 |
| 标签 | 是 | 5–10 个，以 `#` 开头 |
| 封面 | 是 | 大字 ≤12 字 |
| 配图脚本 | 是 | 3–9 条，可执行 |
| 置顶评论 | 否 | 有则必须与正文不重复 |

## 三、校验报告 JSON

`check_note.py --json` 输出结构：

```json
{
  "file": "notes/2026-11-26/zhichang-jiaban.md",
  "niche": "职场",
  "status": "WARNING",
  "score": 84,
  "metrics": {
    "title_chars": 18,
    "body_chars": 720,
    "body_lines": 32,
    "max_paragraph_lines": 3,
    "tag_count": 7,
    "emoji_count": 4,
    "has_hook": true,
    "has_cta": true
  },
  "findings": [
    {
      "level": "MEDIUM",
      "code": "TAG_COUNT_LOW",
      "message": "标签数量 3，建议 5-10 个",
      "evidence": "#职场 #加班 #效率"
    }
  ]
}
```

字段说明：

- `status`：`PASS`（无 HIGH/MEDIUM）、`WARNING`（有 MEDIUM）、`FAIL`（有 HIGH）。
- `score`：100 分起扣，HIGH −20，MEDIUM −10，LOW −3，最低 0。
- `findings[].level`：`HIGH` / `MEDIUM` / `LOW` / `INFO`。

## 四、发布清单

```markdown
# 发布清单 <YYYY-MM-DD>

- [ ] 标题已选：<标题>
- [ ] 封面已按脚本制作，大字 ≤12 字
- [ ] 图片比例 3:4，首图缩略图可读
- [ ] 标签 5–10 个，已逐条核对相关性
- [ ] 评论区置顶话术已准备
- [ ] 无联系方式、二维码、站外导流
- [ ] 无绝对化用语与未证实功效
- [ ] 计划发布时间：<时段>
- [ ] 发布后 2 小时内回复评论
```

## 五、命名与版本

- 改稿不覆盖原文件，新增 `-v2`、`-v3` 后缀。
- 校验报告与对应笔记同名，放在同日目录下。
- 交付时说明本次使用的默认假设，避免用户误以为是确定事实。

## 六、复盘报告 JSON

`analyze_performance.py --json` 输出结构：

```json
{
  "sample_size": 6,
  "sample_sufficient": true,
  "baseline": {
    "ctr": 0.08,
    "engagement_rate": 0.1202,
    "collect_rate": 0.0412,
    "follow_rate": 0.0065,
    "impressions": 10500
  },
  "notes": [
    {
      "title": "年会穿搭",
      "date": "2026-11-23",
      "impressions": 5000,
      "reads": 150,
      "ctr": 0.03,
      "engagement_rate": 0.1133,
      "collect_rate": 0.0333,
      "follow_rate": 0.0067,
      "comment_rate": 0.0133,
      "interactions": 17,
      "flags": ["LOW_EXPOSURE", "LOW_CTR"],
      "suggestions": ["……"]
    }
  ],
  "weakest": [],
  "strongest": []
}
```

字段说明：

- `sample_sufficient`：样本少于 5 篇时为 `false`，结论仅供参考。
- `flags`：`LOW_EXPOSURE` / `LOW_CTR` / `LOW_ENGAGEMENT` / `LOW_FOLLOW`，低于基线 70% 时触发。
- `baseline`：各指标的样本中位数，比均值更抗极端值。
- 数值列支持 `1.2万`、`9000`、`8%` 等写法。