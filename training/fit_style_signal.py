"""Fit supplementary classifiers on the local public snapshots only.

Run python -m training.fit_style_signal CORPUS_PARENT NEW_OUTPUT_DIRECTORY.
The output is a candidate. It never writes to the live model registry.
"""
import argparse
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import FeatureUnion, make_pipeline
from threadpoolctl import threadpool_limits

from src.corpus_split import _words
from src.dataset_loader import load_dataset, split_grouped_records
from src.inference import load_model
from src.model_registry import load_registry
from src.style_signal import StyleFeatures, clean
from src.utils import count_words


def partitions(parent, lang):
    folder = "persian_ai_text" if lang == "fa" else "hc3"
    path = parent / f"_external_{folder}_processed" / f"{lang}.csv"
    if hashlib.sha256(path.read_bytes()).hexdigest() not in load_registry()["models"][lang]["training_dataset_version"]:
        raise ValueError("Wrong baseline snapshot")
    rows = load_dataset(path, language=lang)
    if lang == "fa":
        def read(name):
            source = parent / "_external_persian_ai_text_corpus/data/splits" / f"{name}.jsonl"
            items = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines()]
            return [(r["text"], int(r["label"]), r["human_id"]) for r in items]
        parts = [read(key) for key in ("train", "val", "test")]
        assert sorted((r.text, int(r.label == "ai")) for r in rows) == sorted((t.strip(), y) for t,y,_ in parts[0])
    else:
        split = split_grouped_records(rows)
        parts = [[(r.text, int(r.label == "ai"), r.topic_id) for r in split[k]]
                 for k in ("train", "validation", "test")]
    seen, groups = set(), set()
    for part in parts:
        topics = {g for _, _, g in part}
        if groups & topics:
            raise ValueError("Topic leakage")
        groups.update(topics)
        unique = []
        for text, y, _ in part:
            key = _words(text)
            if key and key not in seen:
                unique.append((clean(text), y))
                seen.add(key)
        yield [t for t, _ in unique], np.array([y for _, y in unique])


def fit_models(texts, labels):
    lexical = make_pipeline(FeatureUnion([
        ("char", TfidfVectorizer(analyzer="char", ngram_range=(2, 5), min_df=3, sublinear_tf=True)),
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True)),
    ]), LogisticRegression(C=8, solver="liblinear", class_weight="balanced", random_state=42))
    style = make_pipeline(StyleFeatures(), ExtraTreesClassifier(
        n_estimators=180, class_weight="balanced", min_samples_leaf=3, random_state=42))
    return [model.fit(texts, labels) for model in (lexical, style)]


def scores(texts, baseline, models):
    base = baseline.pipeline
    return np.column_stack([base.predict_proba(texts)[:, list(base.classes_).index("ai")],
                            *(model.predict_proba(texts)[:, 1] for model in models)])


def choose(values, labels):
    best = None
    for a in range(1, 10):
        for b in range(1, 11-a):
            weights = np.array([a, b, 10-a-b]) / 10
            s = values @ weights
            human, ai = np.sort(s[labels == 0]), np.sort(s[labels == 1])
            cutoffs = np.unique(s)
            fp = 1 - np.searchsorted(human, cutoffs, side="right") / len(human)
            fn = np.searchsorted(ai, cutoffs, side="right") / len(ai)
            loss = fp + fn
            index = int(loss.argmin())
            key = (roc_auc_score(labels, s) - 0.25 * loss[index], -fp[index])
            if best is None or key > best[0]:
                mid = float(cutoffs[index])
                # Match the old validation abstention budget and constrain errors in each tail.
                margin = float(np.quantile(np.abs(s - mid), 0.20))
                low = min(mid - margin, float(ai[int(0.01 * len(ai))]))
                high = max(mid + margin, float(human[-1 - int(0.01 * len(human))]))
                best = key, dict(weights=weights.tolist(), low=low, high=high, midpoint=mid)
    return best[1]


def metrics(y, s, low, high, mid):
    called = (s < low) | (s > high)
    pred = s > high
    return dict(n=len(y), human=int(sum(y == 0)), auc=float(roc_auc_score(y, s)),
                binary_accuracy=float(np.mean((s > mid) == y)),
                binary_balanced_accuracy=float(np.mean([np.mean((s[y == c] > mid) == c) for c in (0, 1)])),
                decisions=int(called.sum()), correct=int(sum(called & (pred == y))),
                human_as_ai=int(sum(pred & (y == 0))), ai_as_human=int(sum((s < low) & (y == 1))))


def run(parent, output):
    output.mkdir(exist_ok=False, parents=True)
    hashes, report = {}, {}
    for lang in ("fa", "en"):
        parts = partitions(parent, lang)
        train, y = next(parts)
        val, vy = next(parts)
        baseline = load_model(lang)
        models = fit_models(train, y)
        expert = choose(scores(val, baseline, models), vy)
        print(lang, len(train), len(val), expert, flush=True)
        path = output / f"style_{lang}.joblib"
        joblib.dump(dict(expert, models=models), path, compress=3)
        hashes[lang] = hashlib.sha256(path.read_bytes()).hexdigest()
        test, ty = next(parts)
        values = scores(test, baseline, models)
        old = baseline.metadata["thresholds"]
        mid, margin = old["ai_threshold"], old["uncertainty_margin"]
        summary = dict(train=len(train), validation=len(val), **expert)
        for length in (0, 35, 90):
            mask = np.array([count_words(t) >= length for t in test])
            summary[str(length)] = dict(
                baseline=metrics(ty[mask], values[mask, 0], mid-margin, mid+margin, mid),
                ensemble=metrics(ty[mask], values[mask] @ expert["weights"],
                                 expert["low"], expert["high"], expert["midpoint"]))
        print(json.dumps(summary), flush=True)
        report[lang] = summary
    (output / "expert_hashes.py").write_text("EXPERT_HASHES = " + repr(hashes) + "\n", encoding="ascii")
    (output / "style_metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        run(args.parent, args.output)
