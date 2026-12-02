# ACP landscape data

A dated, queryable record of the Agent Client Protocol (ACP) ecosystem. It covers both sides of the protocol:
- **agents**, which do the work (the "servers"): those listed in the ACP registry, those waiting in its queue of pull
  requests, and those on the ACP docs Agents page;
- **clients**, the apps people use, from the ACP docs Clients page.

Each snapshot is collected from public sources, dated from those sources' own git history, and published as a DuckDB
database, Parquet files and JSON lines. Every column is marked as a **fact** read from a source or a **judgment**
of ours, so you can always tell which is which.

## What's here

- **The data:** one folder per snapshot in `snapshots/<date>/`. Each holds `acp_landscape.duckdb`, which has every
  table and view; `tables/*.parquet` and `tables/*.jsonl`, the same tables; `raw/`, the source files the tables
  were built from; and `charts/`.
- **The charts:** PNGs in `snapshots/<date>/charts/`, each in `light`, `dark` and `deck` themes. You can look at
  them without installing anything.
- **The talk:** [The ACP Landscape, November 2026](talk/acp-landscape-2026-11.pdf) (PDF, 27 slides). It presents
  three findings from the 2026-11-30 snapshot. Its source is in `talk/src/`.
- **The schema:** [`schema.md`](schema.md) describes every table and column, and says whether each is a fact or a
  judgment.

## Headline numbers, snapshot 2026-11-30

| Side | List | Count |
|---|---|---|
| Agents | ACP registry (listed) | 46 |
| Agents | Registry queue (open pull requests) | 182 pull requests, 144 distinct agents |
| Agents | ACP docs Agents page | 52 |
| Agents | All three lists, deduplicated | 206: coding 143, general 26, platform 21, domain 8, workflow 8 |
| Clients | ACP docs Clients page | 189 products: 32 inside an editor, 157 outside |

Clients by segment: development environments outside the editor 65, chat and messaging 40, editors 32,
integration 13, other 39. The segments and kinds are our classification.

## Where the data comes from

Everything is public, and a collection run stores it all under `snapshots/<date>/raw/`:

