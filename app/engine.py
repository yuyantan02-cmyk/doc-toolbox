"""文档翻译引擎：PDF / Word(.docx) / Excel(.xlsx)

流程：extract 提取可翻译单元（段落 / 单元格 / 文本块，并切成句子）
      → translator 逐句严谨翻译，产出 {unit_id: [句译文, ...]}
      → build 把译文回填，重建同格式文件（原文件只读，永不改动）

PDF：原位替换（遮盖原文块，在同一位置写入译文，字号自动适配），
     译文字体按实际用到的字符子集化后嵌入，避免文件膨胀。
DOCX：替换段落文本，保留首个 run 的格式与段落样式，表格逐格处理。
XLSX：只翻字符串单元格，数字与公式不动，样式保留。
"""
import os
import re
from pathlib import Path

# ---------------- 句级切分 ----------------

_ABBR = re.compile(r"\b(Mr|Mrs|Ms|Dr|Prof|Sr|Jr|St|vs|etc|No|Fig|approx|al)\.")
_DOT = "\uE000"  # 私用区占位符，保护缩写里的句点


def split_sentences(text: str):
    """把一段文字切成句子。中文按 。！？； 切，英文按 . ! ? 切并保护常见缩写与小数。"""
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    protected = _ABBR.sub(lambda m: m.group(1) + _DOT, text)
    protected = protected.replace("e.g.", "e" + _DOT + "g" + _DOT)
    protected = protected.replace("i.e.", "i" + _DOT + "e" + _DOT)
    protected = protected.replace("U.S.", "U" + _DOT + "S" + _DOT)
    # 在句末标点后切分（保留标点）；英文要求标点后是空格/引号/大写，避免切小数
    parts = re.split(
        r"(?<=[。！？；])\s*|(?<=[.!?])\s+(?=[\"'“”‘’(\[]?[A-Z0-9])|(?<=[.!?])\s*$",
        protected,
    )
    out = []
    for p in parts:
        if not p:
            continue
        s = p.replace(_DOT, ".").strip()
        if s:
            out.append(s)
    return out or [text]


def has_letters(text: str) -> bool:
    return bool(re.search(r"[A-Za-z\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]", text))


