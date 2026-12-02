"""End to end: a small raw snapshot plus classification files through build_tables and DuckDB."""

import gzip
import json

import duckdb
import pytest

from acp_landscape.build import Unclassified, build

PAGE = """## Editors and IDEs

- [Zed](https://zed.dev/docs)
- [Chrome ACP](https://github.com/x/chrome-acp) (Chrome extension)

## Desktop and Web

- [Kangaroo](https://github.com/k/kangaroo) — database IDE
- [fast-agent](https://github.com/evalstate/fast-agent) — framework
"""

HISTORY = [
    {"commit": "p1", "date": "2026-01-10T00:00:00+00:00", "entries": [
        {"entry_key": "zed.dev/docs", "name": "Zed", "section": "Editors and IDEs"},
        {"entry_key": "old.dev", "name": "Old", "section": "Desktop and Web"}]},
    {"commit": "p2", "date": "2026-03-01T00:00:00+00:00", "entries": [
        {"entry_key": "zed.dev/docs", "name": "Zed", "section": "Editors and IDEs"},
        {"entry_key": "github.com/x/chrome-acp", "name": "Chrome ACP", "section": "Editors and IDEs"},
        {"entry_key": "github.com/k/kangaroo", "name": "Kangaroo", "section": "Desktop and Web"},
        {"entry_key": "github.com/evalstate/fast-agent", "name": "fast-agent", "section": "Desktop and Web"}]},
]

GIT_EVENTS = [
    {"commit": "r1", "date": "2025-12-17T10:00:00+01:00", "status": "A", "path": "fast-agent/agent.json"},
    {"commit": "r1", "date": "2025-12-17T10:00:00+01:00", "status": "A", "path": "goner/agent.json"},
    {"commit": "r2", "date": "2026-04-04T10:00:00+00:00", "status": "D", "path": "goner/agent.json"},
]

CLASSIFICATION = {
    "clients.csv": "client_id,name,surface,category,editor_integration,host,coding_focus,origin,note\n"
                   "zed,Zed,in_editor,code_editor,native,,software_dev,company,\n"
                   "chrome-acp,Chrome ACP,outside_editor,browser,,Chrome,general,independent,\n"
                   "kangaroo,Kangaroo,in_editor,data_ide,native,,other_domain,independent,\n"
                   "fast-agent-client,fast-agent,outside_editor,framework,,,general,independent,\n",
    "listings.csv": "listing_key,section,name,client_id,role\n"
                    "editors-and-ides|https://zed.dev/docs,Editors and IDEs,Zed,zed,primary\n"
                    "editors-and-ides|https://github.com/x/chrome-acp,Editors and IDEs,Chrome ACP,chrome-acp,primary\n"
                    "desktop-and-web|https://github.com/k/kangaroo,Desktop and Web,Kangaroo,kangaroo,primary\n"
                    "desktop-and-web|https://github.com/evalstate/fast-agent,Desktop and Web,fast-agent,"
                    "fast-agent-client,primary\n",
    "repo_overrides.csv": "client_id,github_repo,reason\n",
    "agents.csv": "agent_id,kind,maker,maker_type,previous_ids,note\n"
                  "fast-agent,framework,fast-agent,independent,,\n",
    "removals.csv": "agent_id,commit,reason_kind,summary\n"
                    "goner,r2,failed_checks,failed the auth check\n",
    "identity.csv": "source,entry_ref,same_as_source,same_as_ref,relation,note\n",
    "queue.csv": "pr,subject,kind,community_adapter,maker,note\n"
                 "7,new-agent,coding_agent,false,,\n",
    "agents_page.csv": "entry_ref,kind,note\n"
                       "openhands.dev/acp,coding_agent,\n"
                       "fast-agent.ai/acp,general_agent,\n",
}


