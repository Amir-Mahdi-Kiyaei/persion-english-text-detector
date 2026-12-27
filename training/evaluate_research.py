"""Compare segment votes using the same ingestion, word limits and agreement rule."""
import argparse
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path

from threadpoolctl import threadpool_limits

from src.application import AnalysisOptions, AnalysisService
from src.document_reader import read_text
from src.inference import predict
from src.research_summary import agreement
from src.utils import count_words
from .fit_style_signal import partitions


def compare(parent, lang):
    _, _, (texts, labels) = partitions(parent, lang)
    service = AnalysisService()
    options = AnalysisOptions(provenance=False, academic_quality=False, research_mode=True)
    totals = {k: Counter() for k in ("baseline", "ensemble")}
    models = {k: service.agent._load_model(k) for k in ("fa", "en")}
    for text, y in zip(texts, labels):
        if count_words(text) < 90:
            continue
        document = read_text(text)
        result = service.analyze_document(document, options=options).detection_result
        old = []
        segments = {s.segment_id: s for s in result.segments}
        for vote in result.research_predictions:
            if vote.score is None:
                if vote.language in models and segments[vote.segment_id].analyzable:
                    raise RuntimeError(vote.abstention_reason)
                old.append(vote)
                continue
            if vote.score_kind != "ensemble_score":
                raise RuntimeError("Unexpected research model")
            base = predict(models[vote.language], segments[vote.segment_id].text, vote.language)
            old.append(replace(vote, classification=base.classification, score=base.score))
        for name, run in (("baseline", replace(result, research_predictions=old)), ("ensemble", result)):
            decision, _ = agreement(run, document.extraction_quality == "text_available")
            expected = "ai" if y else "human"
            actual = decision.removesuffix("_like") if decision in {"ai_like", "human_like"} else "unsure"
            totals[name][expected + "_as_" + actual] += 1
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        report = {lang: compare(args.parent, lang) for lang in ("fa", "en")}
    print(report)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
