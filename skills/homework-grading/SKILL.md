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

- 生成脚本：[scripts/generate_homework_pdf.py](./scripts/generate_homework_pdf.py)（依赖 Python 3.10+、`reportlab`、`Pillow`）
- 数据示例：[examples/homework_sample.json](./examples/homework_sample.json)
- 字段与坐标说明：[references/json_schema.md](./references/json_schema.md)

## 执行流程

### 第 1 步：确认评分口径与题目来源
- **仅以可辨认卷面作答为准**：面向学生的批改件和反馈直接写得分、扣分点及订正建议；**省略**缺页说明、补交续页提示和“作答待复核”类内部标注。
- 如有配套评分标准（Mark Scheme），先核对各小问满分、方法分（M 分）与答案分（A 分）要求；若本次作业为**完整真题卷或具备匹配官方等级线的整套卷**，同时核对该考季官方等级线，准备在首页反馈中标注对应等级及距上一档分差。

### 第 2 步：预处理原卷照片 / 扫描 PDF
在临时目录（如工作区 `tmp/homework_pages/`）中准备按正确页序排列的图片：
- **扫描 PDF**：可用 `pdftoppm -r 180 -png 原卷.pdf tmp/homework_pages/page` 逐页导出为 PNG。
- **手机拍照原件**：
  1. 按卷面页码或题号排好原卷顺序；
  2. 逐页校正方向、倾斜与透视，裁去桌面等无关背景；
  3. 转为黑白灰度并适度增强对比度，确保题干、图表、页码和浅色铅笔手写均清晰可读（若纯二值化会损失笔迹，必须保留灰度黑白）。

### 第 3 步：逐问批改与坐标测量
1. 查看每一页预处理后的图片，逐题逐小问判定 `score`、`max`、`attempted`（布尔值）。
2. 参考 [examples/homework_sample.json](./examples/homework_sample.json) 和 [references/json_schema.md](./references/json_schema.md) 编写 UTF-8 批改数据 JSON：
   - 坐标以裁边后的整张原卷图为基准：左上角 `(0, 0)`，右下角 `(100, 100)`。
   - `stamp: [x, y]` 放在小问旁空白处，不遮挡题干与手写步骤。
   - `corrections` 用 `underline` 标出关键失分处，并用简短的 `text` 写明错因或订正动作；较长解析放在同页右侧旁栏 `comment`。
   - 首页汇总口径固定：
     - **完成率** = 已作答小问数 / 应作答小问总数；
     - **正确率** = 已作答小问得分之和 / 已作答小问满分之和（含步骤分）；
     - 完整真题卷可在 `grade_note` 填入对应等级与等级线说明。
   - 首页 `strengths` 写具体卷面亮点，`priorities` 按优先级列出 2–4 条可执行的订正与复练建议。

### 第 4 步：生成批改 PDF
运行内置脚本生成 PDF（自动优先使用当前环境可用的 Python）：

```bash
python <skill_dir>/scripts/generate_homework_pdf.py \
  --data tmp/homework_data.json \
  --images-dir tmp/homework_pages \
  --out <输出路径>/<学生姓名>_<作业名称>_批改.pdf
```

> **提示**：Windows 默认读取系统字体目录（`msyh.ttc`、`msyhbd.ttc`、`arial.ttf`、`seguisym.ttf`）；非 Windows 环境可通过 `--fonts-dir` 指定包含中文字体与符号字体的目录。

### 第 5 步：交付前视觉核验（必须执行）
1. 将生成的 PDF 逐页渲染为图片并目视核对：
   - 第 1 页反馈（完成率、正确率、得分、分项表、等级说明、做得好的地方、优先订正）排版完整无溢出；
   - 原卷页序与学生提交一致，原题、图表与手写笔迹清晰；
   - 所有得分章、红线与简短订正不遮挡原题或手写，旁栏卡片无裁切。
2. 若存在遮挡或溢出，调整 JSON 坐标或精简批注文字后重新生成，直到无误。

### 第 6 步：交付成品
- 将最终批改 PDF 保存至用户指定路径（若未指定，保存到当前输出目录）。
- 临时拆页图、中间 JSON 与渲染核验截图保留在临时目录（如 `tmp/`），不混入最终交付目录。
