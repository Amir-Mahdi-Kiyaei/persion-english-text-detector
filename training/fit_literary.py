"""Reproduce the two offline genre classifiers from training partitions."""
import csv
import hashlib
import json
from pathlib import Path
import sys
import zipfile

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from threadpoolctl import threadpool_limits

from src.corpus_split import _words
from src.style_signal import load_expert, tidy
from src.utils import count_words
from .genre_data import verify
from .narrative_data import bucket


def extra_prose(snapshot, reserved):
    with (snapshot / "cpers").open(encoding="utf8") as handle:
        for record in csv.DictReader(handle):
            text = tidy(record["Text"])
            if (12 <= count_words(text) < 35 and _words(text) not in reserved
                    and bucket("cpers:" + str(_words(text[:40]))) == 0):
                yield text, 0, "cpers"
    with zipfile.ZipFile(snapshot / "mizan") as archive, archive.open("mizan/mizan_fa.txt") as stream:
        for i, raw in enumerate(stream):
            if i % 400 == 125:
                chunk = []
            if 125 <= i % 400 < 138:
                chunk.append(raw.decode("utf8").strip())
            if i % 400 == 137 and bucket("mizan:" + str(_words(str(i // 8000)))) == 0:
                yield tidy(" ".join(chunk)), 0, "mizan"


def train(work, snapshot, output, lang):
    data = json.loads((work / f"{lang}.json").read_text("utf8"))
    rows = [row for parts in data.values() for row in parts[0]]
    if lang == "fa":
        reserved = {_words(t) for parts in data.values() for part in parts for t, _, _ in part}
        rows.extend(extra_prose(snapshot, reserved))
        categories = {"cpers": 2, "mizan": 1, "literature": 1}
        targets = [categories.get(source, 0) for _, _, source in rows]
    else:
        targets = [int(y and source.startswith(("collab-", "story-"))) for _, y, source in rows]
    model = make_pipeline(
        TfidfVectorizer(analyzer="char", ngram_range=(2, 4), min_df=5,
                        max_features=80000 if lang == "fa" else 65000, sublinear_tf=True),
        LogisticRegression(C=8, class_weight="balanced", random_state=10),
    )
    model.fit([t for t, _, _ in rows], targets)
    prior = load_expert(lang)
    if prior["version"] not in {"3.0", "3.1"}:
        raise ValueError("Requires the expanded ensemble")
    path = output / f"style_{lang}.joblib"
    joblib.dump(dict(prior, version="3.1", literary=model), path, compress=3)
    print(lang, len(rows), hashlib.sha256(path.read_bytes()).hexdigest())


if __name__ == "__main__":
    work, snapshots, output = map(Path, sys.argv[1:])
    verify(snapshots)
    output.mkdir(exist_ok=False)
    with threadpool_limits(limits=1):
        for language in ("fa", "en"):
            train(work, snapshots, output, language)