@pytest.fixture
def root(tmp_path):
    raw = tmp_path / "snapshots" / "2026-11-23" / "raw"
    (raw / "clients-page").mkdir(parents=True)
    (raw / "clients-page" / "clients.mdx").write_text(PAGE)
    with gzip.open(raw / "clients-page" / "versions.jsonl.gz", "wt") as f:
        for h in HISTORY:
            text = "".join(f"## {e['section']}\n\n- [{e['name']}](https://{e['entry_key']})\n\n" for e in h["entries"])
            f.write(json.dumps({"commit": h["commit"], "date": h["date"], "path": "clients.mdx", "text": text}) + "\n")
    reg = raw / "registry"
    (reg / "agents").mkdir(parents=True)
    (reg / "agents" / "fast-agent.json").write_text(json.dumps({
        "id": "fast-agent", "name": "fast-agent", "version": "0.10", "description": "Agents",
        "license": "Apache 2.0", "repository": "https://github.com/evalstate/fast-agent",
        "website": "https://fast-agent.ai",
        "distribution": {"uvx": {"package": "fast-agent-acp"}}}))
    (reg / "quarantine.json").write_text(json.dumps({"fast-agent": "Missing npm dependency"}))
    write_jsonl(reg / "git-events.jsonl", GIT_EVENTS)
    write_jsonl(reg / "removal-commits.jsonl", [{"commit": "r2", "subject": "Remove goner (#9)", "body": "",
                                                 "pr": 9, "pr_title": "Remove goner", "pr_body": "fails"}])
    write_jsonl(reg / "quarantine-history.jsonl", [
        {"commit": "q1", "date": "2026-08-06T00:00:00+00:00", "quarantine": {"fast-agent": "Missing npm dependency"}}])
    (reg / "open-prs.json").write_text(json.dumps([{
        "number": 7, "title": "Add new-agent", "url": "u", "author": {"login": "someone"},
        "createdAt": "2026-11-03T00:00:00Z", "updatedAt": "2026-11-04T00:00:00Z", "isDraft": False,
        "reviewDecision": "", "labels": [], "files": [{"path": "new-agent/agent.json"}], "body": ""}]))
    (reg / "merged-prs.json").write_text(json.dumps([{
        "number": 1, "title": "Add fast-agent", "createdAt": "2025-12-17T08:00:00Z",
        "mergedAt": "2025-12-17T09:12:00Z", "author": {"login": "a"}, "files": [{"path": "fast-agent/agent.json"}]}]))
    (reg / "closed-prs.json").write_text(json.dumps([
        {"number": 1, "title": "Add fast-agent", "createdAt": "2025-12-17T08:00:00Z", "closedAt": "2025-12-17T09:12:00Z",
         "author": {"login": "a"}, "files": [], "state": "MERGED"},
        {"number": 2, "title": "Add spam", "createdAt": "2026-01-01T00:00:00Z", "closedAt": "2026-01-03T00:00:00Z",
         "author": {"login": "b"}, "files": [], "state": "CLOSED"}]))
    write_jsonl(raw / "github-repos.jsonl", [
        {"repo": "evalstate/fast-agent", "found": True, "stargazers_count": 3000, "forks_count": 1,
         "created_at": "2025-01-01T00:00:00Z", "pushed_at": "2026-11-01T00:00:00Z", "language": "Python",
         "archived": False, "license": "Apache-2.0", "owner_type": "User", "description": "fast agents"},
        {"repo": "k/kangaroo", "found": False}])
    (raw / "manifest.json").write_text(json.dumps({"collected_at": "2026-11-23T15:00:00+00:00", "sources": {
        "registry": {"commit": "r2", "committed_at": "2026-11-23"},
        "clients-page": {"commit": "p2", "committed_at": "2026-11-23"}}}))
    (raw / "agents-page").mkdir()
    agents_text = "- [fast-agent](https://fast-agent.ai/acp) — agents\n- [OpenHands](https://openhands.dev/acp)\n"
    (raw / "agents-page" / "agents.mdx").write_text(agents_text)
    with gzip.open(raw / "agents-page" / "versions.jsonl.gz", "wt") as f:
        f.write(json.dumps({"commit": "a1", "date": "2025-10-01T00:00:00+00:00", "path": "agents.mdx",
                            "text": agents_text}) + "\n")
    (raw / "registry-feeds").mkdir()
    (raw / "registry-feeds" / "registry.json").write_text(json.dumps({"agents": [{"id": "fast-agent", "version": "0.10"}]}))
    (raw / "registry-feeds" / "registry-for-jetbrains-air.json").write_text(json.dumps({"agents": []}))
    cls = tmp_path / "classification"
    cls.mkdir()
    for name, text in CLASSIFICATION.items():
        (cls / name).write_text(text)
    return tmp_path


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def test_build_produces_dated_tables_and_a_queryable_database(root):
    tables, db = build(root, "2026-11-23")
    clients = {c["client_id"]: c for c in tables["clients"]}
    assert clients["zed"]["first_listed_at"] == "2026-01-10T00:00:00+00:00"
    assert clients["zed"]["days_listed"] == 317
    assert clients["kangaroo"]["first_listed_at"] == "2026-03-01T00:00:00+00:00"

    con = duckdb.connect(str(db), read_only=True)
    assert con.execute("SELECT surface, count(*) FROM clients GROUP BY 1 ORDER BY 1").fetchall() == \
        [("in_editor", 2), ("outside_editor", 2)]
    assert con.execute("SELECT listed_agents FROM registry_growth ORDER BY day DESC LIMIT 1").fetchone()[0] == 1
    assert (root / "snapshots/2026-11-23/tables/clients.parquet").exists()