def needs_cjk_font(text: str) -> bool:
    """译文含中日韩文字时，PDF 回填需要 CJK 字体。"""
    return bool(re.search(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]", text))


# ---------------- 字体查找 ----------------

_SYSTEM_FONT_CANDIDATES = [
    # Linux（Docker 镜像装 fonts-noto-cjk 后在这里）
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
    # macOS
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
    # Windows
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/msyh.ttf",
    "C:/Windows/Fonts/simsun.ttc",
]


def find_cjk_font() -> str:
    """按顺序找可用的 CJK 字体：环境变量 → 项目 fonts/ 目录 → 系统字体。找不到返回空串。"""
    env = os.environ.get("DOC_TOOLBOX_FONT", "")
    if env and Path(env).exists():
        return env
    fonts_dir = Path(__file__).resolve().parent.parent / "fonts"
    if fonts_dir.is_dir():
        for f in sorted(fonts_dir.iterdir()):
            if f.suffix.lower() in (".ttf", ".otf", ".ttc"):
                return str(f)
    for cand in _SYSTEM_FONT_CANDIDATES:
        if Path(cand).exists():
            return cand
    return ""


# ---------------- PDF ----------------


def extract_pdf(path: Path):
    import pymupdf

    doc = pymupdf.open(path)
    units = []
    for pno, page in enumerate(doc):
        d = page.get_text("dict")
        for bno, block in enumerate(d["blocks"]):
            if block.get("type") != 0:
                continue
            lines, sizes, colors = [], [], []
            for line in block["lines"]:
                t = "".join(s["text"] for s in line["spans"]).strip()
                if t:
                    lines.append(t)
                sizes += [s["size"] for s in line["spans"]]
                colors += [(s["color"], len(s["text"])) for s in line["spans"] if s["text"].strip()]
            text = " ".join(lines).strip()
            text = re.sub(r"(\w)-\s+(\w)", r"\1\2", text)  # 去断词连字符
            if not text or not has_letters(text):
                continue
            units.append(
                {
                    "id": f"p{pno + 1}-b{bno}",
                    "kind": "pdf-block",
                    "page": pno,
                    "bbox": [round(x, 1) for x in block["bbox"]],
                    "font_size": round(sorted(sizes)[len(sizes) // 2], 1) if sizes else 11,
                    "color": max(colors, key=lambda cw: sum(w for c, w in colors if c == cw[0]))[0] if colors else 0,
                    "text": text,
                    "sentences": split_sentences(text),
                }
            )
    doc.close()
    return units


def _wrap_lines(text, font, size, width):
    """按给定字体/字号把文本折行，返回行数。CJK 按字折，拉丁按词折。"""
    if not text:
        return 0
    is_cjk = needs_cjk_font(text)
    tokens = list(text) if is_cjk else text.split(" ")
    sep = "" if is_cjk else " "
    lines, cur = 1, ""
    for tok in tokens:
        trial = tok if not cur else cur + sep + tok
        if font.text_length(trial, fontsize=size) <= width or not cur:
            cur = trial
        else:
            lines += 1
            cur = tok
    return lines


def _fit_size(text, font, width, height, start_size):
    """在 width×height 框内能放下文本的最大字号（不超过 start_size，下限 6）。
    行高按字体真实 metrics 算（CJK 字体约 1.72 倍字号，用 1.25 会误判放得下）。"""
    try:
        line_factor = font.ascender - font.descender
    except Exception:
        line_factor = 1.75
    line_factor = max(line_factor, 1.3)
    size = float(start_size)
    while size >= 6:
        lines = _wrap_lines(text, font, size, width)
        if lines * size * line_factor <= height + 1:
            return size
        size -= 0.5
    return 6.0


def _subset_font(font_file: str, chars: str) -> str:
    """把字体子集化到译文实际用到的字符，返回临时字体路径（避免整字体嵌入导致文件膨胀）。"""
    import tempfile

    from fontTools import subset

    opts = subset.Options()
    opts.layout_features = ["*"]
    opts.name_IDs = ["*"]
    opts.notdef_outline = True
    # 必须保留原始 glyph ID：否则字符多时 PyMuPDF 渲染出乱码字形（提取却正常）
    opts.retain_gids = True
    # TTC 字体集合（如 Windows 微软雅黑 msyh.ttc、Linux Noto CJK）必须指定字面序号，
    # 优先选简体中文（SC / YaHei）字面，否则取第一个
    if font_file.lower().endswith(".ttc"):
        import tempfile as _tf

        from fontTools.ttLib import TTCollection

        ttc = TTCollection(font_file, lazy=True)
        font_number = 0
        for i, face in enumerate(ttc.fonts):
            names = " ".join(
                str(n) for n in face["name"].names if n.nameID in (1, 4, 16)
            )
            if any(k in names for k in (" SC", "Simplified", "YaHei", "PingFang SC")):
                font_number = i
                break
        ttc.close()
        # fontTools subset 不支持直接传字面序号，先把选中的字面抽成单字体临时文件
        face = TTCollection(font_file).fonts[font_number]
        fd, single = _tf.mkstemp(suffix=".ttf")
        os.close(fd)
        face.save(single)
        font_file = single
    f = subset.load_font(font_file, opts)
    ss = subset.Subsetter(opts)
    ss.populate(text=chars)
    ss.subset(f)
    fd, tmp = tempfile.mkstemp(suffix=".ttf")
    os.close(fd)
    f.save(tmp)
    return tmp


def build_pdf(src: Path, units, trans, out: Path, font_file: str, joiner: str):
    import pymupdf

    doc = pymupdf.open(src)
    if font_file:
        all_text = "".join(
            _translation_text(trans.get(u["id"]), joiner) or "" for u in units
        )
        font_file = _subset_font(font_file, all_text)
    font = pymupdf.Font(fontfile=font_file) if font_file else None
    by_page = {}
    for u in units:
        t = _translation_text(trans.get(u["id"]), joiner)
        if t:
            by_page.setdefault(u["page"], []).append((u, t))
    for pno, items in by_page.items():
        page = doc[pno]
        for u, _ in items:  # 先全部遮盖原文（不填色，保留原背景）
            page.add_redact_annot(pymupdf.Rect(u["bbox"]), fill=False)
        page.apply_redactions()
        for u, t in items:  # 再在原位置写译文
            rect = pymupdf.Rect(u["bbox"])
            # 框略放大一点，给译文留呼吸空间（不越页边）
            rect.x1 = min(rect.x1 + 6, page.rect.x1 - 24)
            rect.y1 = min(rect.y1 + 4, page.rect.y1 - 24)
            c = u.get("color", 0)
            color = ((c >> 16 & 255) / 255, (c >> 8 & 255) / 255, (c & 255) / 255)
            if font is not None:
                size = _fit_size(t, font, rect.width, rect.height, u["font_size"])
                if size < u["font_size"] * 0.8:
                    # 向下扩展框高（最多借 36pt，不越页边），保住可读字号
                    rect.y1 = min(rect.y1 + 36, page.rect.y1 - 24)
                    size = _fit_size(t, font, rect.width, rect.height, u["font_size"])
                # insert_textbox 放不下时不写任何字并返回负数，缩小重试兜底
                while size >= 6:
                    rc = page.insert_textbox(
                        rect, t, fontsize=size, fontname="cjk", fontfile=font_file,
                        align=0, color=color,
                    )
                    if rc >= 0:
                        break
                    size -= 0.5
            else:
                page.insert_textbox(rect, t, fontsize=u["font_size"], fontname="helv",
                                    align=0, color=color)
    doc.save(out, garbage=4, deflate=True)
    doc.close()


# ---------------- DOCX ----------------


def _docx_paragraphs(doc):
    """产出 (unit_id, paragraph) —— 正文段落 + 表格单元格段落。"""
    for i, p in enumerate(doc.paragraphs):
        yield f"para-{i}", p
    for ti, table in enumerate(doc.tables):
        for ri, row in enumerate(table.rows):
            for ci, cell in enumerate(row.cells):
                for pi, p in enumerate(cell.paragraphs):
                    yield f"tbl{ti}-r{ri}c{ci}-p{pi}", p


def extract_docx(path: Path):
    from docx import Document

    doc = Document(path)
    units = []
    for uid, p in _docx_paragraphs(doc):
        text = p.text.strip()
        if not text or not has_letters(text):
            continue
        units.append(
            {
                "id": uid,
                "kind": "docx-para",
                "style": p.style.name if p.style else "",
                "text": text,
                "sentences": split_sentences(text),
            }
        )
    return units


def build_docx(src: Path, units, trans, out: Path, joiner: str):
    from docx import Document

    doc = Document(src)
    for uid, p in _docx_paragraphs(doc):
        t = _translation_text(trans.get(uid), joiner)
        if not t:
            continue
        if p.runs:
            p.runs[0].text = t  # 保留首个 run 的格式（字体/加粗/字号）
            for r in p.runs[1:]:
                r.text = ""
        else:
            p.add_run(t)
    doc.save(out)


# ---------------- XLSX ----------------


def extract_xlsx(path: Path):
    from openpyxl import load_workbook

    wb = load_workbook(path)
    units = []
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                v = cell.value
                if not isinstance(v, str) or cell.data_type == "f":
                    continue  # 只翻字符串单元格，数字/公式不动
                text = v.strip()
                if not text or not has_letters(text):
                    continue
                units.append(
                    {
                        "id": f"{ws.title}!{cell.coordinate}",
                        "kind": "xlsx-cell",
                        "sheet": ws.title,
                        "cell": cell.coordinate,
                        "text": text,
                        "sentences": split_sentences(text),
                    }
                )
    return units


def build_xlsx(src: Path, units, trans, out: Path, joiner: str):
    from openpyxl import load_workbook

    wb = load_workbook(src)
    for u in units:
        t = _translation_text(trans.get(u["id"]), joiner)
        if t:
            wb[u["sheet"]][u["cell"]] = t  # 只改值，样式/列宽/公式原样保留
    wb.save(out)


# ---------------- 通用 ----------------


def _translation_text(value, joiner: str):
    if value is None:
        return None
    if isinstance(value, list):
        return joiner.join(str(x) for x in value)
    return str(value)


EXTRACTORS = {".pdf": extract_pdf, ".docx": extract_docx, ".xlsx": extract_xlsx}
SUPPORTED_EXTS = tuple(EXTRACTORS.keys())


def extract(path) -> list:
    path = Path(path)
    ext = path.suffix.lower()
    if ext not in EXTRACTORS:
        raise ValueError(f"不支持的格式：{ext}（支持 .pdf / .docx / .xlsx）")
    return EXTRACTORS[ext](path)


def build(src, units, trans, out, font_file: str = "", joiner: str = "") -> Path:
    src, out = Path(src), Path(out)
    ext = src.suffix.lower()
    if ext == ".pdf":
        build_pdf(src, units, trans, out, font_file, joiner)
    elif ext == ".docx":
        build_docx(src, units, trans, out, joiner)
    elif ext == ".xlsx":
        build_xlsx(src, units, trans, out, joiner)
    else:
        raise ValueError(f"不支持的格式：{ext}")
    return out
