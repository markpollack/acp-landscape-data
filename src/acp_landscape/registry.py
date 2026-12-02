"""The official ACP registry: agents, their listing history, quarantine and removals.

The registry is a git repository with one `<id>/agent.json` per listed agent. Its history
holds three ways an agent leaves the list:
- deleted, or reverted, usually because it failed the registry's CI checks;
- renamed or merged into another id;
- parked: moved under a directory whose name starts with "_" (in December 2025 the agents
  without authentication support were parked in `_not_yet_unsupported/`), and later moved back
  or deleted.
Separately, `quarantine.json` names listed agents whose automatic updates are held back while
they are broken; a quarantined agent stays listed.
"""

import json
import re

from . import gitio
from .history import presence_spans

REPO = "agentclientprotocol/registry"
PR_REF = re.compile(r"\(#(\d+)\)\s*$")


def registry_path(path):
    """('listed', id) for <id>/agent.json, ('parked', id) for _<dir>/<id>/agent.json."""
    parts = path.split("/")
    if len(parts) == 2 and parts[1] == "agent.json" and not parts[0].startswith("_"):
        return "listed", parts[0]
    if len(parts) == 3 and parts[2] == "agent.json" and parts[0].startswith("_"):
        return "parked", parts[1]
    return None, None


def listing_events(raw_events):
    """Turn git adds, deletes and renames into listing events with a +1/0/-1 effect."""
    out = []
    for e in raw_events:
        state, aid = registry_path(e["path"])
        from_state, from_id = registry_path(e["from_path"]) if e.get("from_path") else (None, None)
        if e["status"] == "A":
            event = {"listed": "added", "parked": "added_parked"}.get(state)
        elif e["status"] == "D":
            event = {"listed": "removed", "parked": "deleted_parked"}.get(state)
        else:
            event = {("listed", "listed"): "renamed", ("listed", "parked"): "parked",
                     ("parked", "listed"): "unparked"}.get((from_state, state))
            if event == "parked":
                aid = from_id
        if event is None or aid is None or (event == "renamed" and from_id == aid):
            continue
        out.append({"date": e["date"], "commit": e["commit"], "agent_id": aid, "event": event,
                    "from_id": from_id if event in ("renamed", "unparked") else None,
                    "listed_delta": {"added": 1, "unparked": 1, "removed": -1, "parked": -1}.get(event, 0)})
    return out


def lineage(events, previous_ids=None):
    """{agent id: the id it was first listed under}, from renames plus a manual map
    {agent_id: [older ids, oldest first]} for agents deleted and re-added under a new id."""
    root = {}
    for e in events:
        if e["from_id"] and e["from_id"] != e["agent_id"]:
            root[e["agent_id"]] = root.get(e["from_id"], e["from_id"])
    for aid, previous in (previous_ids or {}).items():
        if not previous:
            continue
        first = root.get(previous[0], previous[0])
        members = set(previous) | {aid} | {k for k, v in root.items() if v in set(previous) | {aid}}
        for m in members:
            if m != first:
                root[m] = first
    return root


def quarantine_history(versions):
    """Quarantine spans per agent from [(date, commit, {agent_id: reason})], oldest first."""
    spans = presence_spans([(d, c, set(q)) for d, c, q in versions])
    rows = []
    for aid, ss in spans.items():
        for s in ss:
            # The reason as first written for this span.
            reason = next(q[aid] for d, c, q in versions if c == s["start_commit"])
            rows.append({"agent_id": aid, "quarantined_at": s["start"], "quarantine_commit": s["start_commit"],
                         "released_at": s["end"], "release_commit": s["end_commit"], "reason": reason})
    return sorted(rows, key=lambda r: (r["quarantined_at"], r["agent_id"]))


