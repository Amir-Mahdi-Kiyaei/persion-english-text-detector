"""Train an additional Persian document-level classifier without using application inputs."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from random import Random

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from threadpoolctl import threadpool_limits

from src.corpus_split import _words
from src.narrative import mechanics
from .fit_style_signal import partitions
from .genre_data import genre_splits
from .narrative_data import dataset


def fit(parts, out):
    train, val, test = parts
    human = [mechanics(s) for s,y,_ in train if not y]
    stories = Path(__file__).with_name("synthetic_fa.txt").read_text("utf8").splitlines()
    rng = Random(373)
    blocks = [" ".join(rng.sample(stories, rng.randint(3,5))) for _ in range(240)]
    ai = [mechanics(s) for s in blocks] + [mechanics(s) for s,y,_ in train if y]
    clf = HistGradientBoostingClassifier(max_iter=85, max_leaf_nodes=10, random_state=42)
    clf.fit(human + ai, [0]*len(human) + [1]*len(ai))
    negatives = clf.predict_proba([mechanics(t) for t,y,_ in val if not y])[:,1]
    cutoff = max(.99, float(negatives.max()))
    out.mkdir(exist_ok=False)
    path = out / "narrative_fa.joblib"
    joblib.dump({"model":clf, "cutoff":cutoff}, path, compress=3)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    report = dict(sha256=digest, cutoff=cutoff, sources=[Counter(k for _,_,k in part) for part in parts])
    for name, rows in (("validation",val), ("test",test)):
        s = clf.predict_proba([mechanics(t) for t,_,_ in rows])[:,1]
        report[name] = dict(Counter(k for (_,_,k), score in zip(rows,s) if score > cutoff))
    (out / "narrative_metrics.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in ("parent","snapshots","output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    original = list(partitions(args.parent,"fa"))
    previous = genre_splits(args.snapshots, "fa", original)
    parts = dataset(args.snapshots, [_words(t) for p in previous for t,_,_ in p])
    with threadpool_limits(limits=1):
        fit(parts,args.output)
