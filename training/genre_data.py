"""Offline, deterministic sampling of the public genre snapshots. No user documents."""
import csv
from collections import defaultdict
import hashlib
import gzip
import json
from pathlib import Path
from random import Random
import re
import zipfile

from src.style_signal import clean
from src.utils import count_words
from src.corpus_split import _words


def verify(root):
    sources = json.loads(Path(__file__).with_name("genre_sources.json").read_text("utf8"))
    for key, meta in sources.items():
        with (root / key).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != meta["sha256"]:
                raise ValueError("Snapshot mismatch: " + key)


def tidy(text):
    text = clean(text).replace("<newline>", " ").replace("’", "'")
    text = re.sub(r"\s+([.?!,;:،؟؛])", r"\1", text)
    text = re.sub(r"\s+(n't|'s|'ve|'m|'re|'ll|'d)\b", r"\1", text)
    return " ".join(text.split())


def excerpt(text, length, rng):
    words = tidy(text).split()
    if len(words) <= length:
        return " ".join(words)
    starts = [0] + [i + 1 for i, w in enumerate(words[:-length]) if w.endswith((".", "!", "?", "؟"))]
    start = rng.choice(starts)
    part = words[start:start+length]
    for i in range(len(part)-1, max(34, len(part)-24), -1):
        if part[i].endswith((".", "!", "?", "؟")):
            return " ".join(part[:i+1])
    return " ".join(part)


def persian(root, rng):
    # Non-overlapping spans. Split by large blocks, never by individual sentences.
    with zipfile.ZipFile(root / "mizan") as archive, archive.open("mizan/mizan_fa.txt") as stream:
        chunk = []
        for i, raw in enumerate(stream):
            if i % 400 == 0:
                chunk = []
            if i % 400 < 19:
                chunk.append(raw.decode("utf8").strip())
            if i % 400 == 18:
                text = excerpt(" ".join(chunk), rng.randint(50, 145), rng)
                if count_words(text) >= 35 and len(re.findall("[آ-ی]", text)) > len(text)*.45:
                    yield "mizan", str(i // 8000), [(text, 0)]
    with (root / "tiny").open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    rng.shuffle(rows)
    n = 0
    for row in rows:
        text = row["Persian"].strip()
        text = re.sub(r"^[^\n]{0,80}(?:ترجمه|فارسی)[^\n]{0,40}[:：]\s*", "", text)
        if "ترجمه" in text[:70] or re.search("[a-zA-Z]{4}", text):
            continue
        text = excerpt(text, rng.randint(50, 145), rng)
        if count_words(text) >= 35:
            yield "tiny", row["English"][:100], [(text, 1)]
            n += 1
            if n >= 2550:
                break
    with (root / "cpers").open(encoding="utf8") as f:
        for row in csv.DictReader(f):
            text = tidy(row["Text"])
            if count_words(text) >= 35:
                yield "cpers", text[:40], [(text, 0)]
    for name in ("dev", "shek"):
        groups = defaultdict(list)
        for line in (root / name).read_text("utf8").splitlines():
            if len(line.split("\t")) != 5:
                continue
            orig, _, standard, genre, source = line.split("\t")
            if "تلگرامی" in genre:
                continue
            group = genre + source
            parts = groups[group]
            parts.append((orig, standard))
            if sum(len(a.split()) for a, _ in parts) >= 47:
                samples = [tidy(" ".join(x)) for x in zip(*parts)]
                key = group if "رمان" in genre else samples[0][:40]
                yield "shek", key, [(s, 0) for s in samples if count_words(s) >= 35]
                parts.clear()
    with (root / "tone").open(encoding="utf8") as f:
        used = set()
        for line in f:
            value = re.sub(r"(?m)^\s*(?:کاربر|چت\s*بات|ربات|دستیار)\s*[:：]\s*", "", json.loads(line)["text"])
            text = excerpt(value, rng.randint(50, 125), rng)
            key = text[:45]
            if count_words(text) >= 35 and key not in used:
                yield "tone", key, [(text, 1)]
                used.add(key)
                if len(used) >= 1800:
                    break
    # Directly generated Persian narratives complement translated children's stories.
    with gzip.open(root / "dpo", "rt", encoding="utf8") as f:
        tasks = re.compile(r"داستان|خاطره|گفتگو|گفت و گو|گفت‌وگو|روایت|ماجرا|دیالوگ|مکالمه|رمان\b|شخصیت|قصه|نامه‌ای|نامه ای|اول شخص|سوم شخص")
        for row in csv.DictReader(f):
            prompt = row["instruction"][:200]
            if not tasks.search(prompt):
                continue
            for key in ("good", "output"):
                response = row[key].strip()
                if re.search(r"[a-zA-Z]{5}|https?://|[{<>}]", response):
                    continue
                text = excerpt(response, rng.randint(48, 130), rng)
                if count_words(text) >= 35:
                    yield "dpo-" + key, prompt, [(text, 1)]


def english(root, rng):
    with (root / "collab").open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    rng.shuffle(rows)
    authors = defaultdict(int)
    for row in rows:
        author = row["author1"]
        if author not in {"llama", "olmo", "gemma", "mistral"} or authors[author] >= 600:
            continue
        limit = rng.randint(65, 165)
        pair = [(excerpt(row[k], limit, rng), y) for y, k in enumerate(("human_story", "llm_story"))]
        if min(count_words(s) for s, _ in pair) >= 35:
            authors[author] += 1
            yield "collab-" + author, row["prompt"], pair
    with (root / "reddit").open(encoding="utf8") as f:
        rows = [json.loads(line) for line in f]
    rng.shuffle(rows)
    n = 0
    for row in rows:
        if not row["human_answers"] or not row["chatgpt_answers"]:
            continue
        limit = rng.randint(65, 165)
        pair = [(excerpt(row[k][0], limit, rng), y)
                for y, k in enumerate(("human_answers", "chatgpt_answers"))]
        if min(count_words(s) for s, _ in pair) >= 35:
            yield "eli5", row["question"], pair
            n += 1
            if n >= 1400:
                break


def genre_splits(root, lang, original):
    rng = Random(42091)
    seen = {_words(t) for texts, _ in original for t in texts}
    parts = [[], [], []]
    for source, group, samples in (persian if lang == "fa" else english)(root, rng):
        if not samples:
            continue
        key = source.split("-")[0] + ":" + str(_words(group))
        bucket = int(hashlib.sha256(key.encode()).hexdigest(), 16) % 10
        part = parts[0 if bucket < 7 else 1 if bucket < 8 else 2]
        for text, y in samples:
            key = _words(text)
            if key and key not in seen:
                seen.add(key)
                part.append((text, y, source))
    return parts
