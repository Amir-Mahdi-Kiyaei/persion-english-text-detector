"""Two-class style decision, independent of academic validation and research detail."""

from dataclasses import asdict, dataclass
from math import isfinite


@dataclass(frozen=True)
class ModelDecision:
    score: float
    threshold: float
    words: int
    model: str = "Style Ensemble 2.0"

    def __post_init__(self):
        if (not isfinite(self.score) or not 0 <= self.score <= 1 or
                not isfinite(self.threshold) or not 0 < self.threshold < 1 or
                type(self.words) is not int or self.words < 1):
            raise ValueError("Invalid model decision")

    @property
    def classification(self):
        return "ai_like" if self.score > self.threshold else "human_like"

    @property
    def label(self):
        return "هوش مصنوعی" if self.classification == "ai_like" else "انسانی"

    @property
    def detail(self):
        digits = str.maketrans("0123456789.", "۰۱۲۳۴۵۶۷۸۹٫")
        score, threshold = (f"{v * 100:.2f}".translate(digits) for v in (self.score, self.threshold))
        line = f"امتیاز مدل برای هوش مصنوعی {score}٪  ·  آستانهٔ تصمیم {threshold}٪"
        if self.model == "Narrative FA 1.0":
            line = "مدل روایت فارسی · " + line + " · مدل قطعه‌ها نتیجهٔ انسانی داده است."
        if abs(self.score - self.threshold) < .05:
            line += "  ·  نزدیک به مرز تصمیم"
        return line

    def to_dict(self):
        return {**asdict(self), "classification": self.classification}

    @classmethod
    def restore(cls, raw):
        if isinstance(raw, dict) and raw.get("model") in ("Style Ensemble 1.0", "Style Ensemble 2.0", "Style Ensemble 3.0", "Style Ensemble 3.1", "Narrative FA 1.0"):
            try:
                return cls(float(raw["score"]), float(raw["threshold"]), raw["words"], raw["model"])
            except (TypeError, ValueError, KeyError, OverflowError):
                pass
        return None


def summarize(segments):
    items = [s.model_decision for s in segments if s.model_decision is not None]
    if not items:
        return None
    if len(items) == 1:
        return items[0]
    words = sum(d.words for d in items)
    return ModelDecision(
        sum(d.score * d.words for d in items) / words,
        sum(d.threshold * d.words for d in items) / words,
        words,
        items[0].model,
    )
