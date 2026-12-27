from types import SimpleNamespace
import numpy as np

from src import narrative
from src.model_decision import ModelDecision


def test_whitespace_stability_and_name_independence():
    text = "شهرام رفت و کتاب را خرید. سپس برگشت و مدتی برای بچه‌ها قصه خواند. " * 12
    assert narrative.eligible(text)
    assert narrative.mechanics(text) == narrative.mechanics(text.replace("شهرام", "پژمان").replace(". ", ".\n\n"))
    assert not narrative.eligible("باران آمد.")
    assert not narrative.eligible("این یک جمله توصیفی است. " * 45)


def test_no_change_for_weak_signal_or_missing_model(monkeypatch):
    text = "کودک دوید و در را باز کرد. بعد برگشت و کنار پنجره ایستاد. " * 16
    base = ModelDecision(.25, .525, 208)
    segment = SimpleNamespace(language="fa", analyzable=True, model_decision=base)
    fake = SimpleNamespace(predict_proba=lambda _: np.array([[.01,.99]]))
    monkeypatch.setattr(narrative, "load_narrative", lambda: {"model":fake,"cutoff":.99})
    assert narrative.reconsider(text, base, [segment], []) is base
    fake.predict_proba = lambda _: np.array([[.005,.995]])
    short = ModelDecision(.25, .525, 159)
    assert narrative.reconsider(text, short, [segment], []) is short
    changed = narrative.reconsider(text, base, [segment], [])
    assert changed.classification == "ai_like"
    assert ModelDecision.restore(changed.to_dict()) == changed
    segment.language = "en"
    assert narrative.reconsider(text, base, [segment], []) is base
    segment.language = "fa"
    warnings = []
    monkeypatch.setattr(narrative, "load_narrative", lambda: {})
    assert narrative.reconsider(text, base, [segment], warnings) is base
    assert warnings
