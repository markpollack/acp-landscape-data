"""Collect one raw snapshot from every source.

Usage:  acp-collect [--date YYYY-MM-DD] [--root DIR]
Writes: <root>/snapshots/<date>/raw/<source>/...  and raw/manifest.json

Raw files are write-once: an existing snapshot directory is refused. Needs git and an
authenticated gh CLI. History-backed sources (the registry, the clients page) are re-derived in
full from git on every run, so a missed day loses nothing.
"""

import argparse
import csv
import datetime as dt
import json
import pathlib
import sys
import tempfile

from . import clients_page, gitio, registry, stack
from .normalize import github_repo

DEFAULT_ROOT = pathlib.Path(__file__).resolve().parents[2]


def collect_github(raw):
    """Repository metadata for every GitHub repository the sources link to."""
    repos = set()
    for r in clients_page.parse((raw / "clients-page" / "clients.mdx").read_text()):
        repos.update(filter(None, (github_repo(u) for u in r["links"])))
    for f in (raw / "registry" / "agents").glob("*.json"):
        repos.add(github_repo(json.loads(f.read_text()).get("repository")))
    overrides = DEFAULT_ROOT / "classification" / "repo_overrides.csv"
    if overrides.exists():   # repositories the page does not link but classification names
        repos.update(filter(None, (r["github_repo"] for r in csv.DictReader(open(overrides)))))
    repos.discard(None)
    with open(raw / "github-repos.jsonl", "w") as out:
        for repo in sorted(repos):
            data = gitio.gh_json("api", f"repos/{repo}")
            row = {"repo": repo, "found": data is not None}
            if data:
                row.update({k: data.get(k) for k in (
                    "full_name", "description", "stargazers_count", "forks_count", "created_at",
                    "pushed_at", "language", "archived", "topics", "homepage")})
                row["license"] = (data.get("license") or {}).get("spdx_id")
                row["owner_type"] = data["owner"]["type"]
            out.write(json.dumps(row) + "\n")
    return {"repositories": len(repos)}


def collect(root, date):
    raw = root / "snapshots" / date / "raw"
    if raw.exists():
        sys.exit(f"{raw} exists; raw snapshots are write-once")
    raw.mkdir(parents=True)
    manifest = {"collected_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "sources": {}}
    with tempfile.TemporaryDirectory() as tmp:
        work = pathlib.Path(tmp)
        manifest["sources"]["registry"] = registry.collect(work, raw)
        manifest["sources"]["docs-pages"] = clients_page.collect(work, raw)
    manifest["sources"]["registry-feeds"] = registry.collect_feeds(raw)
    manifest["sources"]["github"] = collect_github(raw)
    manifest["sources"]["github-manifests"] = stack.collect(raw)
    manifest["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    (raw / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--date", default=dt.date.today().isoformat())
    p.add_argument("--root", type=pathlib.Path, default=DEFAULT_ROOT)
    args = p.parse_args()
    print(json.dumps(collect(args.root, args.date), indent=2))


if __name__ == "__main__":
    main()
