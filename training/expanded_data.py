"""Additional grouped samples from the pinned offline snapshots, for training only."""
import csv
import gzip
import json
from collections import Counter
from pathlib import Path
from random import Random
import re

from src.corpus_split import _words
from src.utils import count_words
from .fit_style_signal import partitions
from .genre_data import excerpt, genre_splits, verify
from .narrative_data import bucket, dataset, records
from src.narrative import eligible


def extra_english(root, rng):
    # Replay the original shuffle to reserve every prompt in the old benchmark.
    replay = Random(42091)
    with (root / "collab").open(encoding="utf8") as stream:
        rows = list(csv.DictReader(stream))
    replay.shuffle(rows)
    counts = Counter()
    reserved = set()
    pool = []
    for row in rows:
        author = row["author1"]
        if author not in {"llama", "olmo", "gemma", "mistral"}:
            continue
        key = "collab:" + str(_words(row["prompt"]))
        if counts[author] < 600:
            reserved.add(key)
            limit = replay.randint(65, 165)
            pair = [excerpt(row[k], limit, replay) for k in ("human_story", "llm_story")]
            if min(map(count_words, pair)) >= 35:
                counts[author] += 1
        else:
            pool.append((key, "story-" + author, row["human_story"], row["llm_story"]))
    with (root / "reddit").open(encoding="utf8") as stream:
        rows = [json.loads(line) for line in stream]
    replay.shuffle(rows)
    for row in rows:
        if not row["human_answers"] or not row["chatgpt_answers"]:
            continue
        key = "eli5:" + str(_words(row["question"]))
        answers = [row[k][0] for k in ("human_answers", "chatgpt_answers")]
        if counts["eli5"] < 1400:
            reserved.add(key)
            limit = replay.randint(65, 165)
            if min(count_words(excerpt(a, limit, replay)) for a in answers) >= 35:
                counts["eli5"] += 1
        else:
            pool.append((key, "discussion", *answers))
    for key, source, human, ai in pool:
        if key in reserved:
            continue
        limit = rng.randint(55, 230)
        pair = [excerpt(text, limit, rng) for text in (human, ai)]
        if min(map(count_words, pair)) >= 35:
            yield key, source, list(zip(pair, (0, 1)))


def extra_persian(root, rng):
    # Exclude prompts considered by either prior narrative sampler.
    stories = re.compile(r"داستان|خاطره|گفتگو|گفت و گو|گفت‌وگو|روایت|ماجرا|دیالوگ|مکالمه|رمان\b|شخصیت|قصه|نامه‌ای|نامه ای|اول شخص|سوم شخص")
    with gzip.open(root / "dpo", "rt", encoding="utf8") as stream:
        rows = list(csv.DictReader(stream))
    rng.shuffle(rows)
    for row in rows:
        prompt = row["instruction"][:200]
        if stories.search(prompt):
            continue
        field = rng.choice(("good", "output"))
        response = row[field]
        if re.search(r"[a-zA-Z]{5}|https?://|[{<>}]", response):
            continue
        sample = excerpt(response, rng.randint(60, 200), rng)
        if count_words(sample) >= 35:
            yield "dpo:" + str(_words(prompt)), "instruction-" + field, [(sample, 1)]
    with (root / "tone").open(encoding="utf8") as stream:
        for i, line in enumerate(stream):
            if i < 4000:
                continue
            value = re.sub(r"(?m)^\s*(?:کاربر|چت\s*بات|ربات|دستیار)\s*[:：]\s*", "", json.loads(line)["text"])
            sample = excerpt(value, rng.randint(50, 125), rng)
            if count_words(sample) >= 35:
                yield "tone:" + str(_words(sample[:45])), "chat", [(sample, 1)]
    for key, source, _, text in records(root):
        if source != "blog" or eligible(text):
            continue
        sample = excerpt(text, rng.randint(55, 190), rng)
        if count_words(sample) >= 35:
            yield key, "personal", [(sample, 0)]


def prepare(parent, root, lang):
    original = list(partitions(parent, lang))
    genre = genre_splits(root, lang, original)
    groups = {"public": [[(s, int(y), "general") for s, y in zip(*p)] for p in original],
              "genre": genre}
    if lang == "fa":
        groups["long"] = dataset(root, [_words(t) for part in genre for t, _, _ in part])
    seen = set()
    for parts in groups.values():
        for part in parts:
            for text, _, _ in part:
                words = _words(text)
                seen.add(words[:16])
    fresh = [[], [], []]
    counts = Counter()
    for group, source, samples in (extra_persian if lang == "fa" else extra_english)(root, Random(58671)):
        if counts[source] >= {"chat": 1200, "discussion": 5200, "personal": 3600}.get(source, 1800):
            continue
        keys = [_words(t)[:16] for t, _ in samples]
        if any(k in seen for k in keys) or len(set(keys)) != len(keys):
            continue
        seen.update(keys)
        counts[source] += 1
        fresh[bucket(group)].extend((s, y, source) for s, y in samples)
    groups["fresh"] = fresh
    return groups


if __name__ == "__main__":
    import sys
    parent, root, out = map(Path, sys.argv[1:])
    out.mkdir(exist_ok=True)
    verify(root)
    for language in ("en", "fa"):
        data = prepare(parent, root, language)
        print(language, {key: [len(p) for p in parts] for key, parts in data.items()}, flush=True)
        (out / f"{language}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
