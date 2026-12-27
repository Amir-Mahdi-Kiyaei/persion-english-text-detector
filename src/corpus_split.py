"""Leakage-aware partitions for authorized academic research corpora."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from math import ceil
from random import Random
import re
from unicodedata import normalize

from .schemas import AcademicDatasetRecord


_BASE_GROUP_FIELDS = ("document_id", "author_id_pseudonymous", "topic_id", "prompt_family", "source_hash")
_MISSING = {"not_applicable", "unknown", "none", "n/a"}
_WORDS = re.compile(r"[^\W_]+(?:‌[^\W_]+)*")
_PERSIAN_LETTERS = str.maketrans("يك", "یک")
_PARTITIONS = {"train": 0.60, "calibration": 0.15, "validation": 0.10, "test": 0.15}


@dataclass
class CorpusSplit:
    records: dict[str, list[AcademicDatasetRecord]]
    group_ids: dict[str, list[int]]
    audit: dict


def _words(text: str) -> tuple[str, ...]:
    return tuple(_WORDS.findall(normalize("NFKC", text).casefold().translate(_PERSIAN_LETTERS)))


def _group_records(records: list[AcademicDatasetRecord], threshold: float) -> tuple[dict[int, list[int]], dict]:
    parents = list(range(len(records)))

    def root(index: int) -> int:
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    def connect(left: int, right: int) -> None:
        left_root, right_root = sorted((root(left), root(right)))
        parents[right_root] = left_root

    distinct_sources = {
        record.source.strip().casefold() for record in records
        if record.source.strip().casefold() not in _MISSING
    }
    source_holdout_enabled = len(distinct_sources) >= len(_PARTITIONS)
    distinct_generators = {
        record.generator_family.strip().casefold() for record in records if record.label == "ai"
        and record.generator_family.strip().casefold() not in _MISSING
    }
    generator_holdout_enabled = len(distinct_generators) >= len(_PARTITIONS)
    distinct_years = {record.collection_date[:4] for record in records if record.collection_date[:4].isdigit()}
    time_holdout_enabled = len(distinct_years) >= len(_PARTITIONS)
    distinct_disciplines = {
        record.discipline.strip().casefold() for record in records
        if record.discipline.strip().casefold() not in _MISSING
    }
    discipline_holdout_enabled = len(distinct_disciplines) >= len(_PARTITIONS)
    optional_fields = []
    if source_holdout_enabled:
        optional_fields.append("source")
    if generator_holdout_enabled:
        optional_fields.append("generator_family")
    if time_holdout_enabled:
        optional_fields.append("collection_date_bucket")
    if discipline_holdout_enabled:
        optional_fields.append("discipline")
    group_fields = (*_BASE_GROUP_FIELDS, *optional_fields)
    seen: dict[tuple[str, str], int] = {}
    seen_text: dict[tuple[str, ...], int] = {}
    shingles: dict[int, set[tuple[str, ...]]] = {}
    exact_duplicates = 0
    for index, record in enumerate(records):
        for field in group_fields:
            value = (
                record.collection_date[:4] if field == "collection_date_bucket"
                else getattr(record, field)
            ).strip().casefold()
            if value in _MISSING:
                continue
            key = (field, value)
            connect(index, seen.setdefault(key, index))
        words = _words(record.text)
        if not words:
            raise ValueError("رکورد پژوهشی باید دست‌کم یک واژه قابل بررسی داشته باشد.")
        original = seen_text.setdefault(words, index)
        if original != index:
            if records[original].label != record.label:
                raise ValueError("رکوردهای متنی یکسان با برچسب متناقض نیازمند بازبینی‌اند.")
            connect(index, original)
            exact_duplicates += 1
        elif len(words) >= 8:
            shingles[index] = set(zip(words, words[1:], words[2:]))

    # A global prefix order enumerates every feasible Jaccard match. Common
    # shingles late in the order do not create an all-pairs candidate set.
    frequencies = Counter(shingle for items in shingles.values() for shingle in items)
    inverted: dict[tuple[str, ...], list[int]] = defaultdict(list)
    near_pairs = 0
    for current in sorted(shingles, key=lambda index: (len(shingles[index]), index)):
        current_shingles = shingles[current]
        minimum_length = ceil(threshold * len(current_shingles))
        prefix_size = len(current_shingles) - minimum_length + 1
        prefix = sorted(current_shingles, key=lambda shingle: (frequencies[shingle], shingle))[:prefix_size]
        candidates = {previous for token in prefix for previous in inverted[token]}
        for previous in sorted(candidates):
            previous_shingles = shingles[previous]
            if len(previous_shingles) >= minimum_length:
                similarity = len(previous_shingles & current_shingles) / len(previous_shingles | current_shingles)
                if similarity >= threshold:
                    connect(current, previous)
                    near_pairs += 1
        for token in prefix:
            inverted[token].append(current)

    groups: dict[int, list[int]] = defaultdict(list)
    for index in range(len(records)):
        groups[root(index)].append(index)
    return dict(groups), {
        "group_fields": list(group_fields),
        "source_holdout": "grouped" if source_holdout_enabled else "not_possible_fewer_than_four_distinct_sources",
        "generator_family_holdout": "grouped" if generator_holdout_enabled else "not_possible_fewer_than_four_ai_families",
        "time_range_holdout": "grouped_by_year" if time_holdout_enabled else "not_possible_fewer_than_four_years",
        "discipline_holdout": "grouped" if discipline_holdout_enabled else "not_possible_fewer_than_four_disciplines",
        "exact_duplicate_rows": exact_duplicates,
        "near_duplicate_pairs": near_pairs,
        "near_duplicate_method": "word_trigram_jaccard_prefix",
        "near_duplicate_threshold": threshold,
        "near_duplicate_minimum_words": 8,
        "connected_groups": len(groups),
    }


def split_academic_records(
    records: list[AcademicDatasetRecord], seed: int = 42, near_duplicate_threshold: float = 0.85,
) -> CorpusSplit:
    if not 0 < near_duplicate_threshold <= 1:
        raise ValueError("آستانه شباهت باید در بازه (۰، ۱] باشد.")
    groups, audit = _group_records(records, near_duplicate_threshold)
    if len(groups) < len(_PARTITIONS):
        raise ValueError("برای جداسازی منبع و کالیبراسیون دست‌کم چهار گروه مستقل لازم است.")
    targets = {name: fraction * len(records) for name, fraction in _PARTITIONS.items()}
    rng = Random(seed)
    by_labels: dict[frozenset[str], list[int]] = defaultdict(list)
    for key, group in sorted(groups.items()):
        by_labels[frozenset(records[index].label for index in group)].append(key)
    mixed_groups = by_labels[frozenset({"human", "ai"})]
    human_only = by_labels[frozenset({"human"})]
    ai_only = by_labels[frozenset({"ai"})]
    minimum_mixed = max(0, len(_PARTITIONS) - min(len(human_only), len(ai_only)))
    maximum_mixed = min(len(_PARTITIONS), len(mixed_groups))
    if minimum_mixed > maximum_mixed:
        raise ValueError("برای حضور هر دو برچسب در هر بخش، گروه‌های مستقل بیشتری لازم است.")

    best_distance = float("inf")
    best: dict[str, list[int]] | None = None
    for attempt in range(64):
        names = list(_PARTITIONS)
        for pool in (names, mixed_groups, human_only, ai_only):
            rng.shuffle(pool)
        mixed_count = minimum_mixed + attempt % (maximum_mixed - minimum_mixed + 1)
        paired_count = len(names) - mixed_count
        candidate = {name: [key] for name, key in zip(names[:mixed_count], mixed_groups[:mixed_count])}
        candidate.update({
            name: [human, ai]
            for name, human, ai in zip(names[mixed_count:], human_only[:paired_count], ai_only[:paired_count])
        })
        totals = {name: sum(len(groups[key]) for key in members) for name, members in candidate.items()}
        remaining = mixed_groups[mixed_count:] + human_only[paired_count:] + ai_only[paired_count:]
        rng.shuffle(remaining)
        for key in sorted(remaining, key=lambda index: -len(groups[index])):
            name = max(names, key=lambda target: targets[target] - totals[target])
            candidate[name].append(key)
            totals[name] += len(groups[key])
        distance = sum(abs(totals[name] - targets[name]) for name in names)
        if distance < best_distance:
            best = candidate
            best_distance = distance
    if best is None:
        raise ValueError("هیچ تقسیم مستقل با هر دو برچسب در هر بخش پیدا نشد. تنوع گروه‌ها را افزایش دهید.")

    split_records = {}
    split_group_ids = {}
    for name in _PARTITIONS:
        members = best[name]
        rows = sorted((index, key) for key in members for index in groups[key])
        split_records[name] = [records[index] for index, _ in rows]
        split_group_ids[name] = [key for _, key in rows]
    audit["partitions"] = {
        name: {"rows": len(split_records[name]), "groups": len(members)} for name, members in best.items()
    }
    audit["cross_partition_group_overlap"] = 0
    audit["seed"] = seed
    return CorpusSplit(split_records, split_group_ids, audit)
