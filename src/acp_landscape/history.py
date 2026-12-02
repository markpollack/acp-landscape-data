"""Presence over time: when each entry of a list was first seen, left, and came back."""


def presence_spans(versions):
    """Spans of presence per key across ordered versions of a list.

    `versions` is a list of (date, commit, keys), oldest first. Returns
    {key: [ {start, start_commit, end, end_commit}, ... ]}, where `end` is the date of the first
    version without the key, or None when the key is in the newest version.
    """
    spans, current = {}, {}
    for date, commit, keys in versions:
        keys = set(keys)
        for k in keys - current.keys():
            current[k] = {"start": date, "start_commit": commit, "end": None, "end_commit": None}
        for k in list(current):
            if k not in keys:
                span = current.pop(k)
                span["end"], span["end_commit"] = date, commit
                spans.setdefault(k, []).append(span)
    for k, span in current.items():
        spans.setdefault(k, []).append(span)
    for k in spans:
        spans[k].sort(key=lambda s: s["start"])
    return spans


def summarize(spans):
    """first_seen, last_removed, present and times_relisted from a key's spans."""
    present = spans[-1]["end"] is None
    return {
        "first_seen_at": spans[0]["start"],
        "first_seen_commit": spans[0]["start_commit"],
        "removed_at": None if present else spans[-1]["end"],
        "removed_commit": None if present else spans[-1]["end_commit"],
        "present": present,
        "times_relisted": len(spans) - 1,
    }


def counts_over_time(versions):
    """[(date, commit, count)] — the list's size at each version."""
    return [(date, commit, len(set(keys))) for date, commit, keys in versions]
