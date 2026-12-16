#!/usr/bin/env python3
"""冒烟测试：用本地模拟的 OpenAI 兼容接口跑通全流程。

  python tests/smoke_test.py

覆盖：逐句翻译（DOCX/XLSX/PDF 回填）、图片转 PDF、无损压缩图片逐字节不变、
      扫描 PDF 四滤镜叠加、PDF 合并页序、
      FastAPI 接口（meta / translate / image2pdf / scan / merge / compress / download）。
"""
import json
import re
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
# Windows 控制台默认编码可能不是 UTF-8，中文/emoji 输出会报错，先统一
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

TMP = Path(tempfile.mkdtemp(prefix="doc-toolbox-test-"))
PASS = []


def check(name, cond):
    PASS.append((name, bool(cond)))
    print(("✅ " if cond else "❌ ") + name)
    if not cond:
        raise AssertionError(name)


# ---------- 模拟翻译接口：把每句变成「译文：<原句>」 ----------
class MockHandler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        user = body["messages"][-1]["content"]
        lines = []
        for line in user.splitlines():
            m = re.match(r"^\s*(\d+)[.、)]\s*(.*)$", line)
            if m:
                lines.append(f"{m.group(1)}. 译文：{m.group(2)}")
        resp = {"choices": [{"message": {"content": "\n".join(lines)}}]}
        data = json.dumps(resp, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


server = HTTPServer(("127.0.0.1", 0), MockHandler)
threading.Thread(target=server.serve_forever, daemon=True).start()
MOCK_URL = f"http://127.0.0.1:{server.server_address[1]}/v1"

from app import engine, pdftools  # noqa: E402
from app.translator import Translator, translate_units  # noqa: E402

translator = Translator(MOCK_URL, "test-key", "mock-model")

# ---------- 1. DOCX 翻译 ----------
from docx import Document  # noqa: E402

docx_path = TMP / "sample.docx"
doc = Document()
doc.add_heading("Service Agreement", level=1)
doc.add_paragraph("This agreement is signed in Beijing. It takes effect on Jan 1, 2026.")
table = doc.add_table(rows=1, cols=2)
table.rows[0].cells[0].text = "Product"
table.rows[0].cells[1].text = "Smart Glasses"
doc.save(docx_path)

units = engine.extract(docx_path)
trans = translate_units(units, translator, "zh-CN")
out_docx = TMP / "sample-zh.docx"
engine.build(docx_path, units, trans, out_docx, joiner="")
check("DOCX 提取到段落+表格单元", len(units) >= 4)
check("DOCX 译文回填", "译文" in Document(out_docx).paragraphs[0].text)

# ---------- 2. XLSX 翻译（公式不动） ----------
from openpyxl import Workbook, load_workbook  # noqa: E402

xlsx_path = TMP / "sample.xlsx"
wb = Workbook()
ws = wb.active
ws["A1"], ws["B1"], ws["C1"] = "Item", "Price", "Qty"
ws["A2"], ws["B2"], ws["C2"] = "Glasses", 100, 3
ws["D2"] = "=B2*C2"
wb.save(xlsx_path)

units = engine.extract(xlsx_path)
trans = translate_units(units, translator, "zh-CN")
out_xlsx = TMP / "sample-zh.xlsx"
engine.build(xlsx_path, units, trans, out_xlsx, joiner="")
wb2 = load_workbook(out_xlsx)
check("XLSX 表头已翻译", "译文" in str(wb2.active["A1"].value))
check("XLSX 公式保留", wb2.active["D2"].value == "=B2*C2")
check("XLSX 数字保留", wb2.active["B2"].value == 100)

# ---------- 3. 图片转 PDF + 无损压缩 ----------
from PIL import Image  # noqa: E402

img1, img2 = TMP / "a.jpg", TMP / "b.png"
Image.linear_gradient("L").resize((800, 600)).convert("RGB").save(img1, quality=92)
Image.new("RGB", (400, 400), (70, 120, 200)).save(img2)
pdf_path = TMP / "images.pdf"
pdftools.images_to_pdf([img1, img2], pdf_path, page_size="original")

import pymupdf  # noqa: E402

check("图片转 PDF 页数正确", pymupdf.open(pdf_path).page_count == 2)

compressed = TMP / "images-compressed.pdf"
info = pdftools.compress_pdf(pdf_path, compressed, mode="lossless")


def image_bytes(path):
    d = pymupdf.open(path)
    return [d.extract_image(im[0])["image"] for p in d for im in p.get_images(full=True)]


check("无损压缩图片逐字节不变", image_bytes(pdf_path) == image_bytes(compressed))
check("压缩结果不比原文件大", info["result_size"] <= info["original_size"])

# ---------- 4. PDF 翻译回填（拉丁目标语言，无需 CJK 字体） ----------
src_pdf = TMP / "doc.pdf"
d = pymupdf.open()
page = d.new_page(width=595, height=842)
page.insert_text((72, 100), "Hello world. This is a test document.", fontsize=12)
d.save(src_pdf)
d.close()
units = engine.extract(src_pdf)
trans = translate_units(units, translator, "zh-CN")
out_pdf = TMP / "doc-zh.pdf"
font = engine.find_cjk_font()
if font:
    engine.build(src_pdf, units, trans, out_pdf, font_file=font, joiner="")
    check("PDF 中文译文回填可提取", "译文" in pymupdf.open(out_pdf)[0].get_text())
else:
    print("⏭️  未找到 CJK 字体，跳过 PDF 中文回填检查（把字体放进 fonts/ 后重跑）")

# ---------- 5. FastAPI 接口 ----------
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)
meta = client.get("/api/meta").json()
check("接口 /api/meta 语言与预设", len(meta["languages"]) >= 100 and len(meta["providers"]) >= 7)

