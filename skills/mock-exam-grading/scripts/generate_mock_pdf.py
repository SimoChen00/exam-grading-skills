#!/usr/bin/env python3
"""
模考卷面批改 PDF 通用生成脚本（v2：内置零依赖拆页 + 0–100% 坐标标尺图）
==========================================================================
用途：
  1. 备图模式（--prepare-pages）：
     无需安装 PyPDF2 / PyMuPDF / tesseract，直接无损提取扫描 PDF 原卷页到
     <dir>/pages/，并自动生成带 0–100% 坐标网格刻度尺的参考图到 <dir>/grid_pages/，
     供视觉模型读题与读格定位。
  2. 生成模式（--pdf 或 --images-dir + --data + --out）：
     将原卷页面与结构化批改 JSON 合成为「首页考试诊断总结 + 原卷逐页批注」PDF。
     零第三方 Python 依赖（仅用标准库 + 本机 Chrome/Edge Headless；若装有 Pillow
     则极速绘制 PNG 坐标标尺图，否则自动回退为 HTML/浏览器导出）。

用法：
  # 第 1 步：一键无损拆页 + 生成 0–100% 坐标标尺图
  python scripts/generate_mock_pdf.py --pdf 原卷.pdf --prepare-pages tmp/work

  # 第 2 步：合成带批注 PDF（传入干净的 tmp/work/pages 或原卷.pdf）
  python scripts/generate_mock_pdf.py --images-dir tmp/work/pages --data 批改数据.json --out 姓名_单元_考季_卷面批改.pdf
  python scripts/generate_mock_pdf.py --pdf 原卷.pdf --data 批改数据.json --out 姓名_单元_考季_卷面批改.pdf

  # 沙箱两段式导出：
  python scripts/generate_mock_pdf.py --images-dir tmp/work/pages --data 批改数据.json --html-only --html-out tmp/marked.html
  python scripts/generate_mock_pdf.py --export-html tmp/marked.html --out 姓名_单元_考季_卷面批改.pdf
"""

import argparse
import base64
import contextlib
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


@contextlib.contextmanager
def _temp_dir(prefix: str):
    """兼容 Python 3.9+ 的临时目录管理器，清理失败时不抛异常。"""
    path = Path(tempfile.mkdtemp(prefix=prefix))
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def extract_pdf_pages(pdf_path: Path, work_dir: Path) -> list:
    """优先无损提取扫描 PDF 内的 JPEG 流；若未提取到或含矢量页，回退到 pdftoppm。"""
    work_dir.mkdir(parents=True, exist_ok=True)
    data = pdf_path.read_bytes()
    jpegs = []
    for m in re.finditer(rb"/DCTDecode", data):
        s_pos = data.find(b"stream", m.end())
        if s_pos == -1:
            continue
        start = s_pos + 6
        if data[start : start + 2] == b"\r\n":
            start += 2
        elif data[start : start + 1] in (b"\n", b"\r"):
            start += 1
        end = data.find(b"endstream", start)
        if end == -1:
            continue
        raw = data[start:end].rstrip(b"\r\n")
        if raw.startswith(b"\xff\xd8") and raw.endswith(b"\xff\xd9") and len(raw) >= 50_000:
            jpegs.append(raw)

    if jpegs:
        out_paths = []
        for idx, raw in enumerate(jpegs, start=1):
            p = work_dir / f"page_{idx:02d}.jpg"
            p.write_bytes(raw)
            out_paths.append(p)
        return out_paths

    pdftoppm = shutil.which("pdftoppm")
    if not pdftoppm:
        raise RuntimeError(
            "未能直接从 PDF 提取扫描 JPEG 流，且系统未找到 pdftoppm。"
            "如为非扫描型 PDF，请安装 Poppler（pdftoppm）或先导出为页面图片目录后通过 --images-dir 传入。"
        )
    prefix = work_dir / "page"
    subprocess.run([pdftoppm, "-jpeg", "-r", "180", str(pdf_path), str(prefix)], check=True)
    return sorted(work_dir.glob("page-*.jpg"))


def img_data_uri(img_path: Path) -> str:
    b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
    mime = "image/png" if img_path.suffix.lower() == ".png" else "image/jpeg"
    return f"data:{mime};base64,{b64}"


