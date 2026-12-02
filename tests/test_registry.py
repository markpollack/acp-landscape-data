from acp_landscape.registry import lineage, listing_events, quarantine_history, registry_path


def ev(status, path, from_path=None, date="2026-01-01", commit="c"):
    e = {"status": status, "path": path, "date": date, "commit": commit}
    if from_path:
        e["from_path"] = from_path
    return e


def test_registry_path_tells_listed_from_parked_and_ignores_other_files():
    assert registry_path("goose/agent.json") == ("listed", "goose")
    assert registry_path("_not_yet_unsupported/goose/agent.json") == ("parked", "goose")
    assert registry_path("_staging/agent.json") == (None, None)
    assert registry_path("goose/icon.svg") == (None, None)
    assert registry_path("agent.json") == (None, None)


def test_listing_events_cover_add_remove_rename_park_and_unpark():
    events = listing_events([
        ev("A", "goose/agent.json"),
        ev("R", "_parked/goose/agent.json", "goose/agent.json"),
        ev("R", "goose/agent.json", "_parked/goose/agent.json"),
        ev("R", "junie/agent.json", "junie-acp/agent.json"),
        ev("D", "dimcode/agent.json"),
        ev("A", "_parked/new/agent.json"),
        ev("D", "_parked/old/agent.json"),
        ev("R", "_parked/x/agent.json", "_other/x/agent.json"),   # parked to parked: no event
    ])
    got = [(e["event"], e["agent_id"], e["from_id"], e["listed_delta"]) for e in events]
    assert got == [
        ("added", "goose", None, 1),
        ("parked", "goose", None, -1),
        ("unparked", "goose", "goose", 1),
        ("renamed", "junie", "junie-acp", 0),
        ("removed", "dimcode", None, -1),
        ("added_parked", "new", None, 0),
        ("deleted_parked", "old", None, 0),
    ]


def test_unparking_under_a_new_id_carries_the_old_id():
    [e] = listing_events([ev("R", "claude-code-acp/agent.json", "_parked/claude/agent.json")])
    assert (e["event"], e["agent_id"], e["from_id"], e["listed_delta"]) == ("unparked", "claude-code-acp", "claude", 1)


def test_net_listed_count_matches_the_last_state():
    events = listing_events([
        ev("A", "a/agent.json"), ev("A", "b/agent.json"), ev("A", "c/agent.json"),
        ev("R", "_p/b/agent.json", "b/agent.json"), ev("D", "c/agent.json"),
        ev("R", "b2/agent.json", "_p/b/agent.json"), ev("R", "a2/agent.json", "a/agent.json"),
    ])
    assert sum(e["listed_delta"] for e in events) == 2     # a2 and b2


def test_lineage_follows_rename_chains_to_the_first_id():
    events = listing_events([
        ev("R", "claude/agent.json", "claude-code/agent.json"),
        ev("R", "_p/claude/agent.json", "claude/agent.json"),
        ev("R", "claude-code-acp/agent.json", "_p/claude/agent.json"),
        ev("R", "kilo/agent.json", "kilo-code/agent.json"),
    ])
    root = lineage(events)
    assert root["claude"] == "claude-code"
    assert root["claude-code-acp"] == "claude-code"
    assert root["kilo"] == "kilo-code"


def test_lineage_manual_previous_ids_join_a_delete_and_readd():
    events = listing_events([ev("R", "claude/agent.json", "claude-code/agent.json")])
    root = lineage(events, {"claude-acp": ["claude-code", "claude", "claude-code-acp"]})
    assert root["claude-acp"] == "claude-code"
    assert root["claude-code-acp"] == "claude-code"
    assert root["claude"] == "claude-code"
    assert "claude-code" not in root


def test_quarantine_history_keeps_spans_and_the_first_reason():
    versions = [
        ("2026-04-01", "q1", {"dimcode": "Postinstall script"}),
        ("2026-04-08", "q2", {"dimcode": "Postinstall script", "deepagents": "Missing npm dependency"}),
        ("2026-05-01", "q3", {"deepagents": "Missing npm dependency (still)"}),
        ("2026-06-01", "q4", {}),
        ("2026-07-01", "q5", {"deepagents": "Broken again"}),
    ]
    rows = quarantine_history(versions)
    got = [(r["agent_id"], r["quarantined_at"], r["released_at"], r["reason"]) for r in rows]
    assert got == [
        ("dimcode", "2026-04-01", "2026-05-01", "Postinstall script"),
        ("deepagents", "2026-04-08", "2026-06-01", "Missing npm dependency"),
        ("deepagents", "2026-07-01", None, "Broken again"),
    ]
