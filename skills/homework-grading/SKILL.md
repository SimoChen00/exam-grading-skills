---
name: homework-grading
description: >-
  Use this skill when the user uploads student homework photos or scanned PDFs
  for grading, asks to mark exercises or past-paper homework, or wants an
  annotated homework grading PDF with a cover feedback summary (completion rate,
  accuracy rate, strengths, and revision priorities). Do not use for full timed
  mock exams that require both an annotated PDF and an Excel mock feedback sheet
  (use mock-exam-grading instead).
---

# 作业批改（Homework Grading）

本 Skill 用于将学生提交的作业照片或扫描 PDF 处理为一份包含**「第 1 页作业反馈 + 后续逐页原卷批注」**的标准化 PDF。

## 配套资源

- 生成与备图脚本：[scripts/generate_homework_pdf.py](./scripts/generate_homework_pdf.py)（依赖 Python 3.9+、`reportlab`、`Pillow`）
- 数据示例：[examples/homework_sample.json](./examples/homework_sample.json)
- 字段与坐标说明：[references/json_schema.md](./references/json_schema.md)

## 前置防踩坑规则（必读）

- **学生作业默认是拍照或扫描手写件，直接走视觉读图路线**：
  - **禁止**尝试用 `PyPDF2` / `pdfplumber` 提取文本层，也**禁止**安装 `tesseract` / `pyocr` 做传统 OCR；
  - 可直接调用内置脚本的 `--prepare-pages` 一键拆页并生成 `0–100%` 坐标标尺图供视觉模型读图和读格。
- **双档定位策略（适配不同视觉能力的模型）**：
  - **精批模式**（旗舰视觉模型，或对照 `grid_pages/` 标尺图可准确读格）：在原卷空白处打得分章 `stamp`，并用 `corrections` 画红线下划线与简短提示，较长解析放右侧旁栏 `comment`。
  - **稳健模式**（普通/轻量视觉模型，或「看图模型 + 纯文本推理模型」双模型接力时**默认采用**）：
    - **禁止硬猜 `corrections` 红线与文字坐标**（省略 `corrections`）；
    - `stamp` 可选省略或统一放在右侧空白安全列，依靠页面右上角本页总分徽章 + 右侧「逐问批注」旁栏卡片呈现批改意见；
    - 在右侧 `comment` 首行**直接摘录学生出错步骤/公式原句**，再写错因与订正方法，彻底杜绝遮挡与漂移。

## 执行流程

### 第 1 步：确认评分口径与题目来源
- **仅以可辨认卷面作答为准**：面向学生的批改件和反馈直接写得分、扣分点及订正建议；**省略**缺页说明、补交续页提示和“作答待复核”类内部标注。
- 如有配套评分标准（Mark Scheme），先核对各小问满分、方法分（M 分）与答案分（A 分）要求；若本次作业为**完整真题卷或具备匹配官方等级线的整套卷**，同时核对该考季官方等级线，准备在首页反馈中通过 `grade_note` 标注对应等级及距上一档分差。

### 第 2 步：预处理原卷并生成坐标标尺图
在临时目录（如 `tmp/hw_work/`）中准备按正确页序排列的页面：
- **扫描 PDF**：直接运行内置备图命令，一键拆出干净页面与 `0–100%` 坐标标尺图：
  ```bash
  python <skill_dir>/scripts/generate_homework_pdf.py --pdf 原卷.pdf --prepare-pages tmp/hw_work
  ```
- **手机拍照原件**：
  1. 按卷面页码或题号排好原卷顺序；
  2. 逐页校正方向、倾斜与透视，裁去桌面等无关背景，转为清晰的灰度黑白（若纯二值化会损失浅色铅笔笔迹，必须保留灰度黑白）；
  3. 需要精准定位坐标时，对整理好的图片目录运行 `--images-dir <预处理目录> --prepare-pages tmp/hw_work` 生成带坐标尺的 `grid_pages/` 参考图（最终合成 PDF 时必须传入干净的 `pages/`）。

### 第 3 步：逐问批改与数据录入
1. 查看每一页图片（精批模式对照 `grid_pages/` 读坐标），逐题逐小问判定 `score`、`max`、`attempted`（布尔值）。
2. 参考 [examples/homework_sample.json](./examples/homework_sample.json) 和 [references/json_schema.md](./references/json_schema.md) 编写 UTF-8 批改数据 JSON：
   - 坐标以裁边后的整张原卷图为基准：左上角 `(0, 0)`，右下角 `(100, 100)`。
   - **精批模式**：填写 `stamp`（放在小问旁空白处，不遮挡题干与手写）及可选 `corrections`；**稳健模式**：省略 `corrections`（及可选省略 `stamp`），把出错原句、错因和订正清晰写进右侧旁栏 `comment`。
   - 首页汇总口径固定：
     - **完成率** = 已作答小问数 / 应作答小问总数；
     - **正确率** = 已作答小问得分之和 / 已作答小问满分之和（含步骤分）；
     - 完整真题卷可在 `grade_note` 填入对应等级与等级线说明。
   - 首页 `strengths` 写具体卷面亮点，`priorities` 按优先级列出 2–4 条可执行的订正与复练建议。

### 第 4 步：生成批改 PDF
运行内置脚本生成 PDF（注意 `--images-dir` 必须指向**干净原卷页**，不能传带网格的 `grid_pages/`）：

```bash
python <skill_dir>/scripts/generate_homework_pdf.py \
  --data tmp/homework_data.json \
  --images-dir tmp/hw_work/pages \
  --out <输出路径>/<学生姓名>_<作业名称>_批改.pdf
```

> **提示**：Windows 默认读取系统字体目录（`msyh.ttc`、`msyhbd.ttc`、`arial.ttf`、`seguisym.ttf`）；非 Windows 环境可通过 `--fonts-dir` 指定包含这四个字体文件的目录。

### 第 5 步：交付前视觉核验与“歪标即删”兜底（必须执行）
1. 将生成的 PDF 逐页渲染为图片并目视核对：
   - 第 1 页反馈（完成率、正确率、得分、分项表、等级说明、做得好的地方、优先订正）排版完整无溢出；
   - 原卷页序与学生提交一致，原题、图表与手写笔迹清晰；
   - 所有得分章、红线与简短订正不遮挡原题或手写，旁栏卡片无裁切。
2. **歪标即删兜底**：若红线或得分章偏移/盖字且微调一次仍无法精准对齐，直接移除该页 `corrections`（或 `stamp`）回退为稳健模式，改在右侧 `comment` 中摘录出错步骤原句定位，绝不带遮挡或歪线交付。

### 第 6 步：交付成品
- 将最终批改 PDF 保存至用户指定路径（若未指定，保存到当前输出目录）。
- 临时拆页图、标尺图、中间 JSON 与渲染核验截图保留在临时目录（如 `tmp/`），不混入最终交付目录。
