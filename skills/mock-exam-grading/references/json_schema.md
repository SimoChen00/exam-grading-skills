# 模考批改 PDF JSON 数据规范

`scripts/generate_mock_pdf.py` 会自动校验 `questions` 的得分合计与 `meta.earned`、`meta.possible` 一致，并校验 `pages` 数量与原卷总页数相等。

## 1. `meta`（试卷元数据）

| 字段 | 必填 | 说明 |
| :--- | :--- | :--- |
| `eyebrow` | 否 | 首页眉标，默认 `模考卷面批改报告`（可自定义为 `EDEXCEL IAL 模考卷面批改报告`、`CAIE A-Level 模考卷面批改报告` 等） |
| `student` | 是 | 学生姓名 |
| `subject` | 是 | 科目与单元代码（如 `Pure Mathematics P3（WMA13/01）`） |
| `short_title` | 是 | 逐页眉标题短称（如 `P3 2010 模考`） |
| `paper_source` | 是 | 试卷来源（如 `2020 年 10 月卷`） |
| `earned` / `possible` | 是 | 实得总分 / 卷面满分（须与 `questions` 合计一致） |
| `grade` | 否 | 对应等级字母（有匹配官方线时填写，如 `B`；无则留空 `""`） |
| `grade_label` | 否 | 首页等级卡片标题（默认 `对应等级`） |
| `grade_note` | 否 | 距上一档分差说明（如 `距 A 线（64）差 2 分`） |
| `boundaries_note` | 否 | 首页合计行右侧的等级线说明 |

## 2. `questions[]`、`strengths[]`、`weaknesses[]`、`plan[]`
- `questions[]`：每题含 `label`（如 `Q1`）、`topic`（核心考点）、`earned`、`possible`、`summary`（可含简单 `<b>` 标签）。题数 `>= 10` 时脚本自动启用紧凑模式防止首页溢出。
- `strengths[]` / `weaknesses[]` / `plan[]`：字符串数组，支持 `<b>重点</b>` 内联强调，建议各 2–4 条。

## 3. `pages[]`（逐页卷面批注）

每页对应原卷一张图片，顺序与原卷严格一致：

| 字段 | 说明 |
| :--- | :--- |
| `orig_page` | 原卷页码（整数） |
| `q_label` | 本页对应题号/标题（如 `Q3(a)(b)`、`封面 / 总分`） |
| `q_score` | 页眉右上角得分徽章文字（如 `5 / 7`、`满分 6 / 6`） |
| `q_status` | 徽章颜色：`ok`（绿）/ `part`（橙）/ `bad`（红）/ `info`（蓝） |
| `stamps[]` | 可选。原卷上的半透明得分章：`{ "x": 百分比, "y": 百分比, "text": "✓ 3/3", "status": "ok" }`；稳健模式下可留空 `[]` 或仅放右侧安全列（如 `x=76`） |
| `highlights[]` | 可选。原卷上的错处框选/圈选：`{ "x", "y", "w", "h", "kind": "box\|oval\|dashed\|underline", "status": "bad\|part\|info", "tag": "①" }`；**稳健模式或无法精准读格时请留空 `[]`** |
| `cards[]` | 右侧 `62mm` 批注卡片：`{ "title": "Q3(b) 扣分点 ①", "status": "part", "body": "支持 <b> 和 <br>" }`；稳健模式下在首行摘录学生出错原句/公式 |

> **对齐原则**：左侧扫描区按 `object-fit: contain` 显示原卷图片。需要画框时，请先用 `--prepare-pages` 生成带 `0–100%` 坐标网格的 `grid_pages/` 辅助读格，生成 PDF 后逐页查看渲染图；若微调一次仍存在明显偏位或遮挡，直接清空该页 `highlights` 回退为稳健模式。
