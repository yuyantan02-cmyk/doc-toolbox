"""文档工具箱后端：文档翻译 / 图片转 PDF / 扫描 PDF / PDF 合并 / PDF 压缩。

本地运行，文件只在本机处理；翻译时原文句子发送到你自己配置的
大模型接口（API Key 只经本机后端转发，不落盘存储）。
"""
import os
import platform
import shutil
import tempfile
import threading
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import engine, pdftools
from .translator import LANGUAGES, PROVIDER_PRESETS, Translator, joiner_for, translate_units

BASE_DIR = Path(__file__).resolve().parent.parent
WORK_DIR = Path(tempfile.gettempdir()) / "doc-toolbox-jobs"
WORK_DIR.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD = 70 * 1024 * 1024  # 图片全部合计上限 70MB（单张亦不超过此数）
MAX_TRANSLATE_UPLOAD = 70 * 1024 * 1024  # 文档翻译单文件上限 70MB
MAX_COMPRESS_UPLOAD = 70 * 1024 * 1024  # PDF 压缩单文件上限 70MB
MAX_SCAN_UPLOAD = 70 * 1024 * 1024  # 扫描 PDF 全部照片合计上限 70MB
MAX_MERGE_UPLOAD = 70 * 1024 * 1024  # PDF 合并全部文件合计上限 70MB

VERSION = "1.1.0"
RELEASES_API = "https://api.github.com/repos/yuyantan02-cmyk/doc-toolbox/releases/latest"
RELEASES_URL = "https://github.com/yuyantan02-cmyk/doc-toolbox/releases/latest"

app = FastAPI(title="文档工具箱", version=VERSION)

# 内存任务表：{job_id: {...}}（本地单机工具，重启即清空）
JOBS = {}
LOCK = threading.Lock()


def _new_job(kind: str, filename: str) -> dict:
    job = {
        "id": uuid.uuid4().hex[:12],
        "kind": kind,
        "filename": filename,
        "status": "processing",  # processing / done / failed
        "progress": 0,
        "message": "",
        "result_name": "",
        "result_path": "",
        "original_size": 0,
        "result_size": 0,
        "saved_percent": None,
        "sentence_count": None,
    }
    with LOCK:
        JOBS[job["id"]] = job
    return job


def _save_upload(upload: UploadFile, dest_dir: Path, max_size: int = MAX_UPLOAD) -> Path:
    dest = dest_dir / Path(upload.filename or "file").name
    size = 0
    with open(dest, "wb") as f:
        while True:
            chunk = upload.file.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > max_size:
                f.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(413, f"文件超过 {max_size // 1048576}MB 上限")
            f.write(chunk)
    return dest


def _public(job: dict) -> dict:
    return {k: v for k, v in job.items() if k != "result_path"}


def _total_ram_gb() -> float | None:
    try:
        if platform.system() == "Windows":
            import ctypes

            class _MemStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MemStatus()
            stat.dwLength = ctypes.sizeof(_MemStatus)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            return round(stat.ullTotalPhys / 1073741824, 1)
        return round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1073741824, 1)
    except Exception:
        return None


# 本地模型推荐档位：(最低内存GB, 模型, 模型大小, 说明)
_MODEL_TIERS = [
    (28, "qwen2.5:14b", "约 9GB", "质量接近云端中等模型"),
    (14, "qwen2.5:7b", "约 4.7GB", "推荐档，翻译质量可用"),
    (7, "qwen2.5:3b", "约 1.9GB", "能翻，质量一般"),
    (0, "qwen2.5:1.5b", "约 1GB", "仅勉强可用，建议改用云端 API Key"),
]


