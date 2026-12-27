"""Stable paths for bundled read-only resources and per-user writable data."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DATA_NAME = "PersianAIArticleInspector"


def resource_root() -> Path:
    """Return the read-only project root in source and PyInstaller modes."""
    frozen_root = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) and frozen_root:
        return Path(frozen_root).resolve()
    return Path(__file__).resolve().parents[1]


def resource_path(*parts: str | os.PathLike[str]) -> Path:
    return resource_root().joinpath(*parts)


def executable_directory() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def release_directory() -> Path:
    """Directory containing the product folder and Documentation in a release ZIP."""
    if getattr(sys, "frozen", False):
        return executable_directory().parent
    return Path(__file__).resolve().parents[1]


def user_data_path(*parts: str | os.PathLike[str], create: bool = True) -> Path:
    """Return a writable per-user data path outside the application bundle."""
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        root = Path(base) if base else Path.home() / "AppData" / "Local"
    else:
        base = os.environ.get("XDG_DATA_HOME")
        root = Path(base) if base else Path.home() / ".local" / "share"
    result = root / APP_DATA_NAME
    if parts:
        result = result.joinpath(*parts)
    if create:
        result.parent.mkdir(parents=True, exist_ok=True)
    return result
