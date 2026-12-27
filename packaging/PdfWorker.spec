# Standalone console helper used by the GUI to keep PDF parsing isolated.
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
a = Analysis(
    [str(ROOT / "src" / "_document_pdf_worker.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[],
    hiddenimports=["pypdf"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "torch", "transformers", "openai", "qwen", "PIL"],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="ArticleDetectorPdfWorker",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
