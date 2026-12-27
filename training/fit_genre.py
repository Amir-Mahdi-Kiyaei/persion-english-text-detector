"""Train a bilingual extension on verified local texts, never on user submissions."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, roc_auc_score
from sklearn.pipeline import FeatureUnion, make_pipeline
from threadpoolctl import threadpool_limits

from src.inference import load_model
from src.style_signal import StyleFeatures
from .fit_style_signal import partitions, scores
from .genre_data import genre_splits, verify


def fit(train, labels):
    lexical = make_pipeline(FeatureUnion([
        ("char", TfidfVectorizer(analyzer="char", ngram_range=(2, 5), min_df=5,
                                 max_features=150000, sublinear_tf=True, dtype=np.float32)),
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=4, max_features=50000,
                                 sublinear_tf=True, dtype=np.float32)),
    ]), LogisticRegression(C=9, solver="liblinear", class_weight="balanced", random_state=50))
    style = make_pipeline(StyleFeatures(), ExtraTreesClassifier(
        n_estimators=150, class_weight="balanced", min_samples_leaf=5, random_state=50))
    return [m.fit(train, labels) for m in (lexical, style)]


def summarize(y, value, mid):
    return dict(n=len(y), human=int(sum(y == 0)), human_as_ai=int(sum((value > mid) & (y == 0))),
                ai_as_human=int(sum((value <= mid) & (y == 1))),
                balanced_accuracy=float(balanced_accuracy_score(y, value > mid)),
                accuracy=float(np.mean((value > mid) == y)), auc=float(roc_auc_score(y, value)))


def select(inputs):
    best = None
    for a in range(0, 7):
        for b in range(1, 11-a):
            w = np.array([a, b, 10-a-b]) / 10
            estimates = [(y, values @ w) for y, values in inputs]
            grid = np.arange(.30, .721, .005)
            losses = []
            for y, s in estimates:
                h, m = np.sort(s[y == 0]), np.sort(s[y == 1])
                losses.append((1 - h.searchsorted(grid, "right")/len(h) + m.searchsorted(grid, "right")/len(m))/2)
            loss = np.mean(losses, axis=0) + .15 * np.max(losses, axis=0)
            idx = int(loss.argmin())
            key = (loss[idx], -sum(roc_auc_score(y, s) for y, s in estimates))
            if best is None or key < best[0]:
                mid = float(grid[idx])
                margin = float(np.quantile(np.abs(np.concatenate([s for _, s in estimates])-mid), .20))
                best = key, dict(mix=w.tolist(), midpoint=mid, low=max(0.,mid-margin), high=min(1.,mid+margin))
    return best[1]


def train_one(lang, parent, root, output):
    original = list(partitions(parent, lang))
    extra = genre_splits(root, lang, original)
    # For a re-fit use the exact 0.3.1 model files, or the embedded prior models.
    from src.style_signal import load_expert
    current = load_expert(lang)
    old = dict(current["prior"], models=current["models"][:2]) if "prior" in current else current
    baseline = load_model(lang)
    train, labels = original[0]
    print(lang, "training", len(train), len(extra[0]), flush=True)
    new = fit(train + [t for t, _, _ in extra[0]], np.r_[labels, [y for _, y, _ in extra[0]]])

    def values(index):
        texts, y = original[index]
        for sample, target in [(texts, y), ([s for s, _, _ in extra[index]], np.array([l for _, l, _ in extra[index]]))]:
            old_scores = scores(sample, baseline, old["models"]) @ old["weights"]
            yield target, np.column_stack([old_scores, *(m.predict_proba(sample)[:, 1] for m in new)])

    config = select(list(values(1)))
    weights = [w * config["mix"][0] for w in old["weights"]] + config["mix"][1:]
    artifact = dict(**config, models=old["models"] + new, weights=weights, version="2.0",
                    prior={k: v for k,v in old.items() if k != "models"})
    path = output / f"style_{lang}.joblib"
    joblib.dump(artifact, path, compress=3)
    metrics = dict(**config, weights=weights, sources=[Counter(source for _, _, source in part) for part in extra])
    for name, (y, matrix) in zip(("original", "extra"), values(2), strict=True):
        def compare(mask):
            return dict(old=summarize(y[mask], matrix[mask, 0], old["midpoint"]),
                        new=summarize(y[mask], matrix[mask] @ config["mix"], config["midpoint"]))
        metrics[name] = compare(slice(None))
        if name == "extra":
            stories = np.array([s in {"tiny", "mizan"} or s.startswith(("collab","dpo")) for _, _, s in extra[2]])
            metrics["story"] = compare(stories)
            metrics["conversation_and_personal"] = compare(~stories)
    print(lang, json.dumps(metrics), path.stat().st_size, flush=True)
    return metrics, hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("parent", "snapshots", "output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    verify(args.snapshots)
    args.output.mkdir(exist_ok=False)
    report, digests = {}, {}
    with threadpool_limits(limits=1):
        for language in ("fa", "en"):
            report[language], digests[language] = train_one(language, args.parent, args.snapshots, args.output)
    (args.output / "expert_hashes.py").write_text("EXPERT_HASHES = " + repr(digests) + "\n", encoding="ascii")
    (args.output / "genre_metrics.json").write_text(json.dumps(report, indent=2), encoding="utf8")
