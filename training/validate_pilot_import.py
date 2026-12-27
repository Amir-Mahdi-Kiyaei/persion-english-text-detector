"""Preflight a proposed local pilot corpus without reading article content."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from src.pilot_manifest import validate_pilot_import


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="local JSON governance manifest")
    parser.add_argument("documents", nargs="+", type=Path, help="local PDF/DOCX/TXT files to preflight")
    arguments = parser.parse_args()
    eligible, errors = validate_pilot_import(arguments.manifest, arguments.documents)
    print(json.dumps({
        "eligible_for_pilot_intake": eligible,
        "document_count": len(arguments.documents),
        "errors": errors,
        "note": "Metadata-only preflight; it does not read articles or independently verify approval.",
    }, ensure_ascii=False, indent=2))
    if not eligible:
        raise SystemExit(2)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
