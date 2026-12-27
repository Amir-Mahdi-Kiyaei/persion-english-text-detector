"""Descriptive agreement of research segments, never an authorship probability."""


def agreement(detection, complete=True):
    counts = {"human_like": 0, "ai_like": 0, "inconclusive": 0}
    votes = {p.segment_id: p for p in detection.research_predictions}
    languages = set()
    scored = 0
    for segment in detection.segments:
        vote = votes.get(segment.segment_id)
        key = "inconclusive"
        if vote and vote.score is not None:
            languages.add(vote.language)
            scored += segment.word_count
            if vote.classification in counts:
                key = vote.classification
        counts[key] += segment.word_count
    total = max(detection.word_count, sum(counts.values()))
    counts["inconclusive"] += total - sum(counts.values())
    if not complete:
        return "partial", counts
    if detection.language == "mixed" or len(languages) > 1:
        return "mixed", counts
    if scored < 90:
        return "insufficient", counts
    if counts["human_like"] and counts["ai_like"]:
        return "conflict", counts
    for label in ("human_like", "ai_like"):
        if counts[label] * 3 >= total * 2:
            return label, counts
    return "inconclusive", counts
