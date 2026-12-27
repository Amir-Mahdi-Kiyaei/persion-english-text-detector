"""Validate a local pilot governance manifest without displaying private fields."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from src.pilot_manifest import validate_pilot_manifest_file


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="local JSON pilot manifest")
    arguments = parser.parse_args()
    payload, errors = validate_pilot_manifest_file(arguments.manifest)
    report = {
        "valid": not errors,
        "status": payload.get("status") if payload else None,
        "errors": errors,
        "note": "A valid manifest is a governance record, not an independent legal approval.",
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if errors:
        raise SystemExit(2)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    main()
