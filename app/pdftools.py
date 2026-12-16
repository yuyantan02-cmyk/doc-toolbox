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


# 扫描增强四滤镜（可叠加，固定顺序依次应用；参数与文档工具箱界面
# 实时预览 client/src/scanFilters.ts 完全一致，预览即最终效果）：
#   contrast  对比增强：色阶拉伸（黑点 30 / 白点 210），去灰底、字更黑
#   grayscale 灰度提升：转灰度（0.299/0.587/0.114）后 ×1.12+8 提亮
#   bw        黑白强化：Otsu 自适应阈值（钳制 100–210）二值化
#   sharpen   边缘锐化：3×3 锐化卷积（强度 0.7）
SCAN_FILTER_ORDER = ("contrast", "grayscale", "bw", "sharpen")


def enhance_scan_image(src, out, filters) -> Path:
    """对单张照片依次应用已选滤镜（叠加），保存为增强图。"""
    import numpy as np
    from PIL import Image, ImageOps

    selected = [f for f in SCAN_FILTER_ORDER if f in (filters or [])]
    img = Image.open(src)
    img = ImageOps.exif_transpose(img).convert("RGB")
    arr = np.asarray(img).astype(np.float32)

    for name in selected:
        if name == "contrast":
            arr = np.clip((arr - 30.0) * (255.0 / (210.0 - 30.0)), 0, 255)
        elif name == "grayscale":
            gray = arr @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
            gray = np.clip(gray * 1.12 + 8.0, 0, 255)
            arr = np.stack([gray] * 3, axis=-1)
        elif name == "bw":
            gray = arr @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
            hist = np.bincount(
                np.clip(np.round(gray), 0, 255).astype(np.int64).ravel(),
                minlength=256,
            ).astype(np.float64)
            total = hist.sum()
            levels = np.arange(256, dtype=np.float64)
            weight_bg = np.cumsum(hist)
            weight_fg = total - weight_bg
            sum_total = (levels * hist).sum()
            sum_bg = np.cumsum(levels * hist)
            with np.errstate(divide="ignore", invalid="ignore"):
                mean_bg = np.where(weight_bg > 0, sum_bg / np.maximum(weight_bg, 1), 0)
                mean_fg = np.where(
                    weight_fg > 0, (sum_total - sum_bg) / np.maximum(weight_fg, 1), 0
                )
                between = weight_bg * weight_fg * (mean_bg - mean_fg) ** 2
            between[(weight_bg == 0) | (weight_fg == 0)] = 0
            threshold = float(np.clip(int(np.argmax(between)), 100, 210))
            v = np.where(gray > threshold, 255.0, 0.0)
            arr = np.stack([v] * 3, axis=-1)
        elif name == "sharpen":
            strength = 0.7
            padded = np.pad(arr, ((1, 1), (1, 1), (0, 0)), mode="edge")
            neighbours = (
                padded[:-2, 1:-1]
                + padded[2:, 1:-1]
                + padded[1:-1, :-2]
                + padded[1:-1, 2:]
            )
            arr = np.clip(arr * (1 + 4 * strength) - strength * neighbours, 0, 255)

    out = Path(out)
    result = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    if out.suffix.lower() in (".jpg", ".jpeg"):
        result.save(out, quality=92)
    else:
        result.save(out)
    return out


def scan_to_pdf(image_paths, out, filters=None, page_size: str = "a4") -> Path:
    """多张照片先扫描增强（滤镜可叠加），再合成一个 PDF，每张一页。

    filters 为空时不做增强、原图合成。黑白强化后存 PNG 保笔画锐利，
    其余存 JPEG 质量 92。
    """
    import tempfile

    filters = list(filters or [])
    ext = ".png" if "bw" in filters else ".jpg"
    with tempfile.TemporaryDirectory() as tmp:
        enhanced = []
        for i, img_path in enumerate(image_paths):
            if filters:
                target = Path(tmp) / f"scan-{i:03d}{ext}"
                enhance_scan_image(img_path, target, filters)
                enhanced.append(target)
            else:
                enhanced.append(Path(img_path))
        return images_to_pdf(enhanced, out, page_size=page_size)


def merge_pdfs(pdf_paths, out) -> dict:
    """多个 PDF 按给定顺序合并成一个，页面内容原样保留。

    返回 {file_count, page_count}。某个文件加密/损坏时抛 ValueError，
    消息里带文件名，方便上层如实告诉用户卡在哪个文件。
    """
    import pymupdf

    doc = pymupdf.open()
    page_count = 0
    for pdf_path in pdf_paths:
        try:
            src = pymupdf.open(pdf_path)
        except Exception as exc:
            doc.close()
            raise ValueError(f"「{Path(pdf_path).name}」打不开，可能已损坏：{exc}") from exc
        if src.needs_pass:
            src.close()
            doc.close()
            raise ValueError(
                f"「{Path(pdf_path).name}」有密码保护，无法合并，请去除密码后重试"
            )
        doc.insert_pdf(src)
        page_count += src.page_count
        src.close()
    out = Path(out)
    doc.save(out, garbage=4, deflate=True)
    doc.close()
    return {"file_count": len(pdf_paths), "page_count": page_count}
