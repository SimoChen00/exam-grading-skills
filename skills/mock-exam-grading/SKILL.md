---
name: mock-exam-grading
description: >-
  Use this skill when grading a student's mock exam paper or full past paper
  assessment that requires dual deliverables: (1) a marked exam PDF with an
  executive diagnostic cover page, page-by-page score annotations, and
  color-coded side feedback cards, plus (2) a formatted Excel mock exam
  feedback spreadsheet. Do not use for routine homework photo sets that only
  need a single homework grading PDF (use homework-grading instead).
---

# 模考批改与反馈（Mock Exam Grading & Feedback）

本 Skill 用于将学生提交的模考原卷（扫描 PDF 或整理后的卷面图片）同步交付为两份成品：
1. **带卷面批注的 PDF**（首页考试诊断总结 + 逐页原卷批注、四色得分章/错处框选与右侧卡片栏）；
2. **Excel 模考反馈表**（基本信息、逐题得分与错题改进建议、总体评价、备考建议）。

## 配套资源

- PDF 生成与备图脚本：[scripts/generate_mock_pdf.py](./scripts/generate_mock_pdf.py)（仅用 Python 标准库 + 本机 Chrome/Edge Headless；若装有 Pillow 可极速输出 PNG 坐标标尺图）
- PDF 示例数据：[examples/mock_exam_sample.json](./examples/mock_exam_sample.json)
- PDF 字段与坐标说明：[references/json_schema.md](./references/json_schema.md)
- Excel 反馈模板：[resources/feedback_template.xlsx](./resources/feedback_template.xlsx)（依赖 `openpyxl`）
- Excel 模板改写规范：[references/excel_template_guide.md](./references/excel_template_guide.md)

## 前置防踩坑规则（必读）

- **学生模考卷默认是纯扫描图 / 手写拍照，直接走视觉读图路线**：
  - **禁止**尝试安装或调用 `PyPDF2`、`pdfplumber`、`pypdf` 提取文本层；
  - **禁止**尝试安装 `tesseract`、`pyocr` 等传统 OCR 工具识别手写数学公式；
  - **第一步直接调用内置脚本的 `--prepare-pages`** 无损拆页并生成 `0–100%` 坐标标尺图，再直接交给视觉模型逐页读题、看手写步骤与判分。
- **双档定位策略（避免弱空间定位模型画歪框）**：
  - **精批模式**（旗舰视觉模型直接看图，且视觉模型可直接对照 `grid_pages/` 坐标标尺图读准格子）：原卷打得分章 `stamps` + 精准 `highlights` 错处框选（带 `①②` 编号）+ 右侧卡片栏。
  - **稳健模式**（普通/轻量视觉模型，或「看图模型读图 + 纯文本推理模型写 JSON」双模型接力时**默认采用**）：
    - **禁止硬猜细粒度 `highlights` 坐标**（直接留空 `[]`，彻底杜绝漂浮红框和遮挡手写）；
    - 得分统一通过页眉 `q_score` 徽章展示，或仅在原卷右侧空白安全列（如 `x=76`）放简短得分章；
    - 在右侧卡片首行**直接摘录学生原卷出错步骤/公式原句**（例如：`出错处："∫cos2x dx = sin2x"` → 漏乘 `1/2` → 给出订正），学生同样可一秒精准定位错处。

## 执行流程

### 第 1 步：一键无损拆页并生成坐标标尺图
在临时目录执行内置备图命令（零额外拆页依赖，自动输出干净原卷与带 `0–100%` 刻度尺的参考图）：

```bash
python <skill_dir>/scripts/generate_mock_pdf.py \
  --pdf 原卷.pdf \
  --prepare-pages tmp/mock_work
```

- 若原卷为需要转正/去水印/裁边的拍照原件，先预处理后放入图片目录，用 `--images-dir <图片目录>` 替代 `--pdf`。
- 执行后会产出两套图：
  - `tmp/mock_work/pages/`：**干净原卷页**（最终合成 PDF 时必须传这个目录，绝不把带网格的图塞进成品！）；
  - `tmp/mock_work/grid_pages/`：**带 0–100% 红蓝网格刻度尺的参考图**（每 10% 主线 + 每 5% 细线 + 四边刻度），直接交给视觉模型边看手写边读坐标格。

### 第 2 步：逐页读图评分与等级线核对
- **按可辨认卷面作答评分**：面向学生的批改 PDF 与 Excel 表格直接写得分、扣分点及订正建议；**省略**缺页、补交续页和“作答待复核”说明，避免出现“按卷面批注合计”“按逐题批注”等内部表述。
- 对照配套官方评分标准（Mark Scheme），核对每道大题及各小问分值。
- **等级线口径**：仅在存在与试卷匹配的官方等级线时填写等级（如 `66/75（A）`），并注明距上一档差几分；无法确认时留空或标明暂无匹配等级线。

### 第 3 步：生成带卷面批注的 PDF
1. 参考 [examples/mock_exam_sample.json](./examples/mock_exam_sample.json) 和 [references/json_schema.md](./references/json_schema.md) 编写批改数据 JSON：
   - 保持原卷页序不变，左侧原卷区为 `158mm × 222mm`，右侧批注卡片栏为 `62mm`。
   - **四色语义编码**：
     - `ok`（绿 `✓`）：满分题 / 满分小问
     - `part`（橙 `△`）：部分得分
     - `bad`（红 `✗`）：0 分或核心失误
     - `info`（蓝）：订正步骤 / 衔接提示 / 图例
   - 按上方**双档定位策略**填写 `stamps` 与 `highlights`：使用**精批模式**时对照 `grid_pages/` 读格填入精确百分比坐标；使用**稳健模式**时将 `highlights` 设为 `[]`，并在右侧 `cards` 中摘录原卷出错关键步骤。
2. 运行脚本生成 PDF（内置自动核分与页数校验；注意 `--images-dir` 必须指向干净的 `tmp/mock_work/pages`）：

```bash
python <skill_dir>/scripts/generate_mock_pdf.py \
  --images-dir tmp/mock_work/pages \
  --data tmp/mock_data.json \
  --out <输出路径>/<学生姓名>_<单元>_<考季>_卷面批改.pdf
```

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

### 第 5 步：交付前双核验与“歪框即删”兜底（必须执行）
1. **分数一致性核对**：复核逐题得分合计、满分合计、Excel 表头模考成绩、总体评价分值以及 PDF 首页和封面得分完全一致。
2. **PDF 逐页目视检查**：将 PDF 逐页渲染为截图并检查：
   - 首页 KPI、逐题表、优缺点双栏与复练建议排版均衡，页脚无裁切；
   - 每一页原卷页序正确，印章与错处框选准确对齐，不遮挡原题或手写；
   - **歪框即删兜底**：若发现某页 `highlights` 红框明显漂浮或盖住手写步骤，且微调 1 次后仍无法精准套准，**直接删除该歪框并回退为稳健模式**（在右侧卡片首行引用该出错步骤原句），绝不带歪框交付。
   - 右侧卡片内容完整可读，未溢出底部。
3. **Excel 结构与显示检查**：确认 `openpyxl` 保存后的工作簿无损坏警告、合并单元格无错位、行高充足无截断。

### 第 6 步：交付成品
- 将最终的带批注 PDF 与 Excel 模考反馈表保存到用户指定路径（若未指定，保存到当前输出目录）。
- 临时 HTML、拆页图、标尺图与渲染核验截图保留在临时目录（如 `tmp/`），不混入最终交付目录。