@app.get("/api/system-info")
def system_info():
    """检测本机配置，推荐本地模型档位，并探测 Ollama 是否在运行。"""
    ram = _total_ram_gb()
    tier = next((t for t in _MODEL_TIERS if ram is None or ram >= t[0]), _MODEL_TIERS[-1])
    ollama = {"running": False, "models": []}
    try:
        import httpx

        r = httpx.get("http://127.0.0.1:11434/api/tags", timeout=1.5, trust_env=False)
        if r.status_code == 200:
            ollama["running"] = True
            ollama["models"] = [m.get("name", "") for m in r.json().get("models", [])]
    except Exception:
        pass
    return {
        "os": platform.system(),
        "ram_gb": ram,
        "cpu_count": os.cpu_count(),
        "recommended_model": tier[1],
        "model_size": tier[2],
        "model_note": tier[3],
        "ollama": ollama,
        "recommended_installed": any(
            m == tier[1] or m.startswith(tier[1] + ":") or tier[1] in m
            for m in ollama["models"]
        ),
    }



def _version_tuple(v: str):
    try:
        return tuple(int(x) for x in v.strip().lstrip("vV").split("."))
    except Exception:
        return (0,)


@app.get("/api/check-update")
def check_update():
    """查 GitHub 最新 Release，有新版才提醒；无网/失败一律当作无更新，不报错。"""
    result = {"current": VERSION, "latest": VERSION, "has_update": False, "url": RELEASES_URL}
    try:
        import httpx

        r = httpx.get(RELEASES_API, timeout=5,
                      headers={"Accept": "application/vnd.github+json",
                               "User-Agent": "doc-toolbox"})
        if r.status_code == 200:
            tag = str(r.json().get("tag_name") or "").strip()
            latest = tag.lstrip("vV")
            if latest:
                result["latest"] = latest
                result["has_update"] = _version_tuple(latest) > _version_tuple(VERSION)
                result["url"] = r.json().get("html_url") or RELEASES_URL
    except Exception:
        pass
    return result

@app.get("/api/meta")
def meta():
    return {
        "languages": [
            {"code": code, "native": native, "zh": zh, "group": group}
            for code, native, zh, group in LANGUAGES
        ],
        "providers": PROVIDER_PRESETS,
        "cjk_font_found": bool(engine.find_cjk_font()),
    }


@app.post("/api/translate")
def translate(
    file: UploadFile = File(...),
    target_lang: str = Form(...),
    source_lang: str = Form("auto"),
    base_url: str = Form(...),
    api_key: str = Form(""),
    model: str = Form(...),
):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in engine.SUPPORTED_EXTS:
        raise HTTPException(400, f"不支持的格式：{ext}（支持 PDF / Word .docx / Excel .xlsx）")
    job = _new_job("translate", file.filename or "document")
    job_dir = WORK_DIR / job["id"]
    job_dir.mkdir(parents=True, exist_ok=True)
    src = _save_upload(file, job_dir, max_size=MAX_TRANSLATE_UPLOAD)
    job["original_size"] = src.stat().st_size

    def run():
        try:
            units = engine.extract(src)
            if not units:
                raise ValueError("没有提取到可翻译的文字（扫描版 PDF 暂不支持，需要 OCR）")
            job["sentence_count"] = sum(len(u["sentences"]) for u in units)
            translator = Translator(base_url, api_key, model)

            def on_progress(done, total):
                job["progress"] = int(done * 100 / total) if total else 100
                job["message"] = f"已翻译 {done}/{total} 句"

            trans = translate_units(
                units, translator, target_lang, source_lang, progress=on_progress
            )
            font_file = ""
            if ext == ".pdf":
                sample = "".join(
                    t for ts in trans.values() for t in ts if t
                )
                if engine.needs_cjk_font(sample):
                    font_file = engine.find_cjk_font()
                    if not font_file:
                        raise ValueError(
                            "译文含中日韩文字，但没找到 CJK 字体：请把 Noto Sans CJK 等字体"
                            "放进项目 fonts/ 目录，或设置环境变量 DOC_TOOLBOX_FONT"
                        )
            result_name = f"{src.stem}-{target_lang}{ext}"
            out = job_dir / result_name
            engine.build(src, units, trans, out, font_file=font_file,
                         joiner=joiner_for(target_lang))
            job.update(
                status="done",
                progress=100,
                message="翻译完成",
                result_name=result_name,
                result_path=str(out),
                result_size=out.stat().st_size,
            )
        except Exception as e:
            job.update(status="failed", message=str(e))

    threading.Thread(target=run, daemon=True).start()
    return _public(job)


