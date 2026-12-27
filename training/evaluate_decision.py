"""Evaluate default pasted-text decisions using the local frozen public splits."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path

from threadpoolctl import threadpool_limits

from src.application import AnalysisOptions, AnalysisService
from src.document_reader import read_text
from src.utils import count_words
from .fit_style_signal import partitions


def evaluate(parent, language):
    _, _, (texts, labels) = partitions(parent, language)
    service = AnalysisService()
    options = AnalysisOptions(provenance=False, academic_quality=False)
    # Keep the same verified model objects throughout this offline benchmark.
    bundles = {lang: service.agent._load_model(lang) for lang in ("fa", "en")}
    service.agent._load_model = bundles.__getitem__
    groups = {"35-89": Counter(), "90+": Counter()}
    for text, label in zip(texts, labels):
        words = count_words(text)
        if words < 35:
            continue
        group = groups["35-89" if words < 90 else "90+"]
        detection = service.analyze_document(read_text(text), options=options).detection_result
        decision = detection.model_decision
        expected = "ai" if label else "human"
        actual = decision.classification.removesuffix("_like") if decision else "unscored"
        group[expected + "_as_" + actual] += 1
    return groups


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        report = {lang: evaluate(args.parent, lang) for lang in ("fa", "en")}
    print(report)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
