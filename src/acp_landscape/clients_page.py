"""The official ACP clients page: parse it, and date every entry from the page's git history.

A listing is one bullet, at any depth. The page groups some clients under a host heading
("Visual Studio Code", "neovim", "Obsidian"); a nested bullet records its parent's name as
`parent`, and a bullet with children has kind `heading`.

Two keys:
- `listing_key` = `<section>|<first URL>`: one bullet. The classification map uses it.
- `entry_key` = the normalized first URL (or `name:<slug>` when there is none): the thing being
  listed, wherever it sits on the page. History uses it, so moving an entry between sections
  is not a removal.
"""

import gzip
import json
import pathlib
import re

from . import gitio
from .history import counts_over_time, presence_spans
from .normalize import normalize_url, slug

REPO = "agentclientprotocol/agent-client-protocol"
PATH = "docs/get-started/clients.mdx"
LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
DASH = re.compile(r"\s(?:—|–|-)\s")
NO_SECTION = "(no section)"


def parse(text):
    section, rows, stack = NO_SECTION, [], []
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("## "):
            section, stack = line[3:].strip(), []
            continue
        m = re.match(r"^(\s*)[-*] (.*)$", line)
        if not m:
            continue
        depth = len(m.group(1).replace("\t", "  ")) // 2
        body = m.group(2).strip()
        links = LINK.findall(body)
        d = DASH.search(body)
        head, desc = (body[:d.start()], body[d.end():]) if d else (body, "")
        name = links[0][0] if links else re.sub(r"\s+(via|through)\b.*$", "", head).strip()
        url = links[0][1] if links else None
        stack = stack[:depth]
        if depth and not links and stack and stack[-1]["url"]:
            continue    # a description written as a sub-bullet of a linked entry, not a listing
        rows.append({
            "listing_key": f"{slug(section)}|{url or slug(body)}",
            "entry_key": normalize_url(url) if url else f"name:{slug(name)}",
            "section": section, "line": n, "depth": depth,
            "parent": stack[-1]["name"] if stack else None,
            "name": name, "url": url, "links": [u for _, u in links],
            "text": body, "description": desc.strip() or None, "kind": "listing",
        })
        stack.append(rows[-1])
    for i, r in enumerate(rows):
        if i + 1 < len(rows) and rows[i + 1]["depth"] > r["depth"]:
            r["kind"] = "heading"
    seen = {}
    for r in rows:
        seen.setdefault(r["listing_key"], []).append(r)
    for key, group in seen.items():
        for r in group[1:]:
            r["listing_key"] = f"{key}#{slug(r['parent'] or r['name'])}"
    return rows


PAGES = {"clients-page": "docs/get-started/clients.mdx", "agents-page": "docs/get-started/agents.mdx"}


def collect(work, raw):
    """Clone the protocol repository once and save the full text of every version of each
    docs page in PAGES, under raw/<page id>/.

    Versions are stored raw (gzipped JSON lines), so a parser fix applies to all of history at
    the next build without collecting again.
    """
    repo = work / "protocol"
    gitio.clone(f"https://github.com/{REPO}.git", repo, sparse=["docs"])
    for page_id, path in PAGES.items():
        out = raw / page_id
        out.mkdir(parents=True)
        (out / pathlib.PurePath(path).name).write_text((repo / path).read_text())
        with gzip.open(out / "versions.jsonl.gz", "wt") as f:
            for commit, date, at in gitio.file_versions(repo, path):
                text = gitio.show(repo, commit, at)
                if text is not None:
                    f.write(json.dumps({"commit": commit, "date": date, "path": at, "text": text}) + "\n")
    return {"source": REPO, "pages": PAGES, **gitio.head(repo)}


def read_history(path):
    """Parse every stored version into [{commit, date, path, entries}], oldest first."""
    rows = []
    with gzip.open(path, "rt") as f:
        for line in f:
            v = json.loads(line)
            entries = [{"entry_key": r["entry_key"], "name": r["name"], "section": r["section"]}
                       for r in parse(v["text"]) if r["kind"] == "listing"]
            rows.append({"commit": v["commit"], "date": v["date"], "path": v["path"], "entries": entries})
    return rows


def display_name(name):
    """A name for matching an entry to itself across versions: no markup, no '(coming soon)'."""
    name = re.sub(r"[_*`]", "", name or "")
    name = re.sub(r"\(\s*coming soon\s*\)", "", name, flags=re.I)
    return slug(name)


def canonical_keys(history_rows):
    """{entry_key: canonical entry_key}. When an entry's link changes, the new key is aliased to
    the old one if the name is the same and the old key is gone from that version."""
    canon, by_name = {}, {}
    for h in history_rows:
        keys = {e["entry_key"] for e in h["entries"]}
        live = {canon.get(k, k) for k in keys if k in canon}
        for e in h["entries"]:
            k, n = e["entry_key"], display_name(e["name"])
            if k not in canon:
                old = by_name.get(n)
                canon[k] = old if old and old not in live and old not in keys else k
                live.add(canon[k])
            if n:
                by_name[n] = canon[k]
    return canon


def history_tables(history_rows):
    """(entries, sizes, canon): one row per entry ever listed with its dates, the page size at
    each version, and the alias map from any entry_key to the entry's canonical key."""
    canon = canonical_keys(history_rows)
    versions = [(h["date"], h["commit"], {canon[e["entry_key"]] for e in h["entries"]}) for h in history_rows]
    spans = presence_spans(versions)
    last_seen = {}
    for h in history_rows:
        for e in h["entries"]:
            last_seen[canon[e["entry_key"]]] = e
    aliases = {}
    for k, c in canon.items():
        if k != c:
            aliases.setdefault(c, []).append(k)
    entries = []
    for key, s in spans.items():
        entries.append({
            "entry_key": key, "aliases": sorted(aliases.get(key, [])),
            "name": last_seen[key]["name"], "last_section": last_seen[key]["section"],
            "first_seen_at": s[0]["start"], "first_seen_commit": s[0]["start_commit"],
            "removed_at": s[-1]["end"], "removed_commit": s[-1]["end_commit"],
            "present": s[-1]["end"] is None, "times_relisted": len(s) - 1,
        })
    sizes = [{"date": d, "commit": c, "entries": n} for d, c, n in counts_over_time(versions)]
    return entries, sizes, canon