@app.post("/api/image2pdf")
def image2pdf(files: list[UploadFile] = File(...), page_size: str = Form("original")):
    if not files:
        raise HTTPException(400, "请至少上传一张图片")
    for f in files:
        ext = Path(f.filename or "").suffix.lower()
        if ext not in pdftools.IMAGE_EXTS:
            raise HTTPException(400, f"不支持的图片格式：{f.filename}（支持 JPG/PNG/WebP/GIF/BMP）")
    job = _new_job("image2pdf", f"{len(files)} 张图片")
    job_dir = WORK_DIR / job["id"]
    job_dir.mkdir(parents=True, exist_ok=True)
    try:
        paths = []
        total = 0
        for i, f in enumerate(files):
            p = _save_upload(f, job_dir)
            # 加序号前缀避免同名覆盖，并保持用户排序
            ordered = job_dir / f"{i:03d}-{p.name}"
            p.rename(ordered)
            paths.append(ordered)
            total += ordered.stat().st_size
            if total > MAX_UPLOAD:
                raise HTTPException(413, "所有图片合计超过 70MB 上限")
        job["original_size"] = total
        result_name = "images.pdf" if len(files) > 1 else f"{Path(files[0].filename).stem}.pdf"
        out = job_dir / result_name
        pdftools.images_to_pdf(paths, out, page_size=page_size)
        job.update(
            status="done",
            progress=100,
            message=f"已合并 {len(files)} 张图片",
            result_name=result_name,
            result_path=str(out),
            result_size=out.stat().st_size,
        )
    except HTTPException:
        raise
    except Exception as e:
        job.update(status="failed", message=str(e))
    return _public(job)


@app.post("/api/compress")
def compress(file: UploadFile = File(...), mode: str = Form("lossless")):
    ext = Path(file.filename or "").suffix.lower()
    if ext != ".pdf":
        raise HTTPException(400, "只支持压缩 PDF 文件")
    if mode not in ("lossless", "balanced"):
        raise HTTPException(400, "压缩模式只能是 lossless 或 balanced")
    job = _new_job("compress", file.filename or "document.pdf")
    job_dir = WORK_DIR / job["id"]
    job_dir.mkdir(parents=True, exist_ok=True)
    src = _save_upload(file, job_dir, max_size=MAX_COMPRESS_UPLOAD)
    try:
        result_name = f"{src.stem}-compressed.pdf"
        out = job_dir / result_name
        info = pdftools.compress_pdf(src, out, mode=mode)
        job.update(
            status="done",
            progress=100,
            message="无损压缩完成，画质零损失" if mode == "lossless" else "均衡压缩完成",
            result_name=result_name,
            result_path=str(out),
            original_size=info["original_size"],
            result_size=info["result_size"],
            saved_percent=info["saved_percent"],
        )
    except Exception as e:
        job.update(status="failed", message=str(e))
    return _public(job)


