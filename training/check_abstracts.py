"""Exploratory offline comparison of research abstracts, without saving their text."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import random
import sys

from threadpoolctl import threadpool_limits

from src.application import AnalysisOptions, AnalysisService
from src.corpus_split import _words
from src.document_reader import read_text


def samples(root, lang, seen):
    if lang == "en":
        with (root / "english.csv").open(encoding="utf8") as handle:
            rows = list(csv.DictReader(handle))
        random.Random(3791).shuffle(rows)
        pairs = 0
        for row in rows:
            pair = row["real_abstract"], row["generated_abstract"]
            keys = [_words(t)[:16] for t in pair]
            if any(k in seen for k in keys) or len(set(keys)) != 2 or min(len(t.split()) for t in pair) < 60:
                continue
            seen.update(keys)
            yield pair[0], 0
            yield pair[1], 1
            pairs += 1
            if pairs == 500:
                break
    else:
        docs = json.loads((root / "human.json").read_text("utf8"))
        generated = (root / "generated.txt").read_text("utf8").strip().split("\n\n")
        for text, label in [(r["text"], 0) for r in docs] + [(t, 1) for t in generated]:
            key = _words(text)[:16]
            if key in seen:
                raise ValueError("Repeated Persian excerpt")
            seen.add(key)
            yield text, label


def check(root, lang):
    data = json.loads((root.parent / f"{lang}.json").read_text("utf8"))
    seen = {_words(t)[:16] for parts in data.values() for part in parts for t, _, _ in part}
    service = AnalysisService()
    bundle = service.agent._load_model(lang)
    service.agent._load_model = {lang: bundle}.__getitem__
    options = AnalysisOptions(provenance=False, academic_quality=False)
    previous = json.loads((root / f"academic-{lang}.json").read_text("utf8"))
    counts = Counter()
    digest = hashlib.sha256()
    for (text, label), (old_label, old, _, length) in zip(samples(root, lang, seen), previous, strict=True):
        if label != old_label or len(text.split()) != length:
            raise ValueError("Baseline order mismatch")
        digest.update(text.encode("utf8") + b"\x00")
        result = service.analyze_document(read_text(text), options=options)
        decision = result.detection_result.model_decision
        current = None if decision is None else int(decision.classification == "ai_like")
        counts["human" if label == 0 else "machine"] += 1
        counts["regressions"] += int(old == label and current != label)
        counts["unscored"] += int(current is None)
        counts["changes"] += int(old != current)
        counts["human_correct" if label == 0 else "machine_correct"] += int(current == label)
    return dict(counts, sample_sha256=digest.hexdigest())


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        for language in ("fa", "en"):
            print(language, json.dumps(check(Path(sys.argv[1]), language)), flush=True)
