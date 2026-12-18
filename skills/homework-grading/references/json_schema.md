# 作业批改 JSON 数据规范

`scripts/generate_homework_pdf.py` 读取 UTF-8（支持 BOM）JSON 文件，按下列字段渲染封面反馈页与逐页原卷批注。

## 顶层字段

| 字段 | 必填 | 类型 | 说明 |
| :--- | :--- | :--- | :--- |
| `student` | 是 | string | 学生姓名 |
| `subject` | 是 | string | 科目/单元名（如 `P1 纯数`、`M1 力学`） |
| `assignment` | 是 | string | 作业名称或真题来源 |
| `date` | 否 | string | 作答或批改日期（如 `2026-12-18`） |
| `grade_note` | 否 | string | 可选等级说明，用于完整真题整卷作业（如 `对应等级 B，距 A 线（64）差 2 分`），非整卷留空 `""` |
| `strengths` | 是 | string | 首页「做得好的地方」文字 |
| `priorities` | 是 | array | 首页「优先订正」列表，每项含 `topic` 和 `advice` |
| `pages` | 是 | array | 按原卷顺序排列的页面数组（至少包含 1 个计分小问） |

## `pages[]` 字段

| 字段 | 必填 | 类型 | 说明 |
| :--- | :--- | :--- | :--- |
| `image` | 是 | string | 位于 `--images-dir` 下的图片文件名（如 `page-01.png`） |
| `section` | 是 | string | 所属模块/章节名，首页「分项结果」按此字段自动归类汇总 |
| `title` | 是 | string | 本页标题（尽量控制在单行以内，否则脚本会报错） |
| `parts` | 是 | array | 本页计分小问数组；纯续页可填 `[]` |

## `parts[]` 字段与坐标约定

所有坐标均以**裁边后的整张原卷图片**为基准：左上角为 `(0, 0)`，右下角为 `(100, 100)`。

| 字段 | 必填 | 类型 | 说明 |
| :--- | :--- | :--- | :--- |
| `label` | 是 | string | 题号或小问号（如 `1(a)`、`3(ii)`） |
| `score` | 是 | int | 实得分（`0 <= score <= max`） |
| `max` | 是 | int | 满分（正整数） |
| `attempted` | 是 | bool | 是否已作答；若 `score > 0`，必须为 `true` |
| `stamp` | 是 | `[x, y]` | 得分章左边缘横坐标 `x` 与中心纵坐标 `y`（范围 0–100）；自动配色：满分绿 `✓`、部分得分橙 `△`、0 分红 `×` |
| `comment` | 否 | string | 右侧「逐问批注」旁栏卡片正文；满分且无需说明时可省略 |
| `corrections` | 否 | array | 直接标在原卷图上的红线与简短提示，每项支持：<br>- `underline`: `[x_start, x_end, y]`（`x_start < x_end`）<br>- `at`: `[x, y]` 与 `text`: 简短红字提示 |

## 常见报错速查
- **得分章/订正文字超出原卷图片**：`stamp` 或 `at` 过于靠右或靠底，减小 `x` 或 `y`。
- **旁栏批注超出版面**：精简该页 `comment` 文字，或将短提示改放进 `corrections`。
- **作业反馈超出首页**：合并 `section` 分类或精简 `strengths` / `priorities` 文案。
