# PyInstaller onedir build for Windows x64.
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, copy_metadata

ROOT = Path(SPECPATH).resolve().parent
datas = [
    (str(ROOT / "config" / "settings.json"), "config"),
    (str(ROOT / "config" / "model_registry.json"), "config"),
    (str(ROOT / "models" / "persian_detector.joblib"), "models"),
    (str(ROOT / "models" / "english_detector.joblib"), "models"),
    (str(ROOT / "models" / "style_fa.joblib"), "models"),
    (str(ROOT / "models" / "style_en.joblib"), "models"),
    (str(ROOT / "models" / "narrative_fa.joblib"), "models"),
    (str(ROOT / "models" / "model_metadata.json"), "models"),
    (str(ROOT / "ui" / "styles.qss"), "ui"),
    (str(ROOT / "ui" / "Vazirmatn-*.ttf"), "ui"),
    (str(ROOT / "ui" / "OFL.txt"), "ui"),
    (str(ROOT / "assets" / "article_detector_icon.png"), "assets"),
    (str(ROOT / "assets" / "article_detector.ico"), "assets"),
]
datas += collect_data_files("hazm")
for distribution in (
    "PyQt5", "pypdf", "python-docx", "scikit-learn", "numpy", "pandas", "joblib", "hazm",
):
    datas += copy_metadata(distribution)

a = Analysis(
    [str(ROOT / "app.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=["hazm", "sklearn", "scipy", "pandas", "docx", "sklearn.ensemble._forest",
                   "sklearn.tree._classes", "sklearn.tree._tree", "sklearn.linear_model._logistic",
                   "sklearn.ensemble._hist_gradient_boosting.gradient_boosting"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "torch", "transformers", "openai", "qwen",
        "huggingface_hub", "hf_xet", "httpx2", "httpcore2", "PIL",
    ],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ArticleDetector",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(ROOT / "assets" / "article_detector.ico"),
    version=str(ROOT / "packaging" / "version_info.txt"),
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="ArticleDetector",
)
