"""Local, experimental second opinion for the two pinned public baselines."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
import hashlib
import io
import math
import re
import unicodedata

import joblib
from sklearn.base import BaseEstimator, TransformerMixin

from .inference import BASELINE_DIGESTS, ModelUnavailable, Prediction
from .paths import resource_path
from .utils import WORD_RE


class StyleFeatures(BaseEstimator, TransformerMixin):
    """Length-normalized surface features, with no source or generator metadata."""

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        return [self.row(text) for text in X]

    @staticmethod
    def row(text):
        words = WORD_RE.findall(text.casefold())
        n = max(len(words), 1)
        counts = Counter(words)
        lengths = Counter(map(len, words))
        lines = [len(WORD_RE.findall(s)) for s in re.split(r"[.!?؟\n]+", text) if s.strip()]
        avg = sum(lines) / max(1, len(lines))
        return [
            len(counts) / n, sum(c == 1 for c in counts.values()) / n,
            max(counts.values(), default=0) / n,
            sum(map(len, words)) / n, *(lengths[i] / n for i in range(1, 10)),
            sum(w.isnumeric() for w in words) / n,
            sum(w.isupper() for w in text.split()) / n,
            sum(w.istitle() for w in text.split()) / n,
            sum(unicodedata.category(c).startswith("P") for c in text) / n,
            *(text.count(c) / n for c in "،,؛;:.!؟?«»()[]-–/‌\n\""),
            avg, math.sqrt(sum((i - avg)**2 for i in lines) / max(1, len(lines))),
            len(set(zip(words, words[1:]))) / max(1, n - 1),
        ]


def clean(text):
    return unicodedata.normalize("NFC", text).translate(str.maketrans("يك", "یک")).strip()


def tidy(text):
    """Canonical spacing shared by the new features and the offline sampler."""
    text = clean(text).replace("<newline>", " ").replace("’", "'")
    text = re.sub(r"\s+([.?!,;:،؟؛])", r"\1", text)
    text = re.sub(r"\s+(n't|'s|'ve|'m|'re|'ll|'d)\b", r"\1", text)
    return " ".join(text.split())


@lru_cache(maxsize=2)
def load_expert(language):
    from .expert_hashes import EXPERT_HASHES

    try:
        expected = EXPERT_HASHES[language]
        with resource_path("models", f"style_{language}.joblib").open("rb") as stream:
            data = stream.read(32 * 1024 * 1024 + 1)
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("unexpected expert")
        return joblib.load(io.BytesIO(data))
    except Exception as exc:
        raise ModelUnavailable("مدل مکمل در دسترس نیست یا با نسخهٔ ثبت‌شده مطابقت ندارد.") from exc


def resolve_literary_disagreement(expert, language, sample, prior, score, style_score):
    """Consult the genre classifier only when the two decisions differ."""
    mid = expert["midpoint"]
    if "literary" not in expert or (prior > mid) == (score > mid):
        return score
    if language == "fa" and prior <= mid and style_score < .5:
        if expert["literary"].predict_proba(sample)[0, 1] > .6:
            return prior
    if language == "en" and prior > mid:
        if expert["literary"].predict_proba(sample)[0, 1] >= .9:
            return prior
    return score


def refine(bundle, text, language, original):
    if bundle.metadata.get("artifact_sha256") != BASELINE_DIGESTS.get(language):
        return original, bundle.metadata
    if original.score_kind != "calibrated_probability" or original.score is None or not 0 <= original.score <= 1:
        raise ModelUnavailable("امتیاز پایه معتبر نیست.")
    expert = load_expert(language)
    weights = expert["weights"]
    score = weights[0] * original.score
    sample = [clean(text)]
    for weight, model in zip(weights[1:], expert["models"], strict=True):
        if weight:
            score += weight * float(model.predict_proba(sample)[0, 1])
    if "router" in expert and expert["router"].predict_proba(sample)[0, 1] < expert["route_cutoff"]:
        normalized = [tidy(text)]
        base, lexical, style = expert["expanded_weights"]
        linear, trees = expert["expanded"]
        prior = score
        style_score = float(trees.predict_proba(normalized)[0, 1])
        score = base * prior + lexical * float(linear.predict_proba(normalized)[0, 1]) + style * style_score
        # Align the decision boundaries before averaging differently routed segments.
        cut = expert["expanded_threshold"]
        mid = expert["midpoint"]
        score = score * mid / cut if score <= cut else mid + (score - cut) * (1 - mid) / (1 - cut)
        score = resolve_literary_disagreement(expert, language, sample, prior, score, style_score)
    if not math.isfinite(score) or not 0 <= score <= 1.00000001:
        raise ModelUnavailable("امتیاز ترکیبی معتبر نیست.")
    low, high = expert["low"], expert["high"]
    label = "human_like" if score < low else "ai_like" if score > high else "inconclusive"
    return Prediction(label, score, "ensemble_score", None), {
        **bundle.metadata, "model_name": "Style Ensemble", "model_version": expert.get("version", "1.0"),
        "thresholds": {"human_cutoff": low, "ai_cutoff": high, "ai_threshold": expert["midpoint"]},
    }
