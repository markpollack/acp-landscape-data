"""Build analysis tables from one raw snapshot plus the classification files.

Usage:  acp-build [--date YYYY-MM-DD] [--root DIR]      (default: the newest snapshot)
Writes: <root>/snapshots/<date>/tables/<table>.jsonl and .parquet
        <root>/snapshots/<date>/acp_landscape.duckdb   (one table per file, plus views)

Every fact column comes from a raw file. Judgment columns come from classification/ and are
named in schema.md. A missing value stays null; nothing unknown becomes zero. The build stops
when the sources hold something the classification has not seen yet (a new client, agent,
open pull request or removal), and names it.
"""

import argparse
import csv
import datetime as dt
import json
import pathlib
import re

import duckdb
import pandas as pd

from . import clients_page, registry, stack
from .normalize import group_entities, github_repo, identity_keys, site_key

DEFAULT_ROOT = pathlib.Path(__file__).resolve().parents[2]
VIEWS = pathlib.Path(__file__).resolve().parent / "views.sql"

# Text-derived tags: a regular expression over the page description and the GitHub
# description. Heuristics for slicing; read the text before quoting one.
TAGS = {
    "worktrees": r"worktree",
    "registry_install": r"ACP Registry",
    "phone_access": r"\bphone|\biOS\b|Android|mobile",
    "self_hosted": r"self-host",
    "voice": r"\bvoice|wake word",
    "encrypted_relay": r"end-to-end encrypt|\bE2E",
    "local_models": r"local (?:AI|models?|LLMs?)|Ollama|GGUF|LM Studio|llama\.cpp|vLLM|on-device",
    "multi_agent": r"side by side|in parallel|parallel (?:agents|sessions)|fleet|team of|multi-agent|"
                   r"several (?:ACP )?agents|orchestrat|DAG",
    "team_collaboration": r"\bteam|teammates|multi-player|multi-user|collaborat|share",
    "scheduling": r"schedul|cron|loops",
    "approvals": r"approv|permission",
}
PLATFORMS = {"macos": r"macOS|\bMac\b", "windows": r"Windows", "linux": r"Linux",
             "ios": r"\biOS\b|iPhone", "android": r"Android", "web": r"\bWeb\b|browser"}


# The story-level grouping of client categories, used for the charts and the `segment` column.
SEGMENTS = {
    "editors": {"code_editor", "knowledge_editor", "game_engine", "data_ide"},
    "dev_environments": {"workbench", "terminal", "phone_remote"},
    "chat_and_messaging": {"chat_app", "chat_bridge"},   # people talk to an agent
    "integration": {"gateway"},                          # programs call an agent
}


def segment_of(category):
    return next((s for s, cats in SEGMENTS.items() if category in cats), "other")


