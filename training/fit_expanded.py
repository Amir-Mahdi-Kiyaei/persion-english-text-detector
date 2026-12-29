"""Fit and evaluate bilingual candidates offline. Run after training.expanded_data."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

import joblib
import numpy as np
from scipy.sparse import vstack
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.feature_extraction.text import HashingVectorizer, TfidfTransformer, TfidfVectorizer
from sklearn.linear_model import LogisticRegression, SGDClassifier
from sklearn.pipeline import FeatureUnion, make_pipeline
from threadpoolctl import threadpool_limits

from src.style_signal import StyleFeatures, load_expert, tidy


def fit(rows):
    texts = [tidy(t) for t, _, _ in rows]
    labels = np.array([y for _, y, _ in rows])
    features = FeatureUnion([
        (kind, HashingVectorizer(analyzer=kind, ngram_range=span, n_features=size,
                                 norm=None, alternate_sign=False, dtype=np.float32))
        for kind, span, size in (("char", (3, 5), 2**19), ("word", (1, 2), 2**18))
    ])
    counts = vstack([features.transform(texts[i:i+500]) for i in range(0, len(texts), 500)])
    idf = TfidfTransformer(sublinear_tf=True)
    matrix = idf.fit_transform(counts)
    del counts
    linear = SGDClassifier(loss="log_loss", alpha=0.000003, average=True, max_iter=45,
                           class_weight="balanced", random_state=71, tol=0.0001)
    linear.fit(matrix, labels)
    del matrix
    style = make_pipeline(StyleFeatures(), HistGradientBoostingClassifier(
        max_iter=150, max_leaf_nodes=16, l2_regularization=1.5, class_weight="balanced",
        random_state=71, early_stopping=False))
    style.fit(texts, labels)
    return [make_pipeline(features, idf, linear), style]


def train(root, lang):
    data = json.loads((root / f"{lang}.json").read_text("utf8"))
    rows = [row for parts in data.values() for row in parts[0]]
    print(lang, "train", len(rows), Counter(k for _, _, k in rows), flush=True)
    old = load_expert(lang)
    if old["version"] not in {"2.0", "3.0", "3.1"}:
        raise ValueError("Missing version 2.0 base ensemble")
    new = fit(rows)
    gate = make_pipeline(
        TfidfVectorizer(analyzer="char", ngram_range=(2, 3), max_features=30000,
                        min_df=5, sublinear_tf=True),
        LogisticRegression(C=8, class_weight="balanced", random_state=10),
    )
    gate.fit([s for s, _, _ in rows],
             [key == "public" for key, parts in data.items() for _ in parts[0]])
    save_candidate(root, lang, old, new, gate)


def save_candidate(root, lang, old, new, gate):
    # Frozen development settings. Use a separate untouched audit for evaluation.
    lexical, style, threshold, cutoff = {
        "fa": (.5, .2, .54, .50),
        "en": (.4, .3, .55, .30),
    }[lang]
    candidate = dict(old, version="3.0", router=gate, route_cutoff=cutoff,
                     expanded=new, expanded_weights=[.3, lexical, style],
                     expanded_threshold=threshold)
    candidate.pop("literary", None)
    target = root / f"style_{lang}.joblib"
    joblib.dump(candidate, target, compress=3)
    print(lang, target.stat().st_size, hashlib.sha256(target.read_bytes()).hexdigest())


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        for language in sys.argv[2:]:
            train(Path(sys.argv[1]), language)
