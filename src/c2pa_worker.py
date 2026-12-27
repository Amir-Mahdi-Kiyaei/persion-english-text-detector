"""Child process for verification by the optional, pinned c2pa-python SDK."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def inspect_manifest(asset: Path, mime: str, trust_file: Path | None = None) -> dict:
    import c2pa

    settings = {
        "verify": {
            "remote_manifest_fetch": False,
            "ocsp_fetch": False,
            "verify_after_reading": True,
            "verify_trust": True,
            "verify_timestamp_trust": True,
        },
    }
    if trust_file is not None:
        if not trust_file.is_absolute() or str(trust_file).startswith("\\\\"):
            raise ValueError("trust anchors must be provided locally")
        with trust_file.open("rb") as handle:
            anchors = handle.read(4 * 1024 * 1024 + 1)
        if len(anchors) > 4 * 1024 * 1024:
            raise ValueError("trust anchors exceed limit")
        settings["trust"] = {"user_anchors": anchors.decode("ascii")}
    with c2pa.Context.from_dict(settings) as context:
        try:
            with asset.open("rb") as stream, c2pa.Reader(mime, stream, context=context) as reader:
                data = reader.json()
                if len(data) > 4 * 1024 * 1024:
                    raise ValueError("manifest summary exceeded limit")
                store = json.loads(data)
                state = store.get("validation_state")
                active = store.get("manifests", {}).get(store.get("active_manifest"))
                if not isinstance(active, dict):
                    return {"manifest": "absent"}
                results = store.get("validation_results") or {}
                report = results.get("activeManifest", {}) if isinstance(results, dict) else {}
                assertions = []
                for item in (active.get("assertions") or [])[:100]:
                    if not isinstance(item, dict):
                        continue
                    label = str(item.get("label", ""))[:100]
                    data = item.get("data")
                    actions = data.get("actions", []) if isinstance(data, dict) else []
                    source_types = [
                        action["digitalSourceType"][:220]
                        for action in actions[:50] if isinstance(action, dict)
                        and isinstance(action.get("digitalSourceType"), str)
                    ] if label in {"c2pa.actions", "c2pa.actions.v2"} and isinstance(actions, list) else []
                    assertions.append({"label": label, "digital_source_types": source_types})
                validation_codes = {
                    group: [str(entry.get("code", ""))[:100] for entry in report.get(group, [])[:50]
                            if isinstance(entry, dict)]
                    for group in ("success", "informational", "failure")
                } if isinstance(report, dict) else {}
                return {
                    "manifest": "embedded" if reader.is_embedded() else "external",
                    "validation_state": str(getattr(state, "value", state)).lower(),
                    "assertions": assertions,
                    "validation_codes": validation_codes,
                }
        except c2pa.C2paError as exc:
            condition = str(exc).split(":", 1)[0]
            if condition == "ManifestNotFound":
                return {"manifest": "absent"}
            if condition in {"NotSupported", "UnsupportedType"}:
                return {"manifest": "unsupported"}
            if condition in {"Remote", "RemoteManifest", "RemoteManifestFetch"}:
                return {"manifest": "remote_unchecked"}
            return {"manifest": "error"}


if __name__ == "__main__":
    trust_path = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    sys.stdout.write(json.dumps(inspect_manifest(Path(sys.argv[1]), sys.argv[2], trust_path), ensure_ascii=True))