r = client.post(
    "/api/compress",
    files={"file": ("images.pdf", pdf_path.read_bytes(), "application/pdf")},
    data={"mode": "lossless"},
)
job = r.json()
check("接口 /api/compress 完成", job["status"] == "done" and job["saved_percent"] is not None)
dl = client.get(f"/api/jobs/{job['id']}/download")
check("接口 下载压缩结果", dl.status_code == 200 and len(dl.content) > 0)

r = client.post(
    "/api/image2pdf",
    files=[
        ("files", ("a.jpg", img1.read_bytes(), "image/jpeg")),
        ("files", ("b.png", img2.read_bytes(), "image/png")),
    ],
    data={"page_size": "a4"},
)
check("接口 /api/image2pdf 完成", r.json()["status"] == "done")

r = client.post(
    "/api/translate",
    files={"file": ("sample.docx", docx_path.read_bytes(),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    data={"target_lang": "zh-CN", "source_lang": "auto",
          "base_url": MOCK_URL, "api_key": "test", "model": "mock-model"},
)
job = r.json()
for _ in range(50):
    job = client.get(f"/api/jobs/{job['id']}").json()
    if job["status"] != "processing":
        break
    time.sleep(0.2)
check("接口 /api/translate 完成", job["status"] == "done" and job["sentence_count"] > 0)
dl = client.get(f"/api/jobs/{job['id']}/download")
check("接口 下载译文", dl.status_code == 200 and len(dl.content) > 0)

# ---------- 6. 扫描 PDF（四滤镜叠加）+ PDF 合并 ----------
scan_img = TMP / "photo.jpg"
photo = Image.new("RGB", (600, 800), (205, 205, 200))
for y in range(120, 700, 60):
    for x in range(60, 540):
        for dy in range(14):
            photo.putpixel((x, y + dy), (60, 60, 60))
photo.save(scan_img, quality=92)
scan_pdf = TMP / "scan.pdf"
pdftools.scan_to_pdf([scan_img, scan_img], scan_pdf,
                     filters=["contrast", "grayscale", "bw", "sharpen"], page_size="a4")
check("扫描 PDF 四滤镜叠加生成 2 页", pymupdf.open(scan_pdf).page_count == 2)
enhanced = TMP / "enhanced.png"
pdftools.enhance_scan_image(scan_img, enhanced, ["contrast", "bw"])
hist = Image.open(enhanced).convert("L").histogram()
check("黑白强化后只有黑白两色", all(hist[i] == 0 for i in range(1, 255)))

def text_pdf(path, text, pages=1):
    d = pymupdf.open()
    for i in range(pages):
        pg = d.new_page(width=595, height=842)
        pg.insert_text((72, 100), f"{text} page {i + 1}", fontsize=14)
    d.save(path); d.close()

pa, pb, pc = TMP / "m-a.pdf", TMP / "m-b.pdf", TMP / "m-c.pdf"
text_pdf(pa, "Alpha", 2); text_pdf(pb, "Bravo", 1); text_pdf(pc, "Charlie", 3)
merged = TMP / "merged.pdf"
info = pdftools.merge_pdfs([pa, pb, pc], merged)
mdoc = pymupdf.open(merged)
check("PDF 合并总页数 2+1+3=6", info["page_count"] == 6 and mdoc.page_count == 6)
check("PDF 合并页序正确",
      "Alpha" in mdoc[0].get_text() and "Bravo" in mdoc[2].get_text()
      and "Charlie" in mdoc[5].get_text())

r = client.post(
    "/api/scan",
    files=[("files", ("photo.jpg", scan_img.read_bytes(), "image/jpeg"))],
    data={"filters": "contrast,bw,sharpen", "page_size": "a4"},
)
job = r.json()
check("接口 /api/scan 滤镜叠加完成", job["status"] == "done" and "黑白强化" in job["message"])
dl = client.get(f"/api/jobs/{job['id']}/download")
check("接口 下载扫描 PDF", dl.status_code == 200 and dl.content[:4] == b"%PDF")

r = client.post("/api/scan",
                files=[("files", ("photo.jpg", scan_img.read_bytes(), "image/jpeg"))],
                data={"filters": "nope", "page_size": "a4"})
check("接口 /api/scan 未知滤镜报错", r.status_code == 400)

r = client.post(
    "/api/merge",
    files=[("files", ("m-a.pdf", pa.read_bytes(), "application/pdf")),
           ("files", ("m-b.pdf", pb.read_bytes(), "application/pdf"))],
)
job = r.json()
check("接口 /api/merge 完成", job["status"] == "done" and "共 3 页" in job["message"])

r = client.post("/api/merge",
                files=[("files", ("m-a.pdf", pa.read_bytes(), "application/pdf"))])
check("接口 /api/merge 只传 1 个报错", r.status_code == 400 and "至少" in r.json()["detail"])

r = client.get("/api/check-update")
d = r.json()
check("接口 /api/check-update 结构完整（无网容忍 has_update=false）",
      r.status_code == 200 and d["current"] == "1.1.0"
      and isinstance(d["has_update"], bool) and "latest" in d and "url" in d)

print(f"\n全部 {len(PASS)} 项检查通过 ✅  测试文件在 {TMP}")
