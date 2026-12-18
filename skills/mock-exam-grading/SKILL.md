---
name: mock-exam-grading
description: >-
  Use this skill when grading a student's mock exam paper or full past paper
  assessment that requires dual deliverables: (1) a marked exam PDF with an
  executive diagnostic cover page, page-by-page score stamps, error highlight
  boxes/ovals, and color-coded side annotation cards, plus (2) a formatted
  Excel mock exam feedback spreadsheet. Do not use for routine homework photo
  sets that only need a single homework grading PDF (use homework-grading
  instead).
---

# 模考批改与反馈（Mock Exam Grading & Feedback）

本 Skill 用于将学生提交的模考原卷（扫描 PDF 或整理后的卷面图片）同步交付为两份成品：
1. **带卷面批注的 PDF**（首页考试诊断总结 + 逐页原卷批注、四色得分章、错处框选/圈选、右侧卡片栏）；
2. **Excel 模考反馈表**（基本信息、逐题得分与错题改进建议、总体评价、备考建议）。

## 配套资源

- PDF 生成脚本：[scripts/generate_mock_pdf.py](./scripts/generate_mock_pdf.py)（仅用 Python 标准库 + 本机 Chrome/Edge Headless）
- PDF 示例数据：[examples/mock_exam_sample.json](./examples/mock_exam_sample.json)
- PDF 字段与坐标说明：[references/json_schema.md](./references/json_schema.md)
- Excel 反馈模板：[resources/feedback_template.xlsx](./resources/feedback_template.xlsx)（依赖 `openpyxl`）
- Excel 模板改写规范：[references/excel_template_guide.md](./references/excel_template_guide.md)

## 执行流程

### 第 1 步：确认评分口径与等级线
- **按可辨认卷面作答评分**：面向学生的批改 PDF 与 Excel 表格直接写得分、扣分点及订正建议；**省略**缺页、补交续页和“作答待复核”说明，避免出现“按卷面批注合计”“按逐题批注”等内部表述。
- 核对配套官方评分标准（Mark Scheme），确定每道大题及各小问分值。
- **等级线口径**：仅在存在与试卷匹配的官方等级线时填写等级（如 `66/75（A）`），并注明距上一档差几分；无法确认时留空或标明待确认。

### 第 2 步：准备原卷页面
- **直接输入扫描 PDF**：`generate_mock_pdf.py` 会优先无损提取扫描 PDF 中的 JPEG 流（未找到时回退调用 `pdftoppm`）。
- **需去水印、转正或拍照原件**：先将原卷逐页转正、裁边、去水印后放入临时图片目录（如 `tmp/mock_pages/`），调用脚本时传 `--images-dir` 替代 `--pdf`。

### 第 3 步：生成带卷面批注的 PDF
1. 参考 [examples/mock_exam_sample.json](./examples/mock_exam_sample.json) 和 [references/json_schema.md](./references/json_schema.md) 编写批改数据 JSON：
   - 保持原卷页序不变，左侧原卷区为 `158mm × 222mm`，右侧批注卡片栏为 `62mm`。
   - **四色语义编码**：
     - `ok`（绿 `✓`）：满分题 / 满分小问
     - `part`（橙 `△`）：部分得分
     - `bad`（红 `✗`）：0 分或核心失误
     - `info`（蓝）：订正步骤 / 衔接提示 / 图例
   - 使用百分比坐标放置 `stamps`（半透明得分章）与 `highlights`（支持 `box` / `oval` / `dashed` / `underline` 及与右侧卡片对应的 `①②` 编号徽章 `tag`），确保**不遮挡原题与手写作答**。
2. 运行脚本生成 PDF（内置自动核分与页数校验）：

```bash
python <skill_dir>/scripts/generate_mock_pdf.py \
  --pdf 原卷.pdf \
  --data tmp/mock_data.json \
  --out <输出路径>/<学生姓名>_<单元>_<考季>_卷面批改.pdf
```

- 若原卷为图片目录，用 `--images-dir tmp/mock_pages` 替代 `--pdf`。
- 若运行在受限沙箱中无法直接拉起 Chrome/Edge，可分两步执行：
  1. 沙箱内先加 `--html-only --html-out tmp/mock.html` 生成 HTML；
  2. 沙箱外执行 `python <skill_dir>/scripts/generate_mock_pdf.py --export-html tmp/mock.html --out <输出PDF路径>`（脚本自动走纯 ASCII 临时目录，避免中文路径导致 Headless 浏览器导出失败）。

### 第 4 步：生成 Excel 模考反馈表
基于 [resources/feedback_template.xlsx](./resources/feedback_template.xlsx) 使用 `openpyxl` 另存并修改（保留原模板不动），严格遵循 [references/excel_template_guide.md](./references/excel_template_guide.md)：
- **基本信息**：准确填写科目与考试时间、学生姓名、模考成绩（有匹配等级线时写作 `得分/满分（等级）`）。
- **逐题反馈**：按实际题数调整题目行并同步调整合并单元格范围；**满分题的「错题知识点/改进建议」留空**；高分扣分题仅写具体失分小问、对应知识点与改进方法。
- **总体评价**：写清总分与等级、**做得好的地方**和**需要改进的地方**（均须有卷面依据）。
- **备考建议**：按优先级给出具体练习方向，可结合考纲、历年真题和限时训练扩展到整卷以外（中文为主，可保留常用英文数学术语）。
- **版面防截断**：适度加宽列宽（尤其「错题知识点/改进建议」「总体评价」「备考建议」），开启自动换行并按实际内容计算行高，防止文字断行过碎或被裁切。

### 第 5 步：交付前双核验（必须执行）
1. **分数一致性核对**：复核逐题得分合计、满分合计、Excel 表头模考成绩、总体评价分值以及 PDF 首页和封面得分完全一致。
2. **PDF 逐页目视检查**：将 PDF 逐页渲染为截图并检查：
   - 首页 KPI、逐题表、优缺点双栏与复练建议排版均衡，页脚无裁切；
   - 每一页原卷页序正确，印章与错处框选准确对齐，不遮挡原题或手写；
   - 右侧卡片内容完整可读，未溢出底部。
3. **Excel 结构与显示检查**：确认 `openpyxl` 保存后的工作簿无损坏警告、合并单元格无错位、行高充足无截断。

### 第 6 步：交付成品
- 将最终的带批注 PDF 与 Excel 模考反馈表保存到用户指定路径（若未指定，保存到当前输出目录）。
- 临时 HTML、拆页图与渲染核验截图保留在临时目录（如 `tmp/`），不混入最终交付目录。