def test_reclassified_flags_only_disagreements_with_the_page(root):
    tables, _ = build(root, "2026-11-23")
    flagged = {c["client_id"] for c in tables["clients"] if c["reclassified"]}
    assert flagged == {"chrome-acp", "kangaroo"}


def test_unknown_facts_stay_null(root):
    tables, _ = build(root, "2026-11-23")
    k = next(c for c in tables["clients"] if c["client_id"] == "kangaroo")
    assert k["github_stars"] is None and k["github_repo"] is None
    zed = next(c for c in tables["clients"] if c["client_id"] == "zed")
    assert zed["github_stars"] is None


def test_removed_page_entries_and_registry_removals_keep_their_dates_and_reasons(root):
    tables, _ = build(root, "2026-11-23")
    old = next(e for e in tables["client_page_entries"] if e["entry_key"] == "old.dev")
    assert old["removed_at"] == "2026-03-01T00:00:00+00:00" and old["present"] is False
    removal = next(e for e in tables["registry_events"] if e["listed_delta"] < 0)
    assert (removal["agent_id"], removal["removal_kind"], removal["pr"]) == ("goner", "failed_checks", 9)
    agent = tables["agents"][0]
    assert agent["first_listed_at"] == "2025-12-17T10:00:00+01:00"
    assert agent["quarantined"] and agent["times_quarantined"] == 1


def test_catalog_entries_join_the_same_product_across_catalogs(root):
    tables, db = build(root, "2026-11-23")
    con = duckdb.connect(str(db), read_only=True)
    rows = con.execute("SELECT entity_id, sources FROM entities_across_catalogs").fetchall()
    assert rows == [("repo:evalstate/fast-agent", ["acp-clients-page", "acp-registry"])]
    goner = next(c for c in tables["catalog_entries"] if c["entry_ref"] == "goner")
    assert goner["present"] is False and goner["removed_at"].startswith("2026-04-04")


def test_queue_and_history(root):
    tables, _ = build(root, "2026-11-23")
    q = tables["queue"][0]
    assert q["age_days"] == 20 and q["adds_new_agent"] and q["review_decision"] is None
    outcomes = sorted((h["pr"], h["outcome"]) for h in tables["registry_pr_history"])
    assert outcomes == [(1, "merged"), (2, "closed_unmerged")]


def test_a_new_listing_stops_the_build_and_is_named(root):
    page = root / "snapshots/2026-11-23/raw/clients-page/clients.mdx"
    page.write_text(page.read_text() + "- [Brand New](https://brand.new) — something\n")
    with pytest.raises(Unclassified, match="Desktop and Web: Brand New"):
        build(root, "2026-11-23")


def test_an_unexplained_removal_stops_the_build(root):
    (root / "classification/removals.csv").write_text("agent_id,commit,reason_kind,summary\n")
    with pytest.raises(Unclassified, match="goner removed 2026-04-04"):
        build(root, "2026-11-23")


def test_a_new_open_pull_request_stops_the_build(root):
    (root / "classification/queue.csv").write_text("pr,subject,kind,community_adapter,maker,note\n")
    with pytest.raises(Unclassified, match="open pull requests.*7"):
        build(root, "2026-11-23")


def test_agents_page_entries_are_dated_and_proposed_as_matches_by_site(root):
    tables, _ = build(root, "2026-11-23")
    page = {c["entry_ref"]: c for c in tables["catalog_entries"] if c["source"] == "acp-agents-page"}
    assert page["openhands.dev/acp"]["first_seen_at"] == "2025-10-01T00:00:00+00:00"
    cands = {(c["source"], c["same_as_source"]): c for c in tables["match_candidates"]
             if "fast-agent.ai/acp" in (c["entry_ref"], c["same_as_ref"])}
    assert "site:fast-agent.ai" in cands[("acp-agents-page", "acp-registry")]["signals"]
    assert "name:fast-agent" in cands[("acp-agents-page", "acp-clients-page")]["signals"]


