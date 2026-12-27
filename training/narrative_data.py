"""Read local, pinned Persian long-form examples. Keep groups disjoint from old splits."""
import csv
import gzip
import hashlib
import io
import json
import re
import zipfile
import zlib
from random import Random

from src.corpus_split import _words
from src.narrative import eligible, split
from .genre_data import tidy, verify


def bucket(key):
    i = int(hashlib.sha256(key.encode()).hexdigest(), 16) % 10
    return 0 if i < 7 else 1 if i < 8 else 2


def shorten(text):
    parts = split(tidy(text))
    while parts and len(" ".join(parts).split()) > 340:
        parts.pop()
    return " ".join(parts)


def records(root):
    verify(root)
    with zipfile.ZipFile(root / "mizan") as archive, archive.open("mizan/mizan_fa.txt") as stream:
        for i, raw in enumerate(stream):
            if i % 400 == 50:
                chunk = []
            if 50 <= i % 400 < 99:
                chunk.append(raw.decode("utf8").strip())
            if i % 400 == 98:
                group = "mizan:" + str(_words(str(i // 8000)))
                yield group, "literature", 0, shorten(" ".join(chunk))
    # Public pre-2022 blog snapshot, first 32 MiB of the original archive.
    raw = (root / "blogpiece").read_bytes()
    if hashlib.sha256(raw).hexdigest() != "93c8dee05f158e63de680a3728614b2323196e0f7c6f0baf9da32283420c04a8":
        raise ValueError("Unexpected blog snapshot")
    data = zlib.decompressobj(-15).decompress(raw[67:], 180_000_000)
    csv.field_size_limit(2000000)
    for row in csv.reader(io.StringIO(data[:data.rfind(b"\n")].decode("utf8")), strict=True):
        if len(row) != 1:
            continue
        text = row[0][:4000]
        if re.search(r'https?:|@|\d{5,}|[A-Za-z]{4,}', text):
            continue
        if len(text.split()) < 120:
            continue
        text = tidy(text)
        parts = split(text)
        if len(parts) > 6:
            yield "blog:" + str(_words(text)[:14]), "blog", 0, shorten(" ".join(parts[1:]))
    with gzip.open(root / "dpo", "rt", encoding="utf8") as stream:
        for row in csv.DictReader(stream):
            prompt = row["instruction"][:200]
            if not re.search("داستان|خاطره|روایت|ماجرا|قصه|شخصیت|گفتگو|گفت‌وگو|اول شخص|سوم شخص", prompt):
                continue
            for field in ("good", "output"):
                text = row[field]
                if re.search(r"[a-zA-Z]{5}|https?://|[{<>}]", text):
                    continue
                yield "dpo:" + str(_words(prompt)), "dpo-"+field, 1, shorten(text)
    with (root / "tiny").open(encoding="utf8") as stream:
        rows = list(csv.DictReader(stream))
    # Order candidates deterministically. Prior test excerpts are filtered below.
    Random(42091).shuffle(rows)
    used = 0
    for row in rows:
        text = row["Persian"].strip()
        if re.search("[a-zA-Z]{4}", text) or "ترجمه" in text[:70]:
            continue
        text = shorten(text)
        if eligible(text):
            yield "tiny:" + str(_words(row["English"][:100])), "tiny", 1, text
            used += 1
            if used >= 2200:
                break


def dataset(root, prior):
    splits = [[], [], []]
    seen = set()
    reserved = set()
    for key in prior:
        if len(key) >= 20:
            reserved.add(key[:20])
    for group, source, label, text in records(root):
        if not eligible(text):
            continue
        words = _words(text)
        if words[:20] in seen or (source == "tiny" and any(words[i:i+20] in reserved for i in range(len(words)-19))):
            continue
        seen.add(words[:20])
        splits[bucket(group)].append((text, label, source))
    return splits