def collect(work, raw):
    repo = work / "registry"
    gitio.clone(f"https://github.com/{REPO}.git", repo)
    out = raw / "registry"
    (out / "agents").mkdir(parents=True)
    for f in sorted(repo.glob("*/agent.json")):
        (out / "agents" / f"{f.parent.name}.json").write_text(f.read_text())
    for name in ("quarantine.json", "agent.schema.json"):
        if (repo / name).exists():
            (out / name).write_text((repo / name).read_text())

    log = gitio.run("git", "log", "--reverse", "-M", "--diff-filter=ADR", "--name-status",
                    "--format=@@%H %cI", "--", "*/agent.json", "*/*/agent.json", cwd=repo)
    raw_events, commit, date = [], None, None
    for line in log.splitlines():
        if line.startswith("@@"):
            commit, date = line[2:].split()
        elif line.strip():
            status, *paths = line.split("\t")
            e = {"commit": commit, "date": date, "status": status[0], "path": paths[-1]}
            if status[0] == "R":
                e["from_path"] = paths[0]
            raw_events.append(e)
    write_jsonl(out / "git-events.jsonl", raw_events)

    # The message and pull request behind every commit that took an agent off the list.
    leaving = sorted({e["commit"] for e in listing_events(raw_events) if e["listed_delta"] < 0})
    commits = []
    for c in leaving:
        subject, body = gitio.commit_message(repo, c)
        row = {"commit": c, "subject": subject, "body": body, "pr": None, "pr_title": None, "pr_body": None}
        m = PR_REF.search(subject)
        if m:
            pr = gitio.gh_json("pr", "view", m.group(1), "-R", REPO, "--json", "number,title,body")
            if pr:
                row.update(pr=pr["number"], pr_title=pr["title"], pr_body=pr["body"])
        commits.append(row)
    write_jsonl(out / "removal-commits.jsonl", commits)

    versions = []
    for c, d, path in gitio.file_versions(repo, "quarantine.json"):
        text = gitio.show(repo, c, path)
        versions.append({"commit": c, "date": d, "quarantine": json.loads(text) if text else {}})
    write_jsonl(out / "quarantine-history.jsonl", versions)

    fields = "number,title,createdAt,updatedAt,author,body,files,reviewDecision,labels,isDraft,url"
    prs = {
        "open-prs": gitio.gh_json("pr", "list", "-R", REPO, "--state", "open", "--limit", "2000", "--json", fields),
        "merged-prs": gitio.gh_json("pr", "list", "-R", REPO, "--state", "merged", "--limit", "2000",
                                    "--json", "number,title,createdAt,mergedAt,author,files,url"),
        "closed-prs": gitio.gh_json("pr", "list", "-R", REPO, "--state", "closed", "--limit", "2000",
                                    "--json", "number,title,createdAt,closedAt,author,files,url,state"),
    }
    for name, data in prs.items():
        (out / f"{name}.json").write_text(json.dumps(data, indent=1))
    return {"source": REPO, **gitio.head(repo), **{k: len(v) for k, v in prs.items()}}


FEEDS = ["registry", "registry-for-jetbrains", "registry-for-jetbrains-preview", "registry-for-jetbrains-air"]
CDN = "https://cdn.agentclientprotocol.com/registry/v1/latest/{}.json"


def collect_feeds(raw):
    """Today's copy of each published registry feed: the same registry, filtered per product."""
    out = raw / "registry-feeds"
    out.mkdir(parents=True)
    counts = {}
    for feed in FEEDS:
        text = gitio.run("curl", "-sfL", "--max-time", "60", CDN.format(feed))
        counts[feed] = len(json.loads(text).get("agents", []))
        (out / f"{feed}.json").write_text(text)
    return counts


def feed_membership(feeds):
    """[{agent_id, feed, version}] from {feed name: parsed feed JSON}."""
    return [{"agent_id": a["id"], "feed": name, "version": a.get("version")}
            for name, data in feeds.items() for a in data.get("agents", [])]


def write_jsonl(path, rows):
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
