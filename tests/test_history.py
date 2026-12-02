from acp_landscape.history import counts_over_time, presence_spans, summarize

VERSIONS = [
    ("2026-01-01", "c1", {"a", "b"}),
    ("2026-02-01", "c2", {"a"}),          # b removed
    ("2026-03-01", "c3", {"a", "b", "c"}),  # b relisted, c added
    ("2026-04-01", "c4", {"b", "c"}),     # a removed for good
]


def test_presence_spans_record_each_stay_on_the_list():
    spans = presence_spans(VERSIONS)
    assert spans["a"] == [{"start": "2026-01-01", "start_commit": "c1", "end": "2026-04-01", "end_commit": "c4"}]
    assert [(s["start"], s["end"]) for s in spans["b"]] == [("2026-01-01", "2026-02-01"), ("2026-03-01", None)]
    assert spans["c"] == [{"start": "2026-03-01", "start_commit": "c3", "end": None, "end_commit": None}]


def test_summarize_distinguishes_removed_from_present_and_counts_relistings():
    spans = presence_spans(VERSIONS)
    a, b = summarize(spans["a"]), summarize(spans["b"])
    assert a["present"] is False and a["removed_at"] == "2026-04-01" and a["times_relisted"] == 0
    assert b["present"] is True and b["removed_at"] is None and b["times_relisted"] == 1
    assert b["first_seen_at"] == "2026-01-01"


def test_counts_over_time():
    assert [n for _, _, n in counts_over_time(VERSIONS)] == [2, 1, 3, 2]


def test_empty_history():
    assert presence_spans([]) == {}
