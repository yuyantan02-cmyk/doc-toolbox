"""PDF 工具：图片转 PDF、PDF 压缩（无损 / 均衡）。

图片转 PDF：JPEG 原样嵌入（不重新编码），PNG 无损嵌入，画质零损失。
无损压缩：不降低图片分辨率、不有损重编码图片，只清理冗余对象、
          优化流压缩、子集化字体 —— 图片数据逐字节不变，绝不变马赛克。
          能压多少取决于原文件本身；已优化过的文件降幅较小。
均衡压缩：图片适度重编码（JPEG 质量 85、上限 200 DPI），体积更小，
          画质轻微影响、肉眼基本看不出。用户主动选择才用。
"""
from pathlib import Path

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp")

A4 = (595.28, 841.89)  # pt


def images_to_pdf(image_paths, out, page_size: str = "original") -> Path:
    """多图合并为一个 PDF，每图一页。

    page_size: "original" 页面与图片同尺寸（96 DPI 换算）；
               "a4" A4 页面，图片等比缩放居中、留边距。
    """
    import pymupdf

    doc = pymupdf.open()
    for img_path in image_paths:
        pix = pymupdf.Pixmap(str(img_path))
        w_px, h_px = pix.width, pix.height
        if page_size == "a4":
            pw, ph = A4
            if w_px > h_px:  # 横图用横向 A4
                pw, ph = ph, pw
            margin = 36
            scale = min((pw - 2 * margin) / w_px, (ph - 2 * margin) / h_px)
            dw, dh = w_px * scale, h_px * scale
            x0, y0 = (pw - dw) / 2, (ph - dh) / 2
            page = doc.new_page(width=pw, height=ph)
            page.insert_image(pymupdf.Rect(x0, y0, x0 + dw, y0 + dh), filename=str(img_path))
        else:
            # 96 DPI：1 px = 0.75 pt
            pw, ph = w_px * 0.75, h_px * 0.75
            page = doc.new_page(width=pw, height=ph)
            page.insert_image(page.rect, filename=str(img_path))
    out = Path(out)
    doc.save(out, garbage=4, deflate=True)
    doc.close()
    return out


def compress_pdf(src, out, mode: str = "lossless") -> dict:
    """压缩 PDF，返回 {original_size, result_size, saved_percent}。

    若压缩后不比原文件小，则直接复制原文件（保证结果永不比原文件大）。
    """
    import shutil

    import pymupdf

    src, out = Path(src), Path(out)
    original_size = src.stat().st_size
    doc = pymupdf.open(src)
    if mode == "balanced":
        # 图片重编码：上限 200 DPI、JPEG 质量 85
        try:
            doc.rewrite_images(dpi_target=200, quality=85)
        except Exception:
            pass  # 个别图片处理失败时跳过，继续其余优化
    # 无损部分（两种模式都做）：子集化字体 + 清理冗余 + 流压缩，图片不重编码
    try:
        doc.subset_fonts()
    except Exception:
        pass
    doc.save(out, garbage=4, deflate=True, deflate_images=False, deflate_fonts=True, clean=True)
    doc.close()

    result_size = out.stat().st_size
    if result_size >= original_size:
        shutil.copyfile(src, out)
        result_size = original_size
    saved = 0.0
    if original_size > 0:
        saved = round((1 - result_size / original_size) * 100, 1)
    return {
        "original_size": original_size,
        "result_size": result_size,
        "saved_percent": saved,
    }
