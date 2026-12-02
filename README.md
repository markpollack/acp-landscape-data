# ACP landscape data

A dated, queryable record of the Agent Client Protocol ecosystem: the agents in the ACP registry,
the submissions waiting in its queue, and the clients on the official clients page. Each client
is classified by whether it lives **inside an editor** or **outside one**, then by category, and
every entry carries the date it first appeared, taken from its source's own git history.

## Start here

- **The talk:** [The ACP Landscape, November 2026](talk/acp-landscape-2026-11.pdf) (PDF, 27 slides): three
  findings from the 2026-11-30 snapshot, the same numbers as the headline table below. Its source is
  `talk/src/deck.html`; `talk/src/facts.py` prints every number it quotes and `talk/src/build.sh` rebuilds the PDF.
- **The charts:** every chart as a PNG in `snapshots/2026-11-30/charts/`, in `light`, `dark` and `deck` themes. No
  install needed to look at them.
- **Explore the data with Claude:** clone the repository, open [Claude Code](https://claude.com/claude-code) in its
  folder and ask in plain English (see [Explore with Claude](#explore-with-claude)). `CLAUDE.md` tells Claude
  where the data is and how to answer.

## Headline numbers, snapshot 2026-11-30

ACP has two sides. **Agents** do the work (the "servers"); **clients** are the apps people use.

| Side | List | Count |
|---|---|---|
| Agents | ACP registry (listed) | 46 |
| Agents | Registry queue (open pull requests) | 182 PRs, 144 distinct agents |
| Agents | Docs Agents page | 52 |
| Agents | All three lists, deduplicated | 206: coding 143, general 26, platform 21, domain 8, workflow 8 |
| Clients | Docs Clients page | 189 products: 32 inside an editor, 157 outside |

Clients by segment: dev environments 65, chat and messaging 40, editors 32, integration 13, other 39.
Of the chat and messaging clients, 11 are team workspaces where people and agents work together (7 of them for
software teams) and 2 are business assistants.

What client UIs are built with (the `stack_*` columns): of the 145 clients with a public repository, 90 declare a UI
framework, and **65 of them are React**: 23 in Electron, 19 in Tauri, 14 on the web. Next come Swift and GPUI with 5
each and Kotlin Compose with 4.

## Layout

```
src/acp_landscape/      the package
  collect.py            fetch one raw snapshot from every source       -> snapshots/<date>/raw/
  registry.py           ACP registry: agents, git history, parking, quarantine, removals
  clients_page.py       ACP clients page: parser and full page history
  build.py              raw + classification -> tables                 -> snapshots/<date>/tables/, acp_landscape.duckdb
  charts.py             starter charts, light and dark                 -> snapshots/<date>/charts/
  normalize.py          identity keys and cross-catalog matching
  history.py            first seen, removed, relisted, from ordered versions of a list
  views.sql             DuckDB views
classification/         our judgment: clients, listings, agents, queue, removals, repo_overrides
tests/                  pytest suite; no network
bin/refresh             collect today, build, draw
schema.md               every table and column, fact or judgment
talk/                   the November 2026 talk as a PDF
  src/                  its HTML source, the script that computes its numbers, and the build
```

Raw files are write-once. All judgment lives in `classification/`, so a reclassification is a
reviewable diff, and the build reproduces the tables from it.

## Use

```sh
uv sync                      # once
uv run pytest                # the tests, offline
bin/refresh                  # collect today's snapshot, build it, draw the charts

duckdb snapshots/2026-11-30/acp_landscape.duckdb
uv run python -c "import duckdb; print(duckdb.connect('snapshots/2026-11-30/acp_landscape.duckdb').sql('FROM registry_removals'))"
```

The Parquet files read directly into pandas, Polars or DuckDB
(`SELECT * FROM 'snapshots/*/tables/clients.parquet'` unions every snapshot).

## Explore with Claude

You need [uv](https://docs.astral.sh/uv/) (it installs the right Python by itself) and Claude Code.

```sh
git clone https://github.com/markpollack/acp-landscape-data.git
cd acp-landscape-data
uv sync
claude
```

Then ask, for example:
- "chart clients by the month they joined, inside versus outside an editor";
- "which agents were delisted and why";
- "how long have developer-workflow submissions waited";
- "which clients are team workspaces, and how many stars does each have".

Claude reads `CLAUDE.md` and `schema.md`, queries the DuckDB file, and saves new charts to `scratch/` in the same
style as the talk. Nothing in this needs the network or a GitHub login. Redrawing the shipped charts is
`uv run acp-charts --date 2026-11-30`.

Tested on Linux. macOS should work the same way: the scripts use only Python, uv, bash and git, and the charts use
matplotlib's default fonts. Collecting a new snapshot (`bin/refresh`) also needs the
[GitHub CLI](https://cli.github.com/) logged in.

## Keeping it current

`bin/refresh` is safe to run daily. The registry and the clients page are re-derived in full
from git each time, so a missed day loses nothing. When a source holds something not yet
classified, the build stops and names it:
- a new client listing;
- a new registry agent;
- a new open pull request;
- a new delisting, which needs a reason.

Add those rows to `classification/` and run `bin/refresh` again.

## Catalogs

`catalogs.csv` lists every place known to publish ACP agents or clients, ranked by how much
it matters to where developers get agents. For each it records the owner, machine source,
today's count, how entries can be dated, who consumes it and whether it is collected yet.
- **Collected now:** the registry and its four published feeds (Zed, JetBrains, JetBrains
  preview, JetBrains Air), the docs Clients page, the docs Agents page, and the registry
  queue.
- **Planned:** agent lists built into clients (Toad, acpx, Orca and others), zed.dev and Zed's
  agent metrics, npm, the VS Code and Open VSX marketplaces, the JetBrains Marketplace,
  crates.io and PyPI dependents, and awesome lists.

## Duplicates across catalogs

Entries are joined automatically only on strong keys: the same GitHub repository, package or
web address. Weaker signals (the same site, the same name) become rows in `match_candidates`
for review. A reviewed pair goes into `classification/identity.csv` as `same` or `different`
and stops being proposed, so each judgment is made once.

## Adding a catalog

A catalog is a module with `collect(work, raw)`, which writes its raw files, plus a block in
`build.py` that turns them into `catalog_entries` rows with identity keys. Entries that share a
GitHub repository, a package name or a web address become one entity, so duplicates across
catalogs show up in the `entities_across_catalogs` view. Names are never used to match.

## Caveats

- **Clients are counted once per product.** The page counts listings, and Orca, for example, has
  three of them.
- **Star counts are skewed.** Orca alone has about 134,000, so compare medians, not sums.
- **Tags are heuristics.** The `tag_*` and `platform_*` columns are regular-expression matches;
  read the description before quoting one.
- **Categories and removal reasons are judgment.** The `note` and `summary` columns say why.
- **Dates come from the clients page's own history.** `first_listed_at` is when a client joined
  the page, not when the product launched; `github_created_at` gives the repository's age.

## Licence

The code (`src/`, `tests/`, `bin/`) is under the [Apache License 2.0](LICENSE). The data, charts and talk are under
[CC BY 4.0](LICENSE-DATA): reuse them freely with credit. Raw files in `snapshots/<date>/raw/` are copies of public
material and stay under their sources' own terms.
