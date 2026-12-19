# Exam Grading Skills（作业批改 & 模考批改反馈 Agent Skills）

面向教师与 AI Coding/Assistant Agent 的两套开箱即用批改技能包：将学生作业照片或模考扫描件自动处理为**带首页反馈统计 + 逐页原卷批注的高清 PDF**，并在模考场景下同步生成**格式化的 Excel 模考反馈表**。

遵循标准 Agent Skills（`SKILL.md` + 内置脚本/模板/参考规范）结构，适用于 Antigravity、Claude Code、Codex、Cursor 等支持 Skills 的工具，零外部目录依赖，可跨学科、跨考试局直接复用。

---

## 核心能力一览

| Skill | 适用场景 | 交付成品 | 核心特性 |
| :--- | :--- | :--- | :--- |
| **[`homework-grading`](./skills/homework-grading/SKILL.md)**<br>作业批改 | 日常作业照片、章节练习、整套真题作业扫描件 | 带首页作业反馈 + 逐页批注的 PDF | 自动整理页序与灰度增强；原卷三色得分章（绿 `✓` / 橙 `△` / 红 `×`）+ 红色下划线与简短订正 + 右侧旁栏解析；自动统计**完成率、正确率、分项结果**（整卷可选附官方等级线）。 |
| **[`mock-exam-grading`](./skills/mock-exam-grading/SKILL.md)**<br>模考批改与反馈 | 完整模考卷或限时真题测评（双交付） | ① 带诊断首页与四色卷面批注的 PDF<br>② 格式化 Excel 模考反馈表 | 无损提取扫描 PDF；首页 KPI + 逐题表 + 优缺点双栏 + 复练建议（自动核分）；左侧原卷支持半透明得分章与 4 种错处框选（`box`/`oval`/`dashed`/`underline` + `①②` 编号），右侧对应卡片栏；同步基于内置模板生成防截断 Excel 反馈表并强制核对双端分数一致。 |

---

## 成品效果展示（脱敏合成示例）

> 以下效果图均由本仓库内置脚本对**原创虚构模拟卷面**直接渲染生成，不含任何真实学生信息或受版权保护的真题原卷。

### 1. 作业批改（`homework-grading`）

| 第 1 页：作业反馈首页（完成率 / 正确率 / 分项统计） | 第 2 页：原卷灰度批注 + 得分章 + 订正红线 + 旁栏解析 |
| :---: | :---: |
| ![作业反馈首页](./assets/previews/homework_cover.png) | ![作业原卷批注页](./assets/previews/homework_annotated.png) |

### 2. 模考批改与反馈（`mock-exam-grading`）

| 第 1 页：考试诊断首页（KPI / 等级线 / 逐题明细 / 复练建议） | 批注页：四色得分章 + `①②` 错处框选 + 右侧卡片栏 |
| :---: | :---: |
| ![模考诊断首页](./assets/previews/mock_summary.png) | ![模考卷面批注页](./assets/previews/mock_annotated.png) |

**同步生成的 Excel 模考反馈表（满分题改进建议自动留空，双端分数强校验一致）：**

![Excel 模考反馈表预览](./assets/previews/mock_excel.png)

---

## 仓库结构

```text
exam-grading-skills/
├── README.md
├── LICENSE
├── .gitignore
├── assets/
│   └── previews/                          # 脱敏成品效果预览图
└── skills/
    ├── homework-grading/                  # Skill 1：作业批改
    │   ├── SKILL.md
    │   ├── scripts/generate_homework_pdf.py
    │   ├── examples/homework_sample.json
    │   └── references/json_schema.md
    └── mock-exam-grading/                 # Skill 2：模考批改与反馈
        ├── SKILL.md
        ├── scripts/generate_mock_pdf.py
        ├── resources/feedback_template.xlsx
        ├── examples/mock_exam_sample.json
        └── references/
            ├── json_schema.md
            └── excel_template_guide.md
```

---

## 快速安装

先克隆仓库到本地：

```bash
git clone https://github.com/SimoChen00/exam-grading-skills.git
```

然后按需复制到你的 Agent Skills 目录：