def make_grid_overlay_pil(src_img: Path, dst_img: Path) -> None:
    """使用 Pillow 在原图上叠加 0–100% 坐标标尺网格（10% 主线 + 5% 细线 + 四边刻度）。"""
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    with Image.open(src_img) as raw:
        base = ImageOps.exif_transpose(raw).convert("RGBA")
    w, h = base.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    font_size = max(14, int(min(w, h) * 0.017))
    font = None
    for cand in [
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]:
        if os.path.exists(cand):
            try:
                font = ImageFont.truetype(cand, font_size)
                break
            except OSError:
                pass
    if font is None:
        font = ImageFont.load_default()

    major_line = (210, 38, 48, 130)
    minor_line = (36, 81, 148, 70)
    badge_bg = (255, 255, 255, 215)
    text_red = (190, 24, 36, 245)

    for pct in range(5, 100, 5):
        x = int(round(w * pct / 100))
        y = int(round(h * pct / 100))
        is_major = pct % 10 == 0
        color = major_line if is_major else minor_line
        width = max(2, int(w * 0.0014)) if is_major else 1
        draw.line([(x, 0), (x, h)], fill=color, width=width)
        draw.line([(0, y), (w, y)], fill=color, width=width)

        if is_major:
            lbl = str(pct)
            # Top & bottom X ticks
            for ty in (4, h - font_size - 8):
                draw.rectangle([x + 2, ty, x + font_size * 1.55, ty + font_size + 4], fill=badge_bg)
                draw.text((x + 4, ty + 1), lbl, fill=text_red, font=font)
            # Left & right Y ticks
            for tx in (4, w - int(font_size * 1.65) - 6):
                draw.rectangle([tx, y + 2, tx + font_size * 1.55, y + font_size + 6], fill=badge_bg)
                draw.text((tx + 2, y + 3), lbl, fill=text_red, font=font)

    merged = Image.alpha_composite(base, overlay).convert("RGB")
    dst_img.parent.mkdir(parents=True, exist_ok=True)
    merged.save(dst_img, optimize=True)


