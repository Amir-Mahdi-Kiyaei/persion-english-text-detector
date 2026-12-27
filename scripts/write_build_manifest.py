"""Write public, machine-independent metadata beside the Windows app bundle."""

from __future__ import annotations

import hashlib
import json
import platform
import struct
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.release_info import BUILD_DATE, RELEASE_CHANNEL, RELEASE_VERSION, SOURCE_REVISION  # noqa: E402


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    output = Path(sys.argv[1]).resolve()
    pyinstaller = sys.argv[2]
    artifacts = {
        name: sha256(output / name)
        for name in ("ArticleDetector.exe", "ArticleDetectorPdfWorker.exe")
    }
    manifest = {
        "schema_version": "1.0",
        "product": "ArticleDetector",
        "release_version": RELEASE_VERSION,
        "release_channel": RELEASE_CHANNEL,
        "build_date": BUILD_DATE,
        "built_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_revision": SOURCE_REVISION,
        "platform": {"system": platform.system(), "machine": platform.machine(), "bits": struct.calcsize("P") * 8},
        "python_version": platform.python_version(),
        "pyinstaller_version": pyinstaller,
        "dependency_lock_sha256": sha256(ROOT / "requirements-win-py312.lock"),
        "build_lock_sha256": sha256(ROOT / "requirements-build-win-py312.lock"),
        "executables_sha256": artifacts,
        "runtime_network_service": "none",
    }
    (output / "BuildManifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