@app.post("/api/scan")
def scan(
    files: list[UploadFile] = File(...),
    filters: str = Form(""),
    page_size: str = Form("a4"),
):
    """扫描 PDF：多张照片先做可叠加的增强滤镜，再合成一个 PDF。

    filters 为逗号分隔的滤镜名（contrast/grayscale/bw/sharpen），
    可任意叠加，按固定顺序依次生效；为空则原图合成。
    """
    if not files:
        raise HTTPException(400, "请至少上传一张照片")
    if len(files) > 50:
        raise HTTPException(400, "扫描 PDF 一次最多 50 张照片")
    for f in files:
        ext = Path(f.filename or "").suffix.lower()
        if ext not in pdftools.IMAGE_EXTS:
            raise HTTPException(400, f"不支持的图片格式：{f.filename}（支持 JPG/PNG/WebP/GIF/BMP）")
    selected = [x.strip() for x in filters.split(",") if x.strip()]
    unknown = [x for x in selected if x not in pdftools.SCAN_FILTER_ORDER]
    if unknown:
        raise HTTPException(400, f"未知滤镜：{', '.join(unknown)}")
    if page_size not in ("a4", "original"):
        raise HTTPException(400, "页面尺寸只能是 a4 或 original")
    job = _new_job("scan", f"{len(files)} 张照片")
    job_dir = WORK_DIR / job["id"]
    job_dir.mkdir(parents=True, exist_ok=True)
    try:
        paths = []
        total = 0
        for i, f in enumerate(files):
            p = _save_upload(f, job_dir)
            ordered = job_dir / f"{i:03d}-{p.name}"
            p.rename(ordered)
            paths.append(ordered)
            total += ordered.stat().st_size
            if total > MAX_SCAN_UPLOAD:
                raise HTTPException(413, "所有照片合计超过 70MB 上限")
        job["original_size"] = total
        result_name = "scan.pdf" if len(files) > 1 else f"{Path(files[0].filename).stem}-scan.pdf"
        out = job_dir / result_name
        pdftools.scan_to_pdf(paths, out, filters=selected, page_size=page_size)
        names = {
            "contrast": "对比增强", "grayscale": "灰度提升",
            "bw": "黑白强化", "sharpen": "边缘锐化",
        }
        applied = " → ".join(names[x] for x in pdftools.SCAN_FILTER_ORDER if x in selected)
        job.update(
            status="done",
            progress=100,
            message=f"已生成 {len(files)} 页扫描 PDF" + (f"（{applied}）" if applied else "（原图）"),
            result_name=result_name,
            result_path=str(out),
            result_size=out.stat().st_size,
        )
    except HTTPException:
        raise
    except Exception as e:
        job.update(status="failed", message=str(e))
    return _public(job)


@app.post("/api/merge")
def merge(files: list[UploadFile] = File(...)):
    """PDF 合并：2–20 个 PDF 按上传顺序合并成一个，页面原样保留。"""
    if len(files) < 2:
        raise HTTPException(400, "PDF 合并至少需要两个 PDF 文件")
    if len(files) > 20:
        raise HTTPException(400, "PDF 合并一次最多 20 个文件")
    for f in files:
        if Path(f.filename or "").suffix.lower() != ".pdf":
            raise HTTPException(400, f"只能合并 PDF 文件：{f.filename}")
    job = _new_job("merge", f"{len(files)} 个 PDF")
    job_dir = WORK_DIR / job["id"]
    job_dir.mkdir(parents=True, exist_ok=True)
    try:
        paths = []
        total = 0
        for i, f in enumerate(files):
            p = _save_upload(f, job_dir)
            ordered = job_dir / f"{i:03d}-{p.name}"
            p.rename(ordered)
            paths.append(ordered)
            total += ordered.stat().st_size
            if total > MAX_MERGE_UPLOAD:
                raise HTTPException(413, "所有 PDF 合计超过 70MB 上限")
        job["original_size"] = total
        result_name = "merged.pdf"
        out = job_dir / result_name
        # 报错消息里的文件名带序号前缀，去掉再给用户看
        try:
            info = pdftools.merge_pdfs(paths, out)
        except ValueError as e:
            msg = str(e)
            for i, p in enumerate(paths):
                msg = msg.replace(p.name, files[i].filename or p.name)
            raise ValueError(msg) from e
        job.update(
            status="done",
            progress=100,
            message=f"已合并 {info['file_count']} 个 PDF，共 {info['page_count']} 页",
            result_name=result_name,
            result_path=str(out),
            result_size=out.stat().st_size,
        )
    except HTTPException:
        raise
    except Exception as e:
        job.update(status="failed", message=str(e))
    return _public(job)


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "任务不存在")
    return _public(job)


@app.get("/api/jobs/{job_id}/download")
def download(job_id: str):
    job = JOBS.get(job_id)
    if not job or job["status"] != "done" or not job["result_path"]:
        raise HTTPException(404, "结果文件不存在")
    return FileResponse(job["result_path"], filename=job["result_name"])


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str):
    job = JOBS.pop(job_id, None)
    if job:
        shutil.rmtree(WORK_DIR / job_id, ignore_errors=True)
    return {"ok": True}


app.mount("/", StaticFiles(directory=BASE_DIR / "static", html=True), name="static")
