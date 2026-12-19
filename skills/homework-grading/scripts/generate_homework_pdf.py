#!/usr/bin/env python3
"""从已整理的作业原卷图片和逐问评分数据生成一份批改 PDF（v2：支持内置拆页 + 坐标标尺图 + 稳健模式）。

用法（需要 Python 3.9+、ReportLab 和 Pillow）：
  # 第 1 步（可选）：一键拆页并生成 0–100% 坐标标尺图供视觉模型读格
  python scripts/generate_homework_pdf.py --pdf 原卷.pdf --prepare-pages tmp/hw_work
  python scripts/generate_homework_pdf.py --images-dir tmp/原卷页 --prepare-pages tmp/hw_work

  # 第 2 步：合成批改 PDF
  python scripts/generate_homework_pdf.py --data 批改数据.json --images-dir tmp/hw_work/pages --out 作业批改.pdf

说明：
  - 复制 examples/homework_sample.json，替换基本信息、页序、分数、批注和反馈。
  - 以裁边后的整张图为基准量位置，左上为 (0, 0)，右下为 (100, 100)。
  - 精批模式：填写 stamp（得分章左边缘及中心高度）与可选 corrections（红线下划线与简短提示）。
  - 稳健模式（弱视觉定位模型推荐）：可省略 stamp 与 corrections，只保留页顶本页得分与右侧「逐问批注」卡片。
  - 首页指标由 parts 的 score、max、attempted 自动汇总。会保留 pages 数组的顺序，续页可填空的 parts。
  - 若本次作业为完整真题卷，可在顶层填写可选字段 grade_note（如 "对应等级 B（A=64, B=53，距 A 差 2 分）"）。
  - Windows 默认读取系统字体目录，可用 --fonts-dir 指定微软雅黑、Arial 和 Segoe UI Symbol 所在目录。
"""

import argparse
import json
import os
import re
import shutil
import subprocess
from collections import defaultdict
from html import escape
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps
from reportlab.lib.colors import HexColor, white
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph


WIDTH, HEIGHT = 246*mm, 279*mm
MARGIN = 12*mm
CONTENT = WIDTH-2*MARGIN
INK, MUTED, LINE, PAPER, TEAL, RED = map(
    HexColor, ('#142936', '#526675', '#DFE7EA', '#F4F7F8', '#165E67', '#AD2637')
)
FULL = ('✓', HexColor('#177248'), HexColor('#EAF5EE'))
PARTIAL = ('△', HexColor('#934715'), HexColor('#FFF3E6'))
ZERO = ('×', HexColor('#A32934'), HexColor('#FBEDEF'))


def extract_pdf_pages(pdf_path: Path, work_dir: Path) -> list:
    """优先无损提取扫描 PDF 中的 JPEG 流；若未提取到，回退到 pdftoppm。"""
    work_dir.mkdir(parents=True, exist_ok=True)
    data = pdf_path.read_bytes()
    jpegs = []
    for m in re.finditer(rb'/DCTDecode', data):
        s_pos = data.find(b'stream', m.end())
        if s_pos == -1:
            continue
        start = s_pos + 6
        if data[start : start + 2] == b'\r\n':
            start += 2
        elif data[start : start + 1] in (b'\n', b'\r'):
            start += 1
        end = data.find(b'endstream', start)
        if end == -1:
            continue
        raw = data[start:end].rstrip(b'\r\n')
        if raw.startswith(b'\xff\xd8') and raw.endswith(b'\xff\xd9') and len(raw) >= 50_000:
            jpegs.append(raw)
    if jpegs:
        out_paths = []
        for idx, raw in enumerate(jpegs, start=1):
            p = work_dir / f'page-{idx:02d}.jpg'
            p.write_bytes(raw)
            out_paths.append(p)
        return out_paths

    pdftoppm = shutil.which('pdftoppm')
    if not pdftoppm:
        raise RuntimeError('未能直接提取扫描 JPEG 且系统未找到 pdftoppm，请先安装 Poppler 或提供 --images-dir。')
    prefix = work_dir / 'page'
    subprocess.run([pdftoppm, '-r', '180', '-png', str(pdf_path), str(prefix)], check=True)
    return sorted(work_dir.glob('page-*.png'))