### 方式 1：全局安装（推荐，所有工作区通用）
将 `skills/homework-grading` 和 `skills/mock-exam-grading` 复制到：
- **Antigravity（Windows）**：`%USERPROFILE%\.gemini\config\skills\`
- **Antigravity（macOS / Linux）**：`~/.gemini/config/skills/`
- **其他支持 Agent Skills 的工具**：复制到对应工具的全局 `skills/` 目录

### 方式 2：单项目安装（仅在当前项目生效）
将上述两个目录复制到目标项目根目录下的 `.agents/skills/` 中：
- `<项目目录>/.agents/skills/homework-grading/`
- `<项目目录>/.agents/skills/mock-exam-grading/`

---

## 运行环境准备

| 依赖项 | `homework-grading` | `mock-exam-grading` | 说明 |
| :--- | :---: | :---: | :--- |
| Python 3.9+ | 必须 | 必须 | 任意系统 Python 均可 |
| `reportlab`、`Pillow` | 必须 | 不需要 | `pip install reportlab pillow` |
| `openpyxl` | 不需要 | 必须 | `pip install openpyxl` |
| Chrome 或 Edge | 不需要 | 必须（Headless 导 PDF） | 本机已安装即可，脚本自动探测 Windows / macOS / Linux 路径 |
| Poppler（`pdftoppm`） | 扫描 PDF 拆页推荐 | 仅矢量 PDF 回退时需要 | 纯照片或扫描 JPEG PDF 可无需安装 |

> **字体提示**：`homework-grading` 在 Windows 下默认读取系统字体（`msyh.ttc`、`msyhbd.ttc`、`arial.ttf`、`seguisym.ttf`）；在 macOS / Linux 上可通过 `--fonts-dir` 指定包含这四个字体文件的目录。

---

## 日常使用示例

安装后平时对话不占额外上下文，需要批改时直接向 Agent 发指令即可自动触发对应 Skill：

### 1. 批改作业照片 / 扫描件
> 「请帮我批改张三这次微积分章节作业，原图在 `photos/`，评分标准见 `ms.pdf`，输出批改 PDF 到当前目录。」

### 2. 批改模考卷并双交付 PDF + Excel 反馈表
> 「请帮我批改李四的 P3 2020 年 10 月卷模考（原卷：`paper.pdf`，评分标准：`ms.pdf`），参照该考季官方等级线生成带卷面批注的 PDF 和 Excel 模考反馈表。」

---

## 按学科 / 考试局自定义

- **更换考试局或学科眉标**：在模考批改 JSON 的 `meta.eyebrow` 中填入自定义标题（如 `CAIE A-Level 物理模考卷面批改报告`、`IB Math AA 模考批改报告`），不填则默认显示 `模考卷面批改报告`。
- **自定义 Excel 反馈表版式**：直接替换 `skills/mock-exam-grading/resources/feedback_template.xlsx`，并在 `skills/mock-exam-grading/references/excel_template_guide.md` 中同步更新合并单元格结构说明。
- **补充学科专属评分细则**：在对应 Skill 的 `references/` 目录下添加 Markdown 文档，并在 `SKILL.md` 中用相对路径引用即可。

---

## 常见问题排查

1. **普通视觉模型或双模型接力（如混元 + DeepSeek）画框不准怎么办？**
   - 两个 Skill 均已内置**双档定位策略**与 **`--prepare-pages` 0–100% 坐标标尺图**：
     - 备图时运行 `--prepare-pages tmp/work` 可一键零依赖无损拆页（无需安装 `PyPDF2` / `PyMuPDF` / `tesseract`），并同步生成带网格刻度的 `grid_pages/` 辅助视觉模型读格；
     - 普通模型或纯文本接力时直接采用**稳健模式**（`highlights` 留空，由右侧卡片首行摘录学生出错原句定位），且核验时执行**“歪框即删”兜底**，确保成品始终干净无遮挡。
2. **受限沙箱环境下模考 PDF 浏览器导出失败？**
   - 使用两段式导出：先用 `--html-only --html-out tmp/marked.html` 生成 HTML，再在沙箱外执行 `--export-html tmp/marked.html --out 最终.pdf`（自动走纯 ASCII 临时目录，避免中文路径问题）。
3. **Excel 模考反馈表文字截断？**
   - 确保通过 `openpyxl` 修改并开启 `wrap_text=True`，适度加宽 `G:I`、`J:L`、`M:O` 列宽并按实际换行数补足题目行高。

---

## 协议与版权声明（禁止商用）

本项目采用 **[CC BY-NC-SA 4.0（署名-非商业性使用-相同方式共享 4.0）](./LICENSE)** 协议开源：

- **允许**：个人学习、非盈利教学研究、署名后的非商业分享与同协议二次改进。
- **禁止商用**：未经作者书面授权，**严禁将本项目（含 Skill 规范、脚本与模板）用于任何商业目的**（包括但不限于商业售卖、付费打包分发、嵌入付费产品/SaaS、或盈利性机构未经授权的商业化部署）。如需商业授权，请联系作者。
- **合规提示**：使用时请勿在公开仓库中提交包含真实学生个人信息或受版权保护的官方真题原卷。
