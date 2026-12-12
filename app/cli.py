"""命令行用法：

  python -m app.cli translate 合同.pdf --to en --base-url https://api.deepseek.com/v1 --api-key sk-xxx --model deepseek-chat
  python -m app.cli image2pdf 1.jpg 2.png -o 合并.pdf [--a4]
  python -m app.cli compress 大文件.pdf [--balanced]

翻译的接口参数也可通过环境变量提供：
  DOC_TOOLBOX_BASE_URL / DOC_TOOLBOX_API_KEY / DOC_TOOLBOX_MODEL
"""
import argparse
import os
import sys
from pathlib import Path

from . import engine, pdftools
from .translator import Translator, joiner_for, translate_units


def cmd_translate(args):
    src = Path(args.file)
    base_url = args.base_url or os.environ.get("DOC_TOOLBOX_BASE_URL", "")
    api_key = args.api_key or os.environ.get("DOC_TOOLBOX_API_KEY", "")
    model = args.model or os.environ.get("DOC_TOOLBOX_MODEL", "")
    if not base_url or not model:
        sys.exit("请提供 --base-url 与 --model（或设置环境变量 DOC_TOOLBOX_BASE_URL / DOC_TOOLBOX_MODEL）")
    units = engine.extract(src)
    if not units:
        sys.exit("没有提取到可翻译的文字（扫描版 PDF 暂不支持，需要 OCR）")
    total = sum(len(u["sentences"]) for u in units)
    print(f"提取完成：{len(units)} 个单元，共 {total} 句，开始逐句翻译…")
    translator = Translator(base_url, api_key, model)
    trans = translate_units(
        units, translator, args.to, args.source,
        progress=lambda d, t: print(f"\r已翻译 {d}/{t} 句", end="", flush=True),
    )
    print()
    font_file = ""
    if src.suffix.lower() == ".pdf":
        sample = "".join(t for ts in trans.values() for t in ts if t)
        if engine.needs_cjk_font(sample):
            font_file = engine.find_cjk_font()
            if not font_file:
                sys.exit("译文含中日韩文字但没找到 CJK 字体：把字体放进 fonts/ 或设置 DOC_TOOLBOX_FONT")
    out = Path(args.out) if args.out else src.with_name(f"{src.stem}-{args.to}{src.suffix}")
    engine.build(src, units, trans, out, font_file=font_file, joiner=joiner_for(args.to))
    print(f"完成：{out}（{out.stat().st_size} 字节）")


def cmd_image2pdf(args):
    out = Path(args.out) if args.out else Path("images.pdf")
    pdftools.images_to_pdf(args.files, out, page_size="a4" if args.a4 else "original")
    print(f"完成：{out}（{out.stat().st_size} 字节）")


def cmd_compress(args):
    src = Path(args.file)
    out = Path(args.out) if args.out else src.with_name(f"{src.stem}-compressed.pdf")
    info = pdftools.compress_pdf(src, out, mode="balanced" if args.balanced else "lossless")
    print(
        f"完成：{out}  {info['original_size']} → {info['result_size']} 字节"
        f"（减小 {info['saved_percent']}%）"
    )


def main():
    ap = argparse.ArgumentParser(description="文档工具箱：翻译 / 图片转 PDF / PDF 压缩")
    sub = ap.add_subparsers(dest="cmd", required=True)

    t = sub.add_parser("translate", help="翻译 PDF/DOCX/XLSX（逐句严谨翻译）")
    t.add_argument("file")
    t.add_argument("--to", required=True, help="目标语言代码，如 en / zh-CN / ja")
    t.add_argument("--source", default="auto", help="源语言代码，默认 auto 自动识别")
    t.add_argument("--base-url", default="", help="OpenAI 兼容接口地址")
    t.add_argument("--api-key", default="", help="API Key")
    t.add_argument("--model", default="", help="模型名")
    t.add_argument("-o", "--out", default="")
    t.set_defaults(func=cmd_translate)

    i = sub.add_parser("image2pdf", help="多图合并为 PDF（画质零损失）")
    i.add_argument("files", nargs="+")
    i.add_argument("--a4", action="store_true", help="A4 页面（默认原图尺寸）")
    i.add_argument("-o", "--out", default="")
    i.set_defaults(func=cmd_image2pdf)

    c = sub.add_parser("compress", help="压缩 PDF（默认无损，画质零损失）")
    c.add_argument("file")
    c.add_argument("--balanced", action="store_true", help="均衡压缩（图片适度重编码）")
    c.add_argument("-o", "--out", default="")
    c.set_defaults(func=cmd_compress)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