| Source | What is taken | How |
|---|---|---|
| [ACP registry](https://github.com/agentclientprotocol/registry) | Every `agent.json`; the full git history of additions, removals, renames and parking; the history of `quarantine.json`; and the open, merged and closed pull requests, which give the queue | `git clone`, GitHub CLI |
| Registry feeds | The four published JSON feeds: Zed and most clients, JetBrains, JetBrains preview, and JetBrains Air | download from `cdn.agentclientprotocol.com` |
| [ACP docs](https://github.com/agentclientprotocol/agent-client-protocol) Clients and Agents pages | Every version of each page, from the docs' git history | sparse `git clone` |
| GitHub repositories | Stars, forks, language, licence and dates for every repository the sources link to | GitHub API |
| Client build manifests | `package.json`, `Cargo.toml` and the like, which show what each client's UI is built with | GitHub API |

**How entries are dated.** Each entry is dated from its source's own history, not from when it was collected:
- registry agents from the registry's git history;
- clients and docs-page agents from the page's git history;
- queued submissions from their pull requests.

Because the full history is re-derived on every run, a single snapshot already holds the whole timeline. A missed
day loses nothing.

**Raw files are write-once.** A snapshot's `raw/` folder is never edited. A parser fix applies to the stored raw
files at the next build, without collecting again.

## Facts and judgments

**Facts** come straight from a source and are never edited: names, dates, stars, pull request states.

**Judgments** live only in `classification/`, as CSV files reviewed by a person:
- whether a client is inside or outside an editor, and its category;
- an agent's kind and maker;
- why an agent was removed from the registry;
- which entries in different lists are the same product.

Each row has a `note` saying why. A reclassification is a reviewable diff, and the build reproduces the tables from
the CSVs.

When a source holds something not yet classified, such as a new client, agent, pull request or removal, the build
stops and names it, rather than guessing.

## Query the data

You need [uv](https://docs.astral.sh/uv/), which installs the right Python by itself. Nothing below needs the network
or a GitHub login.

```sh
git clone https://github.com/markpollack/acp-landscape-data.git
cd acp-landscape-data
uv sync
```

**DuckDB from Python:**

```sh
uv run python -c "import duckdb; c = duckdb.connect('snapshots/2026-11-30/acp_landscape.duckdb', read_only=True); print(c.sql('SELECT segment, count(*) AS clients FROM clients GROUP BY 1 ORDER BY 2 DESC'))"
```

**The DuckDB command line,** if you have it installed: `duckdb -readonly snapshots/2026-11-30/acp_landscape.duckdb`.

**Parquet:** pandas, Polars, Spark and DuckDB read Parquet directly. A glob over every snapshot compares them:

```sql
SELECT snapshot_date, count(*) AS clients
FROM 'snapshots/*/tables/clients.parquet'
GROUP BY 1 ORDER BY 1;
```

**The main tables** (all are in [`schema.md`](schema.md)):

| Table | One row per |
|---|---|
| `clients` | product on the docs Clients page, with surface, category, segment and GitHub metadata |
| `agents` | agent listed in the registry, with kind, maker, listing dates and quarantine history |
| `queue` | open pull request to the registry, with the product it submits and its age |
| `agent_entities` | agent across all three lists, deduplicated, with which lists it is in |
| `registry_events` | change to the registry: added, removed, renamed, parked, relisted |
| `catalog_entries` | entry in any list, normalized, with the keys that match it across lists |

Views such as `registry_growth`, `registry_removals`, `queue_subjects` and `entities_across_catalogs` answer
common questions directly.

**Some example questions:**

```sql
-- Why agents were delisted from the registry
SELECT removal_kind, count(*) FROM registry_removals GROUP BY 1 ORDER BY 2 DESC;

-- The submissions that have waited longest in the queue
SELECT subject, kind, oldest_age_days FROM queue_subjects ORDER BY oldest_age_days DESC LIMIT 5;

-- The largest agent workbenches
SELECT name, github_stars FROM clients WHERE category = 'workbench'
ORDER BY github_stars DESC NULLS LAST LIMIT 5;
```

### Explore with Claude

Open [Claude Code](https://claude.com/claude-code) in the repository folder and ask in plain English:
- "chart clients by the month they joined, inside versus outside an editor";
- "which agents were delisted and why";
- "how long have developer-workflow submissions waited";
- "which clients are team workspaces, and how many stars does each have".

Claude reads `CLAUDE.md` and `schema.md`, queries the database, and saves new charts to `scratch/` in the same style
as the talk.

## Caveats

- **Clients are counted once per product.** The docs page counts listings, and Orca, for example, has three.
- **Star counts are skewed.** Orca alone has about 147,000, so compare medians, not sums.
- **Tags are heuristics.** The `tag_*` and `platform_*` columns are regular-expression matches. Read the description
  before quoting one.
- **Categories, kinds and removal reasons are judgment.** The `note` and `summary` columns say why.
- **A date is when an entry joined a list.** `first_listed_at` is when a client joined the docs page, not when the
  product launched. `github_created_at` gives the repository's age.
- **Only the lists named above are collected.** npm, the VS Code and Open VSX marketplaces, the JetBrains
  Marketplace, and the agent lists built into clients are not yet collected. `catalogs.csv` lists every place known to
  publish ACP agents or clients, ranked, with its status.

## Collect a new snapshot

`bin/refresh` collects today's snapshot, builds the tables and draws the charts. It needs git and the
[GitHub CLI](https://cli.github.com/) logged in. It is safe to run daily: an existing snapshot is reused, not
collected again.

```sh
bin/refresh                              # collect, build and draw today's snapshot
uv run acp-build --date 2026-11-30       # rebuild one snapshot's tables from its raw files
uv run acp-charts --date 2026-11-30      # redraw its charts
uv run pytest                            # the tests, offline
```

When the build stops on unclassified entries, add rows for them to `classification/` and run it again.

The talk's numbers come from `uv run python talk/src/facts.py <date>`. `talk/src/build.sh` rebuilds its PDF from
`talk/src/deck.html` with headless Chrome.

Tested on Linux. macOS should work the same way: the scripts use only Python, uv, bash and git, and the charts use
matplotlib's default fonts.

## How it is built

```
src/acp_landscape/      the package
  collect.py            fetch one raw snapshot from every source       -> snapshots/<date>/raw/
  registry.py           ACP registry: agents, git history, parking, quarantine, removals
  clients_page.py       ACP docs pages: parser and full page history
  stack.py              client build manifests -> UI stack columns
  build.py              raw + classification -> tables                 -> snapshots/<date>/tables/, acp_landscape.duckdb
  charts.py             charts in light, dark and deck themes          -> snapshots/<date>/charts/
  normalize.py          identity keys and cross-list matching
  history.py            first seen, removed, relisted, from ordered versions of a list
  views.sql             DuckDB views
classification/         our judgments, one CSV per kind
catalogs.csv            every known list of ACP agents or clients, ranked
tests/                  pytest suite; no network
bin/refresh             collect today, build, draw
talk/                   the November 2026 talk as a PDF
  src/                  its HTML source, the script that computes its numbers, and the build
```

**Duplicates across lists.** Entries are joined automatically only on strong keys: the same GitHub repository,
package or web address. Names are never used to match. Weaker signals, such as the same site or the same display
name, become rows in `match_candidates` for review. A reviewed pair goes into `classification/identity.csv` as
`same` or `different`, so each judgment is made once.

**Adding a list.** A new catalog is a module with `collect(work, raw)`, which writes its raw files, plus a block in
`build.py` that turns them into `catalog_entries` rows with identity keys. Entries that share a key become one
product, so duplicates across lists show up in the `entities_across_catalogs` view.

## Licence

The code (`src/`, `tests/`, `bin/`, and the scripts in `talk/src/`) is under the [Apache License 2.0](LICENSE). The
data, charts and talk, including its HTML source, are under [CC BY 4.0](LICENSE-DATA): reuse them freely with credit. Raw files in `snapshots/<date>/raw/` are
copies of public material and stay under their sources' own terms.