def make_grid_html_fallback(page_imgs: list, dst_html: Path) -> None:
    """无 Pillow 时的纯标准库回退：生成带 0–100% 网格刻度的 HTML 参考页。"""
    grid_lines = []
    for pct in range(5, 100, 5):
        cls = "major" if pct % 10 == 0 else "minor"
        grid_lines.append(f'<div class="gv {cls}" style="left:{pct}%"></div>')
        grid_lines.append(f'<div class="gh {cls}" style="top:{pct}%"></div>')
        if pct % 10 == 0:
            grid_lines.append(f'<span class="tick tx" style="left:{pct}%">{pct}</span>')
            grid_lines.append(f'<span class="tick ty" style="top:{pct}%">{pct}</span>')
    grid_markup = "".join(grid_lines)

    sections = []
    for idx, img_p in enumerate(page_imgs, start=1):
        sections.append(
            f"""<section class="gpage">
  <div class="ghdr">原卷第 {idx} 页 · 0–100% 坐标标尺（仅用于读坐标，请勿用于最终成品）</div>
  <div class="gwrap"><img src="{img_data_uri(img_p)}" alt="page {idx}" />{grid_markup}</div>
</section>"""
        )

    doc = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8"><title>坐标标尺参考图</title><style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: "Microsoft YaHei", sans-serif; background: #f1f5f9; padding: 12px; }}
  .gpage {{ width: 162mm; margin: 0 auto 16px; background: #fff; padding: 6px; border: 1px solid #cbd5e1; }}
  .ghdr {{ font-size: 10pt; font-weight: 700; color: #b4232a; margin-bottom: 4px; }}
  .gwrap {{ position: relative; width: 158mm; height: 222mm; border: 1px solid #94a3b8; overflow: hidden; }}
  .gwrap img {{ width: 100%; height: 100%; object-fit: contain; display: block; }}
  .gv {{ position: absolute; top: 0; bottom: 0; width: 1px; pointer-events: none; }}
  .gh {{ position: absolute; left: 0; right: 0; height: 1px; pointer-events: none; }}
  .major {{ background: rgba(210, 38, 48, 0.52); }}
  .minor {{ background: rgba(36, 81, 148, 0.25); }}
  .tick {{ position: absolute; background: rgba(255,255,255,0.88); color: #b4232a; font-size: 8pt; font-weight: 700; padding: 0 2px; }}
  .tx {{ top: 2px; transform: translateX(2px); }}
  .ty {{ left: 2px; transform: translateY(2px); }}
</style></head><body>{''.join(sections)}</body></html>"""
    dst_html.parent.mkdir(parents=True, exist_ok=True)
    dst_html.write_text(doc, encoding="utf-8")


def prepare_pages_cmd(pdf_path, images_dir, out_dir: Path, no_grid: bool = False) -> None:
    """一键无损拆页并生成 0–100% 坐标标尺图。"""
    pages_dir = out_dir / "pages"
    grid_dir = out_dir / "grid_pages"
    pages_dir.mkdir(parents=True, exist_ok=True)

    if pdf_path:
        page_imgs = extract_pdf_pages(Path(pdf_path), pages_dir)
    else:
        src_imgs = load_images_from_dir(Path(images_dir))
        page_imgs = []
        for idx, p in enumerate(src_imgs, start=1):
            dst = pages_dir / f"page_{idx:02d}{p.suffix.lower()}"
            if p.resolve() != dst.resolve():
                shutil.copy2(p, dst)
            page_imgs.append(dst)

    print(f"Clean pages ready: {pages_dir} ({len(page_imgs)} pages)")
    if no_grid:
        return

    try:
        for idx, p in enumerate(page_imgs, start=1):
            make_grid_overlay_pil(p, grid_dir / f"grid_{idx:02d}.png")
        print(f"Grid ruler images ready: {grid_dir} ({len(page_imgs)} PNGs, 0-100% scale)")
    except ImportError:
        fallback_html = out_dir / "grid_preview.html"
        make_grid_html_fallback(page_imgs, fallback_html)
        print(f"Pillow not installed; generated HTML grid reference: {fallback_html}")


def render_html(cfg: dict, page_imgs: list) -> str:
    meta = cfg["meta"]
    questions = cfg["questions"]
    pages = cfg["pages"]

    # 1. 自动核分与页数校验
    earned_sum = sum(int(q["earned"]) for q in questions)
    possible_sum = sum(int(q["possible"]) for q in questions)
    assert earned_sum == int(meta["earned"]), f"逐题得分合计 {earned_sum} != 总分 {meta['earned']}"
    assert possible_sum == int(meta["possible"]), f"逐题满分合计 {possible_sum} != 满分 {meta['possible']}"
    assert len(pages) == len(page_imgs), f"批注页数 {len(pages)} != 原卷页数 {len(page_imgs)}"

    total_pages = 1 + len(pages)
    full_count = sum(1 for q in questions if int(q["earned"]) == int(q["possible"]))
    lost_marks = possible_sum - earned_sum

    # 2. 首页逐题表
    rows_html = []
    for q in questions:
        st = "ok" if q["earned"] == q["possible"] else ("bad" if q["earned"] == 0 else "part")
        rows_html.append(
            f"""
            <tr>
              <td class="col-q"><b>{html.escape(q['label'])}</b></td>
              <td class="col-t">{html.escape(q['topic'])}</td>
              <td class="col-s"><span class="pill {st}">{q['earned']} / {q['possible']}</span></td>
              <td class="col-n">{q['summary']}</td>
            </tr>"""
        )

    strengths_li = "".join(f"<li>{item}</li>" for item in cfg["strengths"])
    weaknesses_li = "".join(f"<li>{item}</li>" for item in cfg["weaknesses"])
    plan_li = "".join(f"<li>{item}</li>" for item in cfg["plan"])

    eyebrow_text = html.escape(meta.get("eyebrow", "模考卷面批改报告"))
    grade_text = html.escape(meta.get("grade", "—"))
    grade_sub = html.escape(meta.get("grade_note", ""))
    grade_label = html.escape(meta.get("grade_label", "对应等级"))
    boundaries_note = html.escape(meta.get("boundaries_note", ""))
    score_badge = f"{earned_sum} / {possible_sum}" + (f"（{grade_text}）" if meta.get("grade") else "")

    summary_cls = "page summary-page compact-summary" if len(questions) >= 10 else "page summary-page"
    summary_page = f"""
<section class="{summary_cls}">
  <div class="page-head">
    <div>
      <div class="eyebrow">{eyebrow_text}</div>
      <h1>{html.escape(meta['student'])} · {html.escape(meta['subject'])}</h1>
    </div>
    <div class="head-meta">{html.escape(meta['paper_source'])}</div>
  </div>

  <div class="kpi-strip">
    <div class="kpi-card primary">
      <div class="kpi-label">模考总分</div>
      <div class="kpi-val">{earned_sum} <span class="kpi-sub">/ {possible_sum}</span></div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">{grade_label}</div>
      <div class="kpi-val grade">{grade_text} <span class="kpi-sub">{grade_sub}</span></div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">满分题数</div>
      <div class="kpi-val">{full_count} <span class="kpi-sub">/ {len(questions)} 题</span></div>
    </div>
  </div>

  <div class="sec-title">逐题得分明细</div>
  <table class="score-table">
    <thead>
      <tr>
        <th style="width:10%">题号</th>
        <th style="width:28%">核心考点</th>
        <th style="width:14%">得分</th>
        <th style="width:48%">作答表现与扣分摘要</th>
      </tr>
    </thead>
    <tbody>
      {''.join(rows_html)}
      <tr class="total-row">
        <td><b>合计</b></td>
        <td>全卷 {len(questions)} 题（共失 {lost_marks} 分）</td>
        <td><span class="pill {'ok' if lost_marks == 0 else 'part'}">{earned_sum} / {possible_sum}</span></td>
        <td>{boundaries_note}</td>
      </tr>
    </tbody>
  </table>

  <div class="two-col">
    <div class="box ok-box">
      <div class="box-title">做得好的地方</div>
      <ul>{strengths_li}</ul>
    </div>
    <div class="box bad-box">
      <div class="box-title">主要失分点</div>
      <ul>{weaknesses_li}</ul>
    </div>
  </div>

  <div class="box plan-box">
    <div class="box-title">优先复练建议</div>
    <ol>{plan_li}</ol>
  </div>

  <div class="page-foot">
    <span>{html.escape(meta['student'])}  /  {html.escape(meta['subject'])}  /  {html.escape(meta['paper_source'])}</span>
    <span>第 1 页 / 共 {total_pages} 页</span>
  </div>
</section>
"""

    # 3. 逐页原卷批注页
    review_pages = []
    for idx, (spec, img_p) in enumerate(zip(pages, page_imgs), start=2):
        stamps_html = "".join(
            f'<div class="stamp {s["status"]}" style="left:{s["x"]}%; top:{s["y"]}%;">{html.escape(s["text"])}</div>'
            for s in spec.get("stamps", [])
        )
        highlights_html = "".join(
            f'<div class="hl hl-{h.get("kind", "box")} {h.get("status", "bad")}" '
            f'style="left:{h["x"]}%; top:{h["y"]}%; width:{h["w"]}%; height:{h["h"]}%;">'
            + (f'<span class="hl-tag">{html.escape(h["tag"])}</span>' if h.get("tag") else "")
            + "</div>"
            for h in spec.get("highlights", [])
        )
        cards_html = "".join(
            f"""
            <div class="note-card {c['status']}">
              <div class="note-title">{html.escape(c['title'])}</div>
              <div class="note-body">{c['body']}</div>
            </div>"""
            for c in spec.get("cards", [])
        )
        review_pages.append(
            f"""
<section class="page review-page">
  <div class="page-head compact">
    <div>
      <div class="eyebrow">卷面批改</div>
      <h2>{html.escape(meta['student'])} · {html.escape(meta['short_title'])} · {html.escape(spec['q_label'])}</h2>
    </div>
    <div class="head-right">
      <span class="head-meta">原卷第 {spec['orig_page']} 页</span>
      <span class="pill {spec['q_status']}">{html.escape(spec['q_score'])}</span>
    </div>
  </div>

  <div class="review-body">
    <div class="scan-wrap">
      <img src="{img_data_uri(img_p)}" alt="原卷第 {spec['orig_page']} 页" />
      {highlights_html}
      {stamps_html}
    </div>
    <aside class="side-panel">
      {cards_html}
    </aside>
  </div>

  <div class="page-foot">
    <span>{html.escape(meta['student'])}  /  {html.escape(meta['subject'])}  /  总分 {score_badge}</span>
    <span>第 {idx} 页 / 共 {total_pages} 页</span>
  </div>
</section>
"""
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>{html.escape(meta['student'])} {html.escape(meta['short_title'])} 卷面批改</title>
<style>
  @page {{ size: 245mm 266mm; margin: 0; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif;
    color: #17283A;
    background: #ffffff;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }}
  .page {{
    width: 245mm;
    height: 266mm;
    padding: 9mm 10mm 8mm 10mm;
    position: relative;
    page-break-after: always;
    overflow: hidden;
    display: flex;
    flex-direction: column;
  }}
  .page:last-child {{ page-break-after: auto; }}
  .page-head {{
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    padding-bottom: 3.5mm;
    border-bottom: 1.5px solid #D8E1E9;
    margin-bottom: 4.5mm;
  }}
  .page-head.compact {{ padding-bottom: 2.5mm; margin-bottom: 3.5mm; }}
  .eyebrow {{ font-size: 9pt; font-weight: 700; color: #245194; letter-spacing: 0.5px; margin-bottom: 1mm; }}
  h1 {{ font-size: 16pt; font-weight: 700; color: #17283A; }}
  h2 {{ font-size: 13pt; font-weight: 700; color: #17283A; }}
  .head-meta {{ font-size: 9.5pt; color: #586F82; }}
  .head-right {{ display: flex; align-items: center; gap: 8px; }}
  .kpi-strip {{ display: grid; grid-template-columns: 1fr 1.35fr 1fr; gap: 4mm; margin-bottom: 4mm; }}
  .kpi-card {{ background: #F4F7FA; border: 1px solid #D8E1E9; border-radius: 6px; padding: 3.5mm 4.5mm; }}
  .kpi-card.primary {{ background: #EEF4FC; border-color: #B7CBE8; }}
  .kpi-label {{ font-size: 8.5pt; color: #455970; margin-bottom: 1.5mm; }}
  .kpi-val {{ font-size: 17pt; font-weight: 700; color: #17283A; }}
  .kpi-val.grade {{ color: #245194; }}
  .kpi-sub {{ font-size: 9.5pt; font-weight: 400; color: #586F82; }}
  .sec-title {{ font-size: 10.5pt; font-weight: 700; color: #245194; margin-bottom: 2.5mm; }}
  .score-table {{ width: 100%; border-collapse: collapse; font-size: 8.8pt; margin-bottom: 4mm; }}
  .score-table th {{ background: #245194; color: #ffffff; text-align: left; padding: 1.9mm 3mm; font-weight: 700; }}
  .score-table td {{ padding: 1.75mm 3mm; border-bottom: 1px solid #E2E9F0; vertical-align: middle; }}
  .score-table tr:nth-child(even) td {{ background: #F9FBFD; }}
  .score-table tr.total-row td {{ background: #EEF4FC; border-top: 1.5px solid #245194; border-bottom: 1.5px solid #245194; font-weight: 600; }}
  .pill {{ display: inline-block; padding: 1px 7px; border-radius: 10px; font-size: 8.5pt; font-weight: 700; white-space: nowrap; }}
  .pill.ok {{ background: #E6F4EC; color: #1E6B45; border: 1px solid #9AD3B4; }}
  .pill.part {{ background: #FDF2E9; color: #B24A12; border: 1px solid #F1B98E; }}
  .pill.bad {{ background: #FCEAEA; color: #A52B31; border: 1px solid #E8A2A6; }}
  .pill.info {{ background: #EEF4FC; color: #245194; border: 1px solid #B7CBE8; }}
  .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 4mm; margin-bottom: 4mm; }}
  .box {{ border: 1px solid #D8E1E9; border-radius: 6px; padding: 3.5mm 4.5mm; font-size: 9pt; line-height: 1.52; }}
  .ok-box {{ background: #F4FBF7; border-color: #B8DEC9; }}
  .bad-box {{ background: #FDF6F6; border-color: #EBC0C2; }}
  .plan-box {{ background: #F7F9FC; border-color: #C7D7EA; }}
  .box-title {{ font-size: 10pt; font-weight: 700; margin-bottom: 2mm; color: #17283A; }}
  .ok-box .box-title {{ color: #1E6B45; }}
  .bad-box .box-title {{ color: #A52B31; }}
  .plan-box .box-title {{ color: #245194; }}
  .box ul, .box ol {{ padding-left: 4.5mm; }}
  .box li {{ margin-bottom: 1.2mm; }}
  .compact-summary .page-head {{ padding-bottom: 2.5mm; margin-bottom: 3.5mm; }}
  .compact-summary .kpi-strip {{ margin-bottom: 3mm; }}
  .compact-summary .kpi-card {{ padding: 2.8mm 4mm; }}
  .compact-summary .score-table {{ font-size: 8.5pt; margin-bottom: 3mm; }}
  .compact-summary .score-table td {{ padding: 1.45mm 2.8mm; }}
  .compact-summary .two-col {{ gap: 3.5mm; margin-bottom: 3mm; }}
  .compact-summary .box {{ padding: 2.8mm 4mm; font-size: 8.6pt; line-height: 1.44; }}
  .compact-summary .box li {{ margin-bottom: 0.9mm; }}
  .review-body {{ flex: 1; display: flex; gap: 5mm; min-height: 0; }}
  .scan-wrap {{
    position: relative;
    width: 158mm;
    height: 222mm;
    border: 1px solid #CBD5E1;
    border-radius: 4px;
    overflow: hidden;
    background: #fff;
    flex-shrink: 0;
  }}
  .scan-wrap img {{ width: 100%; height: 100%; object-fit: contain; display: block; }}
  .stamp {{
    position: absolute;
    padding: 2.5px 8px;
    border-radius: 5px;
    font-size: 9.5pt;
    font-weight: 700;
    background: rgba(255, 255, 255, 0.94);
    box-shadow: 0 1px 4px rgba(0, 0, 0, 0.12);
    white-space: nowrap;
  }}
  .stamp.ok {{ color: #1E6B45; border: 1.5px solid #1E6B45; }}
  .stamp.bad {{ color: #B4232A; border: 1.5px solid #B4232A; }}
  .stamp.part {{ color: #B24A12; border: 1.5px solid #C85A17; }}
  .stamp.info {{ color: #245194; border: 1.5px solid #245194; }}
  .hl {{
    position: absolute;
    pointer-events: none;
  }}
  .hl-box {{ border-radius: 5px; border: 2px solid #C8232C; background: rgba(200, 35, 44, 0.06); }}
  .hl-oval {{ border-radius: 999px; border: 2px solid #C8232C; background: rgba(200, 35, 44, 0.07); }}
  .hl-dashed {{ border-radius: 5px; border: 1.8px dashed #C8232C; background: rgba(200, 35, 44, 0.04); }}
  .hl-underline {{ border-bottom: 2.5px solid #C8232C; background: transparent; }}
  .hl.part {{ border-color: #D4621A; background: rgba(212, 98, 26, 0.07); }}
  .hl-underline.part {{ background: transparent; }}
  .hl.info {{ border-color: #245194; background: rgba(36, 81, 148, 0.06); }}
  .hl-tag {{
    position: absolute;
    top: -9px;
    left: -9px;
    min-width: 16px;
    height: 16px;
    padding: 0 4px;
    border-radius: 999px;
    background: #C8232C;
    color: #ffffff;
    font-size: 7.5pt;
    font-weight: 700;
    line-height: 16px;
    text-align: center;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.2);
  }}
  .hl.part .hl-tag {{ background: #D4621A; }}
  .hl.info .hl-tag {{ background: #245194; }}
  .side-panel {{ flex: 1; display: flex; flex-direction: column; gap: 3.5mm; min-width: 0; }}
  .note-card {{
    border: 1px solid #D8E1E9;
    border-left: 3.5px solid #245194;
    border-radius: 5px;
    padding: 3mm 3.5mm;
    background: #F9FBFD;
    font-size: 8.8pt;
    line-height: 1.52;
  }}
  .note-card.ok {{ border-left-color: #1E6B45; background: #F4FBF7; }}
  .note-card.bad {{ border-left-color: #B4232A; background: #FDF6F6; }}
  .note-card.part {{ border-left-color: #C85A17; background: #FFF9F4; }}
  .note-title {{ font-size: 9.3pt; font-weight: 700; margin-bottom: 1.5mm; color: #17283A; }}
  .note-card.ok .note-title {{ color: #1E6B45; }}
  .note-card.bad .note-title {{ color: #B4232A; }}
  .note-card.part .note-title {{ color: #B24A12; }}
  .tag {{ display: inline-block; padding: 0 5px; border-radius: 3px; font-weight: 700; font-size: 8pt; margin-right: 4px; }}
  .tag.ok {{ background: #E6F4EC; color: #1E6B45; }}
  .tag.part {{ background: #FDF2E9; color: #B24A12; }}
  .tag.bad {{ background: #FCEAEA; color: #A52B31; }}
  .page-foot {{
    margin-top: auto;
    padding-top: 2.5mm;
    border-top: 1px solid #D8E1E9;
    display: flex;
    justify-content: space-between;
    font-size: 8.2pt;
    color: #586F82;
  }}
</style>
</head>
<body>
{summary_page}
{''.join(review_pages)}
</body>
</html>
"""


def find_browser() -> str:
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        shutil.which("chrome"),
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        shutil.which("msedge"),
        shutil.which("microsoft-edge"),
    ]
    for c in candidates:
        if c and os.path.exists(c):
            return c
    raise FileNotFoundError("未找到本机 Chrome 或 Edge，无法执行 Headless PDF 导出。")


def export_pdf(html_path: Path, pdf_out: Path) -> None:
    browser = find_browser()
    with _temp_dir("marked_pdf_prof_") as prof_dir:
        tmp_pdf = prof_dir / "output.pdf"
        cmd = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--user-data-dir={prof_dir}",
            f"--print-to-pdf={tmp_pdf}",
            html_path.resolve().as_uri(),
        ]
        res = subprocess.run(cmd, check=False)
        if res.returncode != 0 or not tmp_pdf.exists():
            raise RuntimeError(f"浏览器导出 PDF 失败（exit={res.returncode}）。如在受限沙箱中，请在沙箱外执行导出。")
        pdf_out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(tmp_pdf, pdf_out)


def load_images_from_dir(img_dir: Path) -> list:
    exts = {".jpg", ".jpeg", ".png"}
    imgs = sorted(p for p in img_dir.iterdir() if p.is_file() and p.suffix.lower() in exts)
    if not imgs:
        raise FileNotFoundError(f"目录 {img_dir} 中未找到 .jpg/.jpeg/.png 页面图片。")
    return imgs


def main():
    parser = argparse.ArgumentParser(description="生成模考卷面批改 PDF（内置零依赖拆页与 0–100% 坐标标尺图）")
    parser.add_argument("--pdf", help="学生提交的原卷 PDF 路径（与 --images-dir 二选一）")
    parser.add_argument("--images-dir", help="已预处理/转正的页面图片目录（与 --pdf 二选一）")
    parser.add_argument("--prepare-pages", help="备图模式：输出干净原卷页到 <dir>/pages/ 并生成 0–100% 坐标标尺图到 <dir>/grid_pages/")
    parser.add_argument("--no-grid", action="store_true", help="配合 --prepare-pages 使用，仅拆出干净页面不绘制坐标网格")
    parser.add_argument("--data", help="批改数据 JSON 路径（生成 HTML/PDF 时必填）")
    parser.add_argument("--out", help="输出批改 PDF 路径（非 --html-only/--prepare-pages 时必填）")
    parser.add_argument("--html-out", help="可选：保存中间 HTML 路径用于调试")
    parser.add_argument("--html-only", action="store_true", help="仅生成 HTML，不调用浏览器导出 PDF")
    parser.add_argument("--export-html", help="直接将已有 HTML 导出为 --out 指定的 PDF（自动走纯 ASCII 临时目录）")
    args = parser.parse_args()

    if args.export_html:
        if not args.out:
            parser.error("使用 --export-html 时必须提供 --out。")
        export_pdf(Path(args.export_html), Path(args.out))
        print(f"PDF exported: {args.out} ({Path(args.out).stat().st_size} bytes)")
        return

    if bool(args.pdf) == bool(args.images_dir):
        parser.error("请提供 --pdf 或 --images-dir 中的一项。")

    if args.prepare_pages:
        prepare_pages_cmd(args.pdf, args.images_dir, Path(args.prepare_pages), no_grid=args.no_grid)
        return

    if not args.data:
        parser.error("请提供 --data 批改数据 JSON 路径。")
    if not args.html_only and not args.out:
        parser.error("未启用 --html-only 时必须提供 --out。")

    cfg = json.loads(Path(args.data).read_text(encoding="utf-8-sig"))
    with _temp_dir("marked_pdf_pages_") as work:
        imgs = load_images_from_dir(Path(args.images_dir)) if args.images_dir else extract_pdf_pages(Path(args.pdf), work)
        html_str = render_html(cfg, imgs)
        html_path = Path(args.html_out) if args.html_out else (work / "marked_exam.html")
        html_path.parent.mkdir(parents=True, exist_ok=True)
        html_path.write_text(html_str, encoding="utf-8")
        print(f"HTML generated: {html_path} ({html_path.stat().st_size} bytes, {len(imgs) + 1} pages)")
        if not args.html_only:
            export_pdf(html_path, Path(args.out))
            print(f"PDF exported: {args.out} ({Path(args.out).stat().st_size} bytes)")


if __name__ == "__main__":
    main()
