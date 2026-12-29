"""Compare deployed and prior models on disjoint extra examples and the development sets."""
from collections import Counter
import json
from pathlib import Path
from random import Random
import sys
import zipfile

import numpy as np
from threadpoolctl import threadpool_limits

from src.corpus_split import _words
from src.document_reader import read_text
from src.inference import load_model
from src.narrative import eligible, load_narrative, mechanics
from src.style_signal import clean, load_expert, resolve_literary_disagreement, tidy
from src.text_segmentation import segment_text
from src.utils import count_words
from .expanded_data import extra_english, extra_persian
from .genre_data import excerpt, verify


def audit_rows(data, root, lang):
    seen = {_words(t)[:16] for parts in data.values() for part in parts for t, _, _ in part}
    rng = Random(58671)
    used = set()
    pool = []
    counts = Counter()
    for key, source, samples in (extra_persian if lang == "fa" else extra_english)(root, rng):
        if any(_words(t)[:16] in seen for t, _ in samples):
            used.add(key)
            continue
        if source in {"personal"} or counts[source] >= 1000:
            continue
        pool.append((key, source, samples))
        counts[source] += 1
    for key, source, samples in pool:
        if key in used:
            continue
        used.add(key)
        for text, y in samples:
            yield text, y, source
    if lang == "fa":
        # Previously unused sections of the literature snapshot, held-out book blocks.
        from .narrative_data import bucket
        with zipfile.ZipFile(root / "mizan") as archive, archive.open("mizan/mizan_fa.txt") as stream:
            for i, raw in enumerate(stream):
                if i % 400 == 200:
                    chunk = []
                if 200 <= i % 400 < 228:
                    chunk.append(raw.decode("utf8").strip())
                if i % 400 == 227 and bucket("mizan:" + str(_words(str(i // 8000)))) == 2:
                    text = excerpt(" ".join(chunk), rng.randint(55, 190), rng)
                    if count_words(text) >= 35 and _words(text)[:16] not in seen:
                        yield text, 0, "literature"


def predict(texts, lang, expanded):
    baseline, expert = load_model(lang), load_expert(lang)
    weights = expert["weights"]
    predictions = []
    for i in range(0, len(texts), 300):
        block = [clean(s) for s in texts[i:i+300]]
        score = np.zeros(len(block))
        if weights[0]:
            score += weights[0] * baseline.pipeline.predict_proba(block)[:, list(baseline.pipeline.classes_).index("ai")]
        for w, model in zip(weights[1:], expert["models"]):
            if w:
                score += w * model.predict_proba(block)[:, 1]
        if expanded:
            mask = expert["router"].predict_proba(block)[:, 1] < expert["route_cutoff"]
            normalized = [tidy(s) for s, keep in zip(block, mask) if keep]
            if normalized:
                w, a, b = expert["expanded_weights"]
                linear, trees = expert["expanded"]
                prior = score[mask]
                style = trees.predict_proba(normalized)[:, 1]
                raw = w * prior + a * linear.predict_proba(normalized)[:, 1] + b * style
                cut, mid = expert["expanded_threshold"], expert["midpoint"]
                score[mask] = np.interp(raw, [0, cut, 1], [0, mid, 1])
                for j, index in enumerate(np.flatnonzero(mask)):
                    score[index] = resolve_literary_disagreement(
                        expert, lang, [block[index]], prior[j], score[index], style[j])
        predictions.extend(score)
    return predictions


def decisions(rows, lang, splitter, expanded):
    docs, texts = [], []
    for text, _, _ in rows:
        doc = read_text(text).detection_text
        segments = splitter(doc)
        selected = [s for s in segments if s.analyzable and s.language == lang]
        docs.append((doc, selected, all(s.language == lang for s in segments)))
        texts.extend(s.text for s in selected)
    scores = iter(predict(texts, lang, expanded))
    cutoff = load_expert(lang)["midpoint"]
    output = []
    for text, segments, single in docs:
        n = sum(s.word_count for s in segments)
        if not n:
            output.append(None)
            continue
        label = sum(s.word_count * next(scores) for s in segments) / n > cutoff
        if not label and lang == "fa" and single and n >= 160 and len(text) <= 24000 and eligible(text):
            model = load_narrative()
            label = model["model"].predict_proba([mechanics(text)])[0, 1] > model["cutoff"]
        output.append(int(label))
    return output


def compare(rows, lang, previous):
    before = decisions(rows, lang, previous, False)
    after = decisions(rows, lang, segment_text, True)
    stats = {}
    for (_, y, key), old, new in zip(rows, before, after, strict=True):
        for name in ("total", key):
            counts = stats.setdefault(name, Counter())
            counts["input"] += 1
            if old is None or new is None:
                counts["excluded"] += 1
                continue
            counts["scored"] += 1
            counts["human"] += int(y == 0)
            for tag, pred in (("old", old), ("new", new)):
                counts[tag + "_false_positive"] += int(y == 0 and pred == 1)
                counts[tag + "_false_negative"] += int(y == 1 and pred == 0)
    return stats


if __name__ == "__main__":
    import importlib.util
    work, snapshots = map(Path, sys.argv[1:])
    verify(snapshots)
    spec = importlib.util.spec_from_file_location("src.old_segments", work / "old_segments.py")
    import hashlib
    if hashlib.sha256(Path(spec.origin).read_bytes()).hexdigest() != "d5402e55fd8b3088c45480a2b0f3927763910c7b4e6dd7c0de9907cc3b112b3e":
        raise ValueError("Unexpected baseline segmentation code")
    prior = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = prior
    spec.loader.exec_module(prior)
    report = {}
    with threadpool_limits(limits=1):
        for language in ("en", "fa"):
            data = json.loads((work / f"{language}.json").read_text("utf8"))
            report[language] = {}
            groups = {"audit": list(audit_rows(data, snapshots, language))}
            groups.update({key: parts[2] for key, parts in data.items()})
            for group, rows in groups.items():
                print(language, group, len(rows), flush=True)
                stats = compare(rows, language, prior.segment_text)
                print(stats["total"], flush=True)
                report[language][group] = stats
                (work / "audit.json").write_text(json.dumps(report, indent=2), encoding="utf8")