def make_grid_overlay(src_img: Path, dst_img: Path) -> None:
    """在原图上叠加 0–100% 坐标网格刻度尺，便于视觉模型读格定位。"""
    with Image.open(src_img) as raw:
        base = ImageOps.exif_transpose(raw).convert('RGBA')
    w, h = base.size
    overlay = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    font_size = max(14, int(min(w, h) * 0.017))
    font = None
    for cand in [
        r'C:\Windows\Fonts\arialbd.ttf',
        r'C:\Windows\Fonts\arial.ttf',
        '/System/Library/Fonts/Helvetica.ttc',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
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
    minor_line = (22, 94, 103, 70)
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
            for ty in (4, h - font_size - 8):
                draw.rectangle([x + 2, ty, x + font_size * 1.55, ty + font_size + 4], fill=badge_bg)
                draw.text((x + 4, ty + 1), lbl, fill=text_red, font=font)
            for tx in (4, w - int(font_size * 1.65) - 6):
                draw.rectangle([tx, y + 2, tx + font_size * 1.55, y + font_size + 6], fill=badge_bg)
                draw.text((tx + 2, y + 3), lbl, fill=text_red, font=font)

    merged = Image.alpha_composite(base, overlay).convert('RGB')
    dst_img.parent.mkdir(parents=True, exist_ok=True)
    merged.save(dst_img, optimize=True)


def prepare_pages_cmd(pdf_path, images_dir, out_dir: Path, no_grid: bool = False) -> None:
    pages_dir = out_dir / 'pages'
    grid_dir = out_dir / 'grid_pages'
    pages_dir.mkdir(parents=True, exist_ok=True)
    if pdf_path:
        page_imgs = extract_pdf_pages(Path(pdf_path), pages_dir)
    else:
        exts = {'.jpg', '.jpeg', '.png'}
        src_imgs = sorted(p for p in Path(images_dir).iterdir() if p.is_file() and p.suffix.lower() in exts)
        if not src_imgs:
            raise FileNotFoundError(f'目录 {images_dir} 中未找到 .jpg/.jpeg/.png 页面图片')
        page_imgs = []
        for idx, p in enumerate(src_imgs, start=1):
            dst = pages_dir / f'page-{idx:02d}{p.suffix.lower()}'
            if p.resolve() != dst.resolve():
                shutil.copy2(p, dst)
            page_imgs.append(dst)
    print(f'Clean pages ready: {pages_dir} ({len(page_imgs)} pages)')
    if not no_grid:
        for idx, p in enumerate(page_imgs, start=1):
            make_grid_overlay(p, grid_dir / f'grid-{idx:02d}.png')
        print(f'Grid ruler images ready: {grid_dir} ({len(page_imgs)} PNGs, 0-100% scale)')


def register_fonts(directory):
    required = [
        ('Text', 'msyh.ttc'),
        ('Strong', 'msyhbd.ttc'),
        ('Math', 'arial.ttf'),
        ('Signs', 'seguisym.ttf'),
    ]
    missing = [name for _, name in required if not (directory / name).exists()]
    if missing:
        raise FileNotFoundError(
            f'字体目录 {directory} 缺少字体文件：{", ".join(missing)}。'
            '请通过 --fonts-dir 指定包含这些字体的目录。'
        )
    for family, name in required:
        pdfmetrics.registerFont(TTFont(family, str(directory / name)))


def rectangle(pdf, x, y, width, height, fill, radius=0, stroke=None):
    pdf.setFillColor(fill)
    if stroke:
        pdf.setStrokeColor(stroke)
    if radius:
        pdf.roundRect(x, HEIGHT-y-height, width, height, radius, fill=1, stroke=bool(stroke))
    else:
        pdf.rect(x, HEIGHT-y-height, width, height, fill=1, stroke=bool(stroke))


def paragraph(pdf, value, x, y, width, size=10, *, bold=False, color=INK, measure=False):
    font = 'Strong' if bold else 'Text'
    main_glyphs = pdfmetrics.getFont(font).face.charWidths
    math_glyphs = pdfmetrics.getFont('Math').face.charWidths
    markup = ''.join(
        escape(char) if ord(char) in main_glyphs else
        f'<font name="{"Math" if ord(char) in math_glyphs else "Signs"}">{escape(char)}</font>'
        for char in value
    )
    style = ParagraphStyle('text', fontName=font, fontSize=size, leading=size*1.42,
                           textColor=color, wordWrap='CJK')
    block = Paragraph(markup, style)
    _, height = block.wrap(width, HEIGHT)
    if not measure:
        block.drawOn(pdf, x, HEIGHT-y-height)
    return height


def validate(data):
    def coordinates(values, length, label):
        if len(values) != length or any(type(v) not in (int, float) or not 0 <= v <= 100 for v in values):
            raise ValueError(f'{label} 的坐标须为 {length} 个 0 到 100 之间的数字')

    if not data['pages'] or not any(page['parts'] for page in data['pages']):
        raise ValueError('请至少填写一个原卷页和一个计分小问')
    for page_number, page in enumerate(data['pages'], 1):
        for part in page['parts']:
            label = f'原卷第 {page_number} 页 {part["label"]}'
            score, maximum, attempted = (part[key] for key in ('score', 'max', 'attempted'))
            if type(score) is not int or type(maximum) is not int or not 0 <= score <= maximum or maximum == 0:
                raise ValueError(f'{label} 的分值应为 0 ≤ score ≤ max，且 max 为正整数')
            if type(attempted) is not bool or (score and not attempted):
                raise ValueError(f'{label} 的 attempted 须为布尔值，有得分的小问须计为已作答')
            if part.get('stamp') is not None:
                coordinates(part['stamp'], 2, label)
            for correction in part.get('corrections', []):
                if 'underline' in correction:
                    coordinates(correction['underline'], 3, label)
                    if correction['underline'][0] >= correction['underline'][1]:
                        raise ValueError(f'{label} 的下划线起点须在终点左侧')
                if correction.get('text'):
                    coordinates(correction['at'], 2, label)


def totals(parts):
    attempted = [part for part in parts if part['attempted']]
    return (sum(part['score'] for part in parts), sum(part['max'] for part in parts),
            len(attempted), len(parts), sum(part['max'] for part in attempted))


def percentage(numerator, denominator):
    return f'{numerator/denominator:.1%}' if denominator else '—'


def footer(pdf, data, number):
    rectangle(pdf, MARGIN, HEIGHT-13*mm, CONTENT, 0.55, LINE)
    paragraph(pdf, f'{data["student"]}  /  {data["subject"]}', MARGIN, HEIGHT-10*mm,
              CONTENT-20*mm, size=8, color=MUTED)
    paragraph(pdf, f'{number:02d} / {len(data["pages"])+1:02d}', WIDTH-27*mm,
              HEIGHT-10*mm, 16*mm, size=8, color=MUTED)


def feedback(pdf, data):
    sections = defaultdict(list)
    for page in data['pages']:
        if page['parts']:
            sections[page['section']].extend(page['parts'])
    score, maximum, done, count, attempted_max = totals([p for parts in sections.values() for p in parts])
    row = paragraph(pdf, f'{data["student"]}  /  {data["subject"]}', MARGIN, 10*mm,
                    CONTENT, size=10, color=TEAL) + 13*mm
    row += paragraph(pdf, '作业反馈', MARGIN, row, CONTENT, size=24, bold=True) + 2*mm
    subtitle = '  ·  '.join(filter(None, (data['assignment'], data.get('date', ''), data.get('grade_note', ''))))
    row += paragraph(pdf, subtitle, MARGIN, row, CONTENT, color=MUTED) + 6*mm

    tiles = [
        ('完成率', percentage(done, count), f'{done}/{count} 个小问有作答'),
        ('正确率', percentage(score, attempted_max),
         f'已作答小问得分 {score}/{attempted_max}' if attempted_max else '已作答小问为 0'),
        ('作业得分', f'{score}/{maximum}', f'全卷得分率 {percentage(score, maximum)}'),
    ]
    gap = 6*mm
    tile_width = (CONTENT-2*gap)/3
    for index, (label, value, note) in enumerate(tiles):
        x = MARGIN+index*(tile_width+gap)
        text_x = x+4*mm
        text_width = tile_width-8*mm
        rectangle(pdf, x, row, tile_width, 35*mm, PAPER, 6)
        paragraph(pdf, label, text_x, row+3*mm, text_width, bold=True, color=TEAL)
        paragraph(pdf, value, text_x, row+10*mm, text_width, size=23, bold=True)
        paragraph(pdf, note, text_x, row+26*mm, text_width, size=9, color=MUTED)

    row += 43*mm
    row += paragraph(pdf, '分项结果', MARGIN, row, CONTENT, size=14, bold=True) + 3*mm
    columns = [(MARGIN, 49*mm), (63*mm, 47*mm), (112*mm, 60*mm), (174*mm, 58*mm)]
    for (x, width), text in zip(columns, ('练习范围', '完成率', '正确率（已作答得分）', '作业得分')):
        paragraph(pdf, text, x, row, width, bold=True, color=TEAL)
    row += 8*mm
    for section, parts in sections.items():
        earned, possible, answered, n, answered_max = totals(parts)
        values = (section, f'{answered}/{n} · {percentage(answered, n)}',
                  f'{earned}/{answered_max} · {percentage(earned, answered_max)}' if answered_max else '—',
                  f'{earned}/{possible}')
        rectangle(pdf, MARGIN, row, CONTENT, 0.55, LINE)
        heights = [paragraph(pdf, text, x, row+2*mm, width) for (x, width), text in zip(columns, values)]
        row += max(heights)+5*mm
    row += 2*mm
    row += paragraph(pdf, '完成率按小问统计。正确率为已作答小问得分除以这些小问的满分，含步骤分。',
                     MARGIN, row, CONTENT, size=9, color=MUTED) + 7*mm

    row += paragraph(pdf, '做得好的地方', MARGIN, row, CONTENT, size=14, bold=True) + 2*mm
    row += paragraph(pdf, data['strengths'], MARGIN, row, CONTENT, size=11) + 5*mm
    row += paragraph(pdf, '优先订正', MARGIN, row, CONTENT, size=14, bold=True) + 3*mm
    for priority in data['priorities']:
        label_height = paragraph(pdf, priority['topic'], 16*mm, row, 42*mm, size=10.5, bold=True, color=TEAL)
        note_height = paragraph(pdf, priority['advice'], 60*mm, row, WIDTH-72*mm, size=10.5)
        height = max(label_height, note_height)
        rectangle(pdf, MARGIN, row, 1.1*mm, height, TEAL)
        row += height+4*mm
    if row > HEIGHT-15*mm:
        raise ValueError('作业反馈超出首页，请合并分项或精简反馈文字')
    footer(pdf, data, 1)
    pdf.showPage()


def place_scan(pdf, image_path):
    left, top, frame_width, frame_height = MARGIN, 34*mm, 147*mm, 226*mm
    rectangle(pdf, left, top, frame_width, frame_height, white, stroke=LINE)
    with Image.open(image_path) as image:
        image = ImageOps.grayscale(ImageOps.exif_transpose(image))
        scale = min((frame_width-2)/image.width, (frame_height-2)/image.height)
        width, height = image.width*scale, image.height*scale
        left += (frame_width-width)/2
        top += (frame_height-height)/2
        pdf.drawImage(ImageReader(image), left, HEIGHT-top-height, width, height)
    return left, top, width, height


def mark_scan(pdf, parts, frame):
    left, top, width, height = frame

    def px(pct):
        return left+width*pct/100

    def py(pct):
        return top+height*pct/100

    for part in parts:
        symbol, color, tint = FULL if part['score'] == part['max'] else PARTIAL if part['score'] else ZERO
        if part.get('stamp') is not None:
            x, y = px(part['stamp'][0]), py(part['stamp'][1])
            label = f'{part["score"]}/{part["max"]}'
            badge_width = 17+pdfmetrics.stringWidth(label, 'Strong', 8.5)
            if x+badge_width > left+width or y-7 < top or y+7 > top+height:
                raise ValueError(f'{part["label"]} 的得分章超出原卷图片，请调整 stamp')
            rectangle(pdf, x, y-7, badge_width, 14, tint, 3)
            pdf.setFillColor(color)
            pdf.setFont('Signs', 9.5)
            pdf.drawString(x+3.5, HEIGHT-y-3, symbol)
            pdf.setFont('Strong', 8.5)
            pdf.drawString(x+13.5, HEIGHT-y-3, label)

        for correction in part.get('corrections', []):
            if 'underline' in correction:
                start, end, at = correction['underline']
                pdf.setStrokeColor(RED)
                pdf.setLineWidth(1.4)
                pdf.line(px(start), HEIGHT-py(at), px(end), HEIGHT-py(at))
            if correction.get('text'):
                x, y = px(correction['at'][0]), py(correction['at'][1])
                available = left+width-x-2
                if available < 1:
                    raise ValueError(f'{part["label"]} 的订正文字超出原卷图片，请调整 at')
                text_height = paragraph(pdf, correction['text'], x, y, available, size=8.5, bold=True, color=RED)
                if y+text_height > top+height:
                    raise ValueError(f'{part["label"]} 的订正文字超出原卷图片，请调整 at')


def annotated_page(pdf, data, page, image_path, number):
    paragraph(pdf, page['section'], MARGIN, 9*mm, 175*mm, size=9.5, color=TEAL)
    title_height = paragraph(pdf, page['title'], MARGIN, 16*mm, 180*mm, size=17, bold=True)
    if title_height > 17*mm:
        raise ValueError('卷面页标题过长，请精简 title')
    parts = page['parts']
    if parts:
        score, maximum, *_ = totals(parts)
        rectangle(pdf, WIDTH-43*mm, 13*mm, 31*mm, 12*mm, PAPER, 4)
        paragraph(pdf, f'{score}/{maximum} 分', WIDTH-40*mm, 15*mm, 27*mm,
                  size=13, bold=True, color=TEAL)
    mark_scan(pdf, parts, place_scan(pdf, image_path))

    comments = [part for part in parts if part.get('comment')]
    x, y, width = 165*mm, 45*mm, WIDTH-177*mm
    if comments:
        paragraph(pdf, '逐问批注', x, 35*mm, width, size=11, bold=True, color=TEAL)
    for part in comments:
        _, color, tint = FULL if part['score'] == part['max'] else PARTIAL if part['score'] else ZERO
        body = part['comment']
        text_height = paragraph(pdf, body, x+4*mm, y+11*mm, width-8*mm, size=10.5, measure=True)
        card_height = 14*mm+text_height
        if y+card_height > 260*mm:
            raise ValueError(f'{page["title"]} 的旁栏批注超出版面，请精简或把简短提示直接标在原卷上')
        rectangle(pdf, x, y, width, card_height, tint, 5)
        paragraph(pdf, f'{part["label"]}   {part["score"]}/{part["max"]}', x+4*mm, y+3*mm,
                  width-8*mm, size=11, bold=True, color=color)
        paragraph(pdf, body, x+4*mm, y+11*mm, width-8*mm, size=10.5)
        y += card_height+3*mm
    footer(pdf, data, number)
    pdf.showPage()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--pdf', type=Path, help='扫描 PDF 原卷（配合 --prepare-pages 使用）')
    parser.add_argument('--prepare-pages', type=Path, help='备图模式：拆页到 <dir>/pages/ 并生成 0–100% 坐标标尺图到 <dir>/grid_pages/')
    parser.add_argument('--no-grid', action='store_true', help='配合 --prepare-pages 使用，仅准备干净页面不绘制坐标网格')
    parser.add_argument('--data', type=Path, help='UTF-8 批改数据 JSON')
    parser.add_argument('--images-dir', type=Path, help='处理好的原卷图片目录')
    parser.add_argument('--out', type=Path, help='批改 PDF 路径')
    parser.add_argument('--fonts-dir', type=Path, default=Path(os.environ.get('WINDIR', 'C:/Windows'))/'Fonts')
    args = parser.parse_args()
    try:
        if args.prepare_pages:
            if bool(args.pdf) == bool(args.images_dir):
                raise ValueError('使用 --prepare-pages 时请提供 --pdf 或 --images-dir 中的一项')
            prepare_pages_cmd(args.pdf, args.images_dir, args.prepare_pages, no_grid=args.no_grid)
            return

        if not args.data or not args.images_dir or not args.out:
            raise ValueError('生成批改 PDF 时必须提供 --data、--images-dir 和 --out')

        data = json.loads(args.data.read_text(encoding='utf-8-sig'))
        validate(data)
        image_paths = [args.images_dir / page['image'] for page in data['pages']]
        if args.out.suffix.lower() != '.pdf' or args.out.resolve() in {p.resolve() for p in [args.data, *image_paths]}:
            raise ValueError('--out 须指定独立的 PDF 路径')
        register_fonts(args.fonts_dir)
        result = BytesIO()
        pdf = canvas.Canvas(result, pagesize=(WIDTH, HEIGHT), pageCompression=1)
        pdf.setTitle(f'{data["student"]} {data["assignment"]}作业批改')
        feedback(pdf, data)
        for number, (page, image_path) in enumerate(zip(data['pages'], image_paths), 2):
            annotated_page(pdf, data, page, image_path, number)
        pdf.save()
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(result.getvalue())
    except (KeyError, TypeError, ValueError, OSError, RuntimeError) as error:
        parser.exit(1, f'生成批改 PDF 失败：{error}\n')
    print(args.out)


if __name__ == '__main__':
    main()
