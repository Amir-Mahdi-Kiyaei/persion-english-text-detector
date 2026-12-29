"""Optional full-document Persian narrative evidence, independent of proper names."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
import hashlib
import io
import re

from .model_decision import ModelDecision
from .paths import resource_path
from .utils import WORD_RE

SHA256 = "16e69bc2da3918efe864a83ba713c6e1a542986b13d255c7b5ac7eff7b487ea4"


@lru_cache(maxsize=1)
def load_narrative():
    import joblib
    with resource_path("models", "narrative_fa.joblib").open("rb") as stream:
        data = stream.read(4 * 1024 * 1024)
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("Narrative model hash mismatch")
    return joblib.load(io.BytesIO(data))


def reconsider(text, decision, segments, limitations):
    if (decision is None or decision.classification != "human_like"
            or decision.model not in {"Style Ensemble 2.0", "Style Ensemble 3.0", "Style Ensemble 3.1"} or decision.words < 160
            or len(text) > 24000 or any(s.language != "fa" for s in segments)
            or any(s.analyzable and not s.model_decision for s in segments)
            or not eligible(text)):
        return decision
    try:
        expert = load_narrative()
        score = float(expert["model"].predict_proba([mechanics(text)])[0, 1])
        if expert["cutoff"] < score <= 1:
            limitations.append("مدل روایت فارسی بر پایهٔ کل متن با میانگین قطعه‌ها اختلاف دارد. بازبینی انسانی لازم است.")
            return ModelDecision(score, expert["cutoff"], len(WORD_RE.findall(text)), "Narrative FA 1.0")
    except Exception:
        limitations.append("مدل مکمل روایت در دسترس نبود. امتیاز مدل اصلی حفظ شد.")
    return decision


PAST = re.compile(r"(?:بود|شد|کرد|گفت|رفت|آمد|دید|داد|گرفت|داشت|زد|خورد|رسید|برد|ماند|خواست|توانست|نشست|فهمید|شناخت|خوابید|بارید|کشید|پرسید|گذاشت|خواند|نوشت|شنید|خندید|ایستاد|گشت|داشت|بست|دانست|یافت|آورد|ساخت|افتاد|نشاندم|ترسید|دوید|گذشت)(?:م|ی|یم|ید|ند)?$")


def split(text):
    return [s.strip() for s in re.split(r'(?<=[.!؟?…])(?:[»”"])?\s+', " ".join(text.split())) if s.strip()]


def eligible(text):
    words = WORD_RE.findall(text)
    return (120 <= len(words) <= 1500 and len(split(text)) >= 5
            and sum(bool(PAST.search(w)) for w in words) >= max(4, len(words) * .025))


def mechanics(text):
    text = " ".join(text.split())
    words = WORD_RE.findall(text)
    n = len(words)
    marks = Counter(x for x in text if x in "؛،:؟!…«»()[]\".,-")
    joiners = [w for w in words if "‌" in w]
    sentences = split(text)
    punct = [sum(s.count(x) for x in "،؛:«»") for s in sentences]
    return [len(marks), len(set(w.split("‌")[-1] for w in joiners)), len(set(joiners)),
            len({x for x in marks if x in "؛،:«»…؟"}), len(joiners)/n,
            sum(marks.values())/n, sum(punct)/n, sum(x>0 for x in punct)/len(punct),
            sum(x>1 for x in punct)/len(punct),
            sum(w.startswith(("می‌","نمی‌")) for w in joiners)/max(1,len(joiners)),
            sum(w.endswith(("‌ها","‌های","‌ای","‌تر","‌ترین")) for w in joiners)/n,
            sum(w.endswith(("‌ام","‌ات","‌اش","‌مان","‌تان","‌شان")) for w in joiners)/n,
            sum("‌" in s for s in sentences)/len(sentences),
            sum(s.endswith(".") for s in sentences)/len(sentences),
            *(marks[x]/n for x in "؛،:؟!…«»()\".,-")]
