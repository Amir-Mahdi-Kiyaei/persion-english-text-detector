"""Collect third-party package license files from the pinned build environment."""

from __future__ import annotations

import argparse
import importlib.metadata as metadata
import re
import shutil
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]


def package_names(path: Path) -> list[str]:
    names = []
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([A-Za-z0-9_.-]+)==", line.strip())
        if match:
            names.append(match.group(1))
    return names


def identifiers(distribution) -> str:
    expression = distribution.metadata.get("License-Expression")
    if expression:
        return expression
    classifiers = distribution.metadata.get_all("Classifier") or []
    licenses = [item.split(" :: ", 1)[-1] for item in classifiers if item.startswith("License :: OSI Approved :: ")]
    if licenses:
        return "; ".join(dict.fromkeys(licenses))
    value = (distribution.metadata.get("License") or "License metadata not declared").strip().splitlines()[0]
    return value[:140]


def copy_license_files(distribution, destination: Path) -> list[str]:
    copied = []
    for item in distribution.files or ():
        relative = PurePosixPath(str(item))
        basename = relative.name.casefold()
        is_dist_info = any(part.casefold().endswith(".dist-info") for part in relative.parts)
        is_license_file = basename.startswith(("license", "copying", "notice", "third_party"))
        if not is_dist_info or not is_license_file or relative.suffix.casefold() not in {"", ".txt", ".md", ".rst"}:
            continue
        source = Path(distribution.locate_file(item))
        if not source.is_file():
            continue
        target = destination.joinpath(*relative.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        copied.append(target.relative_to(destination).as_posix())
    return copied


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    docs = output / "Third-Party-Licenses"
    docs.mkdir(parents=True, exist_ok=True)
    for license_text in (ROOT / "docs" / "licenses").glob("*.txt"):
        shutil.copyfile(license_text, docs / license_text.name)
    runtime = package_names(ROOT / "requirements-win-py312.lock")
    build_only = package_names(ROOT / "requirements-build-win-py312.lock")
    lines = [
        "THIRD-PARTY PACKAGE INVENTORY",
        "Runtime list is a conservative superset from the pinned Windows x64 environment; not every listed package is necessarily imported by the final executable.",
        "Build-only packages are used by the release toolchain and are not intentionally bundled in the application.",
        "",
        "Runtime packages:",
    ]
    for name in runtime:
        try:
            distribution = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            lines.append(f"- {name}: NOT INSTALLED; release gate failed")
            continue
        copied = copy_license_files(distribution, docs)
        lines.append(
            f"- {distribution.metadata.get('Name', name)} {distribution.version}: {identifiers(distribution)}; "
            f"license files: {', '.join(copied) if copied else 'not bundled in wheel metadata'}"
        )
    lines.extend(["", "Build-only packages:"])
    for name in build_only:
        try:
            distribution = metadata.distribution(name)
            lines.append(f"- {distribution.metadata.get('Name', name)} {distribution.version}: {identifiers(distribution)}")
        except metadata.PackageNotFoundError:
            lines.append(f"- {name}: not installed")
    (output / "THIRD_PARTY_INVENTORY.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