class Unclassified(SystemExit):
    """The sources hold entries the classification files do not cover yet."""


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def jsonl(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def days_between(start_iso, end_date):
    start = dt.datetime.fromisoformat(start_iso.replace("Z", "+00:00")).date()
    return (end_date - start).days


def require(missing, what, file):
    if missing:
        raise Unclassified(f"{len(missing)} {what} have no row in classification/{file}: "
                           + ", ".join(map(str, missing)))


def build_tables(raw, cls, date):
    as_of = dt.date.fromisoformat(date)
    manifest = json.loads((raw / "manifest.json").read_text())
    repos = {r["repo"]: r for r in jsonl(raw / "github-repos.jsonl") if r.get("found")}
    manifests_file = raw / "github-manifests.jsonl"   # absent in snapshots collected before it existed
    manifests = {r["repo"]: r for r in jsonl(manifests_file)} if manifests_file.exists() else {}

    # ------------------------------------------------------------ clients page and its history
    page = raw / "clients-page"
    listings = clients_page.parse((page / "clients.mdx").read_text())
    page_entries, page_sizes, canon = clients_page.history_tables(clients_page.read_history(page / "versions.jsonl.gz"))
    entry_dates = {e["entry_key"]: e for e in page_entries}
    for l in listings:
        l["entry_key"] = canon.get(l["entry_key"], l["entry_key"])

    lmap = {r["listing_key"]: r for r in read_csv(cls / "listings.csv")}
    require([f"{l['section']}: {l['name']}" for l in listings if l["listing_key"] not in lmap],
            "client listings", "listings.csv")
    classes = {r["client_id"]: r for r in read_csv(cls / "clients.csv")}
    require(sorted({lmap[l["listing_key"]]["client_id"] for l in listings
                    if lmap[l["listing_key"]]["client_id"] and lmap[l["listing_key"]]["client_id"] not in classes}),
            "client ids", "clients.csv")
    overrides = {r["client_id"]: (r["github_repo"] or None) for r in read_csv(cls / "repo_overrides.csv")}
    stack_file = cls / "stack.csv"
    stack_judged = {r["client_id"]: r for r in read_csv(stack_file)} if stack_file.exists() else {}
    require(sorted(set(stack_judged) - set(classes)), "client ids in stack.csv", "clients.csv")

    listing_rows = []
    for l in listings:
        m = lmap[l["listing_key"]]
        d = entry_dates.get(l["entry_key"], {})
        listing_rows.append({
            "snapshot_date": date, "listing_key": l["listing_key"], "entry_key": l["entry_key"],
            "page_section": l["section"], "line": l["line"], "depth": l["depth"], "parent": l["parent"],
            "name": l["name"], "url": l["url"], "description": l["description"], "role": m["role"],
            "client_id": m["client_id"] or None, "first_listed_at": d.get("first_seen_at"),
        })

    client_rows = []
    for cid, c in classes.items():
        mine = [(l, src) for l, src in zip(listing_rows, listings) if l["client_id"] == cid]
        if not mine:
            continue
        primary = next(l for l, _ in mine if l["role"] == "primary")
        links = [u for _, src in mine for u in src["links"]]
        repo = overrides[cid] if cid in overrides else next(filter(None, map(github_repo, links)), None)
        g = repos.get(repo)
        text = " ".join(filter(None, [l["description"] for l, _ in mine] + [src["text"] for _, src in mine]
                               + [g and g.get("description")]))
        first = min(filter(None, (l["first_listed_at"] for l, _ in mine)), default=None)
        row = {
            "snapshot_date": date, "client_id": cid, "name": c["name"], "surface": c["surface"],
            "category": c["category"], "subtype": c.get("subtype") or None,
            "segment": segment_of(c["category"]), "status": c.get("status") or "active",
            "editor_integration": c["editor_integration"] or None,
            "host": c["host"] or None, "coding_focus": c["coding_focus"], "origin": c["origin"],
            "note": c["note"] or None, "page_section": primary["page_section"],
            "page_sections": sorted({l["page_section"] for l, _ in mine}), "listing_count": len(mine),
            "reclassified": (c["surface"] == "in_editor") != (primary["page_section"] == "Editors and IDEs"),
            "url": primary["url"], "description": primary["description"],
            "first_listed_at": first,
            "days_listed": days_between(first, as_of) if first else None,
            "github_repo": repo if g else None,
            "github_stars": g["stargazers_count"] if g else None,
            "github_forks": g["forks_count"] if g else None,
            "github_created_at": g["created_at"] if g else None,
            "github_pushed_at": g["pushed_at"] if g else None,
            "github_language": g["language"] if g else None,
            "github_license": g["license"] if g else None,
            "github_owner_type": g["owner_type"] if g else None,
            "github_archived": g["archived"] if g else None,
            **stack.detect(manifests.get(repo) if g else None, g["language"] if g else None),
        }
        row["stack_reviewed"] = cid in stack_judged
        if cid in stack_judged:    # a reviewed call replaces what the manifests suggest
            j = stack_judged[cid]
            row["stack_ui_framework"] = j["ui_framework"] or None
            row["stack_ui_frameworks"] = j["ui_frameworks"].split(";") if j["ui_frameworks"] else None
            row["stack_app_shell"] = j["app_shell"] or None
        for tag, rx in TAGS.items():
            row[f"tag_{tag}"] = bool(re.search(rx, text, re.I))
        for plat, rx in PLATFORMS.items():
            row[f"platform_{plat}"] = bool(re.search(rx, text))
        client_rows.append(row)

    by_entry = {l["entry_key"]: l["client_id"] for l in listing_rows if l["client_id"]}
    page_entry_rows = [{"snapshot_date": date, **e, "client_id": by_entry.get(e["entry_key"])}
                       for e in page_entries]
    page_size_rows = [{"snapshot_date": date, **s} for s in page_sizes]

    # ------------------------------------------------------------ registry
    reg = raw / "registry"
    agent_cls = {r["agent_id"]: r for r in read_csv(cls / "agents.csv")}
    agent_files = {f.stem: json.loads(f.read_text()) for f in sorted((reg / "agents").glob("*.json"))}
    require(sorted(set(agent_files) - set(agent_cls)), "registry agents", "agents.csv")

    events = registry.listing_events(jsonl(reg / "git-events.jsonl"))
    previous = {a: [p for p in (c.get("previous_ids") or "").split(";") if p] for a, c in agent_cls.items()}
    root = registry.lineage(events, previous)
    commits = {c["commit"]: c for c in jsonl(reg / "removal-commits.jsonl")}
    removals = {(r["agent_id"], r["commit"]): r for r in read_csv(cls / "removals.csv")}

    def removal_for(e):
        return next((r for (aid, c), r in removals.items() if aid == e["agent_id"] and e["commit"].startswith(c)), None)

    require([f"{e['agent_id']} {e['event']} {e['date'][:10]} {e['commit'][:8]}"
             for e in events if e["listed_delta"] < 0 and removal_for(e) is None], "removals", "removals.csv")

    event_rows = []
    for e in events:
        r = removal_for(e) if e["listed_delta"] < 0 else None
        c = commits.get(e["commit"], {})
        event_rows.append({
            "snapshot_date": date, "date": e["date"], "agent_id": e["agent_id"],
            "lineage_id": root.get(e["agent_id"], e["agent_id"]), "event": e["event"], "from_id": e["from_id"],
            "listed_delta": e["listed_delta"], "commit": e["commit"],
            "commit_subject": c.get("subject"), "pr": c.get("pr"), "pr_title": c.get("pr_title"),
            "removal_kind": r["reason_kind"] if r else None, "removal_summary": r["summary"] if r else None,
        })

    first_listed, delistings = {}, {}
    for e in event_rows:
        if e["listed_delta"] > 0:
            first_listed.setdefault(e["lineage_id"], e["date"])
        elif e["listed_delta"] < 0:
            delistings.setdefault(e["lineage_id"], []).append(e)

    q_versions = [(v["date"], v["commit"], v["quarantine"]) for v in jsonl(reg / "quarantine-history.jsonl")]
    quarantine_rows = [{"snapshot_date": date, **q} for q in registry.quarantine_history(q_versions)]
    current_q = json.loads((reg / "quarantine.json").read_text()) if (reg / "quarantine.json").exists() else {}

    agent_rows = []
    for aid, a in agent_files.items():
        c = agent_cls[aid]
        lid = root.get(aid, aid)
        repo = github_repo(a.get("repository"))
        g = repos.get(repo)
        lic = a.get("license")
        npx = (a.get("distribution", {}).get("npx") or {}).get("package")
        first = first_listed.get(lid)
        agent_rows.append({
            "snapshot_date": date, "agent_id": aid, "name": a["name"], "version": a.get("version"),
            "description": a.get("description"), "authors": a.get("authors", []), "license": lic,
            "open_source_license": None if not lic else lic.strip().lower() != "proprietary",
            "distribution": sorted(a.get("distribution", {}).keys()), "npm_package": npx,
            "has_preview": "preview" in a, "repository": a.get("repository"), "website": a.get("website"),
            "acp_adapter": bool(re.search(r"wrapper|adapter", a.get("description") or "", re.I)),
            "kind": c["kind"], "maker": c["maker"], "maker_type": c["maker_type"], "note": c["note"] or None,
            "lineage_id": lid,
            "previous_ids": sorted({k for k, v in root.items() if v == lid and k != aid} | ({lid} - {aid})),
            "first_listed_at": first, "days_listed": days_between(first, as_of) if first else None,
            "times_delisted": len(delistings.get(lid, [])),
            "quarantined": aid in current_q, "quarantine_reason": current_q.get(aid),
            "times_quarantined": sum(1 for q in quarantine_rows if q["agent_id"] == aid),
            "github_stars": g["stargazers_count"] if g else None,
            "github_created_at": g["created_at"] if g else None,
        })

    # ------------------------------------------------------------ queue and pull request history
    listed = set(agent_files)
    qcls = {int(r["pr"]): r for r in read_csv(cls / "queue.csv")}
    open_prs = json.loads((reg / "open-prs.json").read_text())
    require(sorted(p["number"] for p in open_prs if p["number"] not in qcls), "open pull requests", "queue.csv")
    queue_rows = []
    for p in open_prs:
        c = qcls[p["number"]]
        dirs = sorted({x["path"].split("/")[0] for x in p["files"] if x["path"].endswith("agent.json")})
        queue_rows.append({
            "snapshot_date": date, "pr": p["number"], "title": p["title"], "url": p["url"],
            "author": (p.get("author") or {}).get("login"), "created_at": p["createdAt"],
            "updated_at": p["updatedAt"], "age_days": days_between(p["createdAt"], as_of),
            "is_draft": p["isDraft"], "review_decision": p["reviewDecision"] or None,
            "labels": [x["name"] for x in p.get("labels", [])], "agent_dirs": dirs,
            "adds_new_agent": any(d not in listed for d in dirs),
            "subject": c["subject"] or None, "kind": c["kind"],
            "community_adapter": {"true": True, "false": False}.get(c["community_adapter"]),
            "maker": c["maker"] or None, "note": c["note"] or None,
        })

    merged = json.loads((reg / "merged-prs.json").read_text())
    merged_numbers = {p["number"] for p in merged}
    history_rows = []
    for p, outcome, end in ([(p, "merged", p["mergedAt"]) for p in merged]
                            + [(p, "closed_unmerged", p["closedAt"])
                               for p in json.loads((reg / "closed-prs.json").read_text())
                               if p["number"] not in merged_numbers]):
        a = dt.datetime.fromisoformat(p["createdAt"].replace("Z", "+00:00"))
        b = dt.datetime.fromisoformat(end.replace("Z", "+00:00"))
        history_rows.append({
            "snapshot_date": date, "pr": p["number"], "title": p["title"], "outcome": outcome,
            "created_at": p["createdAt"], "ended_at": end, "days_open": round((b - a).total_seconds() / 86400, 2),
            "author": (p.get("author") or {}).get("login"),
            "agent_dirs": sorted({x["path"].split("/")[0] for x in p["files"] if x["path"].endswith("agent.json")}),
        })

    # ------------------------------------------------------------ one normalized catalog table
    catalog = []
    for lid in sorted({e["lineage_id"] for e in event_rows}):
        current = next((a for a in agent_rows if a["lineage_id"] == lid), None)
        dl = delistings.get(lid, [])
        keys = identity_keys(current["repository"], urls=[current["website"]] if current["website"] else [],
                             packages=[current["npm_package"]]) if current else []
        catalog.append({
            "source": "acp-registry", "entry_ref": current["agent_id"] if current else lid,
            "name": current["name"] if current else lid, "entry_kind": "agent",
            "first_seen_at": first_listed.get(lid), "present": current is not None,
            "removed_at": None if current else (dl[-1]["date"] if dl else None),
            "identity_keys": keys or [f"acp-registry:{lid}"],
            "site_keys": sorted({k for k in map(site_key, [current["website"], current["repository"]]) if k})
            if current else [],
        })
    catalog += docs_page_entries("acp-clients-page", "client", page_entries, listings)
    agents_page = raw / "agents-page"
    if agents_page.exists():
        a_entries, _, a_canon = clients_page.history_tables(clients_page.read_history(agents_page / "versions.jsonl.gz"))
        a_listings = clients_page.parse((agents_page / "agents.mdx").read_text())
        for l in a_listings:
            l["entry_key"] = a_canon.get(l["entry_key"], l["entry_key"])
        catalog += docs_page_entries("acp-agents-page", "agent", a_entries, a_listings)
    # The registry's queue: one entry per queued product (resubmissions are one subject), dated by
    # its first open pull request. It joins other catalogs through classification/identity.csv.
    by_subject = {}
    for q in queue_rows:
        if q["subject"] and q["adds_new_agent"]:
            by_subject.setdefault(q["subject"], []).append(q)
    for subject, prs in sorted(by_subject.items()):
        catalog.append({
            "source": "acp-registry-queue", "entry_ref": subject, "name": subject, "entry_kind": "agent",
            "first_seen_at": min(q["created_at"] for q in prs), "present": True, "removed_at": None,
            "identity_keys": [f"acp-registry-queue:{subject}"], "site_keys": [],
        })

    identity = read_csv(cls / "identity.csv") if (cls / "identity.csv").exists() else []
    manual = {}
    for i, r in enumerate(x for x in identity if x["relation"] == "same"):
        for ref in (f"{r['source']}|{r['entry_ref']}", f"{r['same_as_source']}|{r['same_as_ref']}"):
            manual.setdefault(ref, []).append(f"manual:{i}")
    refs = {f"{c['source']}|{c['entry_ref']}" for c in catalog}
    require(sorted(r for r in manual if r not in refs), "identity.csv references", "identity.csv (unknown entries)")
    entity = group_entities((f"{c['source']}|{c['entry_ref']}",
                             c["identity_keys"] + manual.get(f"{c['source']}|{c['entry_ref']}", [])) for c in catalog)
    for c in catalog:
        c["snapshot_date"] = date
        c["entity_id"] = entity[f"{c['source']}|{c['entry_ref']}"]
    candidate_rows = match_candidates(catalog, identity, date)
    agent_entity_rows = agent_entities(catalog, agent_rows, queue_rows, read_csv(cls / "agents_page.csv")
                                      if (cls / "agents_page.csv").exists() else [], date)

    feeds_dir = raw / "registry-feeds"
    feed_rows = [{"snapshot_date": date, **m} for m in registry.feed_membership(
        {f.stem: json.loads(f.read_text()) for f in sorted(feeds_dir.glob("*.json"))})] if feeds_dir.exists() else []

    snapshot_rows = [{"snapshot_date": date, "collected_at": manifest["collected_at"],
                      **{f"{s}_{k}": v for s, src in manifest["sources"].items() for k, v in src.items()
                         if k in ("commit", "committed_at")}}]

    return {"snapshot": snapshot_rows, "clients": client_rows, "client_listings": listing_rows,
            "client_page_entries": page_entry_rows, "client_page_sizes": page_size_rows,
            "agents": agent_rows, "registry_events": event_rows, "quarantine": quarantine_rows,
            "queue": queue_rows, "registry_pr_history": history_rows, "catalog_entries": catalog,
            "match_candidates": candidate_rows, "registry_feeds": feed_rows, "agent_entities": agent_entity_rows}


AGENT_GROUPS = {"coding_agent": "coding", "developer_workflow": "workflow", "domain_agent": "domain",
                "framework": "platform", "agent_platform": "platform",
                "general_agent": "general", "non_coding": "general", "unclear": "general"}


def agent_entities(catalog, agent_rows, queue_rows, page_kinds, date):
    """One row per agent present in any agent catalog (registry, queue, Agents page), joined by
    entity. Kind: the registry's classification, else the queue's, else agents_page.csv."""
    reg_kind = {a["agent_id"]: a["kind"] for a in agent_rows}
    queue_kind = {q["subject"]: q["kind"] for q in queue_rows if q["subject"]}
    page_kind = {r["entry_ref"]: r["kind"] for r in page_kinds}
    by_entity = {}
    for c in catalog:
        if c["present"] and c["entry_kind"] == "agent":
            by_entity.setdefault(c["entity_id"], []).append(c)
    rows, missing = [], []
    for eid, entries in by_entity.items():
        src = {c["source"]: c for c in entries}
        kind = (reg_kind.get(src["acp-registry"]["entry_ref"]) if "acp-registry" in src else None) \
            or (queue_kind.get(src["acp-registry-queue"]["entry_ref"]) if "acp-registry-queue" in src else None) \
            or (page_kind.get(src["acp-agents-page"]["entry_ref"]) if "acp-agents-page" in src else None)
        if kind is None:
            missing.append(" / ".join(c["entry_ref"] for c in entries))
        first = min((c for c in entries if c["first_seen_at"]),
                    key=lambda c: dt.datetime.fromisoformat(c["first_seen_at"].replace("Z", "+00:00")))
        name = next(src[s]["name"] for s in ("acp-registry", "acp-agents-page", "acp-registry-queue") if s in src)
        rows.append({"snapshot_date": date, "entity_id": eid, "name": name, "kind": kind,
                     "kind_group": AGENT_GROUPS.get(kind), "first_seen_at": first["first_seen_at"],
                     "first_seen_in": first["source"], "in_registry": "acp-registry" in src,
                     "in_queue": "acp-registry-queue" in src, "on_agents_page": "acp-agents-page" in src})
    require(sorted(missing), "agents without a kind", "agents_page.csv")
    return sorted(rows, key=lambda r: r["entity_id"])


def docs_page_entries(source, kind, entries, listings):
    """catalog_entries rows for a docs page: every entry it ever listed, keyed by all its links."""
    links_now = {}
    for l in listings:
        if l["kind"] == "listing":
            links_now.setdefault(l["entry_key"], []).extend(l["links"])
    rows = []
    for e in entries:
        keys = []
        for k in [e["entry_key"], *e["aliases"]]:
            if k.startswith("github.com/"):
                keys.append(f"repo:{k.removeprefix('github.com/')}")
            elif not k.startswith("name:"):
                keys.append(f"url:{k}")
        links = links_now.get(e["entry_key"], [])
        keys = list(dict.fromkeys(keys + identity_keys(urls=links))) or [f"{source}:{e['entry_key']}"]
        sites = {site_key(u) for u in links} | {site_key(f"https://{k}") for k in [e["entry_key"], *e["aliases"]]
                                                if not k.startswith("name:")}
        rows.append({
            "source": source, "entry_ref": e["entry_key"], "name": e["name"], "entry_kind": kind,
            "first_seen_at": e["first_seen_at"], "present": e["present"], "removed_at": e["removed_at"],
            "identity_keys": keys, "site_keys": sorted(x for x in sites if x),
        })
    return rows


def match_candidates(catalog, identity, date):
    """Pairs from different catalogs that look like the same product but are not joined: they
    share a site or a display name. Review them into classification/identity.csv as 'same' or
    'different'; reviewed pairs drop out of this table."""
    reviewed = {frozenset([(r["source"], r["entry_ref"]), (r["same_as_source"], r["same_as_ref"])]) for r in identity}
    by_signal = {}
    for c in catalog:
        if not c["present"]:
            continue
        for site in c["site_keys"]:
            by_signal.setdefault(("site", site), []).append(c)
        name = clients_page.display_name(c["name"])
        if name:
            by_signal.setdefault(("name", name), []).append(c)
    pairs = {}
    for (signal, value), group in by_signal.items():
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                if a["source"] == b["source"] or a["entity_id"] == b["entity_id"]:
                    continue
                key = frozenset([(a["source"], a["entry_ref"]), (b["source"], b["entry_ref"])])
                if key in reviewed:
                    continue
                x, y = sorted([a, b], key=lambda c: (c["source"], c["entry_ref"]))
                row = pairs.setdefault(key, {"snapshot_date": date, "source": x["source"], "entry_ref": x["entry_ref"],
                                             "name": x["name"], "same_as_source": y["source"],
                                             "same_as_ref": y["entry_ref"], "same_as_name": y["name"], "signals": []})
                row["signals"].append(f"{signal}:{value}")
    return sorted(pairs.values(), key=lambda r: (r["source"], r["entry_ref"], r["same_as_source"]))


def write_tables(tables, snap):
    out = snap / "tables"
    out.mkdir(exist_ok=True)
    db_path = snap / "acp_landscape.duckdb"
    db_path.unlink(missing_ok=True)
    con = duckdb.connect(str(db_path))
    for name, rows in tables.items():
        with open(out / f"{name}.jsonl", "w") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        if not rows:
            continue    # an empty table has no columns to create; its JSON lines file is empty
        df = pd.DataFrame(rows)  # noqa: F841  (read by DuckDB below)
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM df")
        con.execute(f"COPY {name} TO '{out / (name + '.parquet')}' (FORMAT parquet)")
    con.execute(VIEWS.read_text())
    con.close()
    return db_path


def build(root, date, cls=None):
    snap = root / "snapshots" / date
    tables = build_tables(snap / "raw", cls or root / "classification", date)
    db = write_tables(tables, snap)
    return tables, db


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--date")
    p.add_argument("--root", type=pathlib.Path, default=DEFAULT_ROOT)
    args = p.parse_args()
    date = args.date or sorted(d.name for d in (args.root / "snapshots").iterdir() if d.is_dir())[-1]
    tables, db = build(args.root, date)
    for name, rows in tables.items():
        print(f"{name:22} {len(rows):5} rows")
    print(f"wrote {db}")


if __name__ == "__main__":
    main()
