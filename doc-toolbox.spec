# PyInstaller 打包配置：pyinstaller doc-toolbox.spec → dist/doc-toolbox.exe（onefile）
# 在 Windows 上构建（GitHub Actions windows-latest 自动执行，见 .github/workflows/build-windows.yml）
from PyInstaller.utils.hooks import collect_submodules

datas = [("static", "static"), ("fonts", "fonts")]
hiddenimports = collect_submodules("uvicorn") + collect_submodules("fastapi")

a = Analysis(
    ["desktop.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="doc-toolbox",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)
