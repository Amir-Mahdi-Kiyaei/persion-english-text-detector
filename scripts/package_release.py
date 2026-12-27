"""Build final binary/source ZIPs and SHA-256 manifests using only stdlib."""

from __future__ import annotations

import argparse
import hashlib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RELEASE_LABEL = "v0_4_2"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_files(source_folder: str) -> list[tuple[Path, str]]:
    selected: list[Path] = []
    for name in (
        "app.py", "README.md", "README_FA.txt", "INSTALLATION_GUIDE_FA.md",
        "LICENSES_AND_NOTICES.txt", ".gitignore", "requirements.txt",
        "requirements-win-py312.lock", "requirements-build-win-py312.lock",
        "requirements-advanced.txt", "requirements-provenance.txt",
    ):
        path = ROOT / name
        if path.is_file():
            selected.append(path)
    for directory in ("src", "ui", "config", "models", "training", "tests", "docs", "packaging", "scripts", "Sample-Articles", ".github", "assets"):
        base = ROOT / directory
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            relative_parts = path.relative_to(ROOT).parts
            if any(part in {"__pycache__", ".pytest_cache", ".ruff_cache", "node_modules", ".venv", "venv"} for part in relative_parts):
                continue
            if path.suffix in {".pyc", ".pyo"}:
                continue
            if directory == "models" and path.name not in {
                "README.md", "persian_detector.joblib", "english_detector.joblib", "model_metadata.json",
                "style_fa.joblib", "style_en.joblib", "narrative_fa.joblib",
                "fa_metadata.json", "en_metadata.json", "fa_pipeline.joblib", "en_pipeline.joblib",
            }:
                continue
            selected.append(path)
    selected = sorted(set(selected))
    return [(path, f"{source_folder}/{path.relative_to(ROOT).as_posix()}") for path in selected]


def delivery_files(release: Path, app_dir: Path, delivery_folder: str) -> list[tuple[Path, str]]:
    expected = [
        app_dir / "ArticleDetector.exe", app_dir / "ArticleDetectorPdfWorker.exe",
        release / "Documentation" / "USER_GUIDE_FA.pdf",
        release / "Documentation" / "TECHNICAL_REPORT_FA.pdf",
        release / "Documentation" / "INSTALLATION_GUIDE_FA.pdf",
        release / "Documentation" / "LIMITATIONS_AND_ETHICS_FA.pdf",
        release / "Sample-Articles" / "synthetic_persian_article.txt",
        release / "Sample-Articles" / "synthetic_english_article.docx",
        release / "Sample-Articles" / "synthetic_english_article.pdf",
        release / "Package-Self-Test.json", release / "README_FA.txt",
        release / "INSTALLATION_GUIDE_FA.md", release / "LICENSES_AND_NOTICES.txt",
        release / "Documentation" / "THIRD_PARTY_INVENTORY.txt",
    ]
    missing = [path for path in expected if not path.is_file()]
    if missing:
        raise FileNotFoundError("Missing release artifact(s): " + ", ".join(path.name for path in missing))
    output: list[tuple[Path, str]] = []
    for path in app_dir.rglob("*"):
        if path.is_file():
            output.append((path, f"{delivery_folder}/ArticleDetector/{path.relative_to(app_dir).as_posix()}"))
    for directory in ("Documentation", "Sample-Articles"):
        base = release / directory
        for path in base.rglob("*"):
            if path.is_file():
                output.append((path, f"{delivery_folder}/{directory}/{path.relative_to(base).as_posix()}"))
    for path in (release / "README_FA.txt", release / "INSTALLATION_GUIDE_FA.md", release / "LICENSES_AND_NOTICES.txt", release / "Package-Self-Test.json"):
        output.append((path, f"{delivery_folder}/{path.name}"))
    return sorted(output, key=lambda item: item[1].casefold())


def write_zip(path: Path, files: list[tuple[Path, str]], internal_manifest: tuple[str, str] | None = None) -> None:
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite existing release archive: {path}")
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, strict_timestamps=True) as archive:
        for source, archive_name in files:
            archive.write(source, archive_name)
        if internal_manifest:
            archive.writestr(internal_manifest[0], internal_manifest[1], compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--release-root", type=Path, default=ROOT / "release")
    parser.add_argument("--app-dir", type=Path, default=ROOT / "release" / "ArticleDetector")
    parser.add_argument("--release-label", default=DEFAULT_RELEASE_LABEL)
    args = parser.parse_args()
    release = args.release_root.resolve()
    app_dir = args.app_dir.resolve()
    label = "".join(ch for ch in args.release_label if ch.isalnum() or ch in "_-")
    if not label:
        raise ValueError("release label must contain letters or digits")
    binary_name = f"ArticleDetector_{label}_Professor_Demo_Windows_x64.zip"
    source_name = f"ArticleDetector_{label}_Source.zip"
    delivery_folder = f"ArticleDetector_{label}_Professor_Demo_Windows_x64"
    source_folder = f"ArticleDetector_{label}_Source"
    release.mkdir(parents=True, exist_ok=True)
    binary_path = release / binary_name
    source_path = release / source_name
    if binary_path.exists() or source_path.exists():
        raise FileExistsError("A release ZIP already exists; use a fresh release directory.")

    binary_files = delivery_files(release, app_dir, delivery_folder)
    hashes = [(sha256(path), name) for path, name in binary_files]
    manifest = "PACKAGE FILE SHA256\n" + "".join(f"{digest}  {name}\n" for digest, name in hashes)
    write_zip(binary_path, binary_files, (f"{delivery_folder}/PACKAGE_SHA256SUMS.txt", manifest))

    source = source_files(source_folder)
    write_zip(source_path, source)
    (release / "SHA256SUMS.txt").write_text(
        f"{sha256(binary_path)}  {binary_name}\n{sha256(source_path)}  {source_name}\n",
        encoding="ascii",
    )
    print(f"Binary: {binary_path} ({binary_path.stat().st_size:,} bytes)")
    print(f"Source: {source_path} ({source_path.stat().st_size:,} bytes)")
    print(f"SHA256SUMS: {release / 'SHA256SUMS.txt'}")


if __name__ == "__main__":
    main()