def test_a_reviewed_same_pair_joins_and_leaves_the_candidates(root):
    (root / "classification/identity.csv").write_text(
        "source,entry_ref,same_as_source,same_as_ref,relation,note\n"
        "acp-agents-page,fast-agent.ai/acp,acp-registry,fast-agent,same,\n")
    tables, _ = build(root, "2026-11-23")
    ents = {(c["source"], c["entry_ref"]): c["entity_id"] for c in tables["catalog_entries"]}
    assert ents[("acp-agents-page", "fast-agent.ai/acp")] == ents[("acp-registry", "fast-agent")]
    assert not any("fast-agent" in (c["entry_ref"] + c["same_as_ref"]) and "acp-agents-page" in
                   (c["source"], c["same_as_source"]) and "acp-registry" in (c["source"], c["same_as_source"])
                   for c in tables["match_candidates"])


def test_a_reviewed_different_pair_stays_apart_and_leaves_the_candidates(root):
    (root / "classification/identity.csv").write_text(
        "source,entry_ref,same_as_source,same_as_ref,relation,note\n"
        "acp-agents-page,fast-agent.ai/acp,acp-registry,fast-agent,different,\n")
    tables, _ = build(root, "2026-11-23")
    ents = {(c["source"], c["entry_ref"]): c["entity_id"] for c in tables["catalog_entries"]}
    assert ents[("acp-agents-page", "fast-agent.ai/acp")] != ents[("acp-registry", "fast-agent")]


def test_identity_rows_must_name_real_entries(root):
    (root / "classification/identity.csv").write_text(
        "source,entry_ref,same_as_source,same_as_ref,relation,note\n"
        "acp-agents-page,nope.dev,acp-registry,fast-agent,same,\n")
    with pytest.raises(Unclassified, match="nope.dev"):
        build(root, "2026-11-23")


def test_registry_feed_membership(root):
    tables, _ = build(root, "2026-11-23")
    assert tables["registry_feeds"] == [{"snapshot_date": "2026-11-23", "agent_id": "fast-agent",
                                         "feed": "registry", "version": "0.10"}]


def test_agent_entities_take_the_registrys_kind_over_the_pages(root):
    (root / "classification/identity.csv").write_text(
        "source,entry_ref,same_as_source,same_as_ref,relation,note\n"
        "acp-agents-page,fast-agent.ai/acp,acp-registry,fast-agent,same,\n")
    tables, _ = build(root, "2026-11-23")
    by_name = {a["name"]: a for a in tables["agent_entities"]}
    assert by_name["fast-agent"]["kind"] == "framework" and by_name["fast-agent"]["in_registry"]
    assert by_name["fast-agent"]["on_agents_page"]
    queued = [a for a in tables["agent_entities"] if a["in_queue"]]
    assert [(a["name"], a["kind_group"]) for a in queued] == [("new-agent", "coding")]


def test_an_agent_without_a_kind_stops_the_build(root):
    (root / "classification/agents_page.csv").write_text("entry_ref,kind,note\n")
    with pytest.raises(Unclassified, match="openhands.dev/acp"):
        build(root, "2026-11-23")


def test_without_manifests_the_stack_is_null_and_a_reviewed_call_replaces_it(root):
    tables, _ = build(root, "2026-11-23")
    zed = next(c for c in tables["clients"] if c["client_id"] == "zed")
    assert zed["stack_ui_framework"] is None and zed["stack_reviewed"] is False
    (root / "classification" / "stack.csv").write_text(
        "client_id,ui_framework,ui_frameworks,app_shell,note\nzed,gpui,gpui,native,Zed's own UI framework\n")
    tables, _ = build(root, "2026-11-23")
    zed = next(c for c in tables["clients"] if c["client_id"] == "zed")
    assert (zed["stack_ui_framework"], zed["stack_ui_frameworks"], zed["stack_app_shell"], zed["stack_reviewed"]) == \
        ("gpui", ["gpui"], "native", True)


def test_a_reviewed_stack_call_must_name_a_real_client(root):
    (root / "classification" / "stack.csv").write_text(
        "client_id,ui_framework,ui_frameworks,app_shell,note\nnope,react,react,web,\n")
    with pytest.raises(Unclassified, match="nope"):
        build(root, "2026-11-23")
