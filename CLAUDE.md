# Working with the ACP landscape data

People use this repository to ask questions about the Agent Client Protocol (ACP) ecosystem and get
answers and charts. They may not be programmers. Answer in plain language, show the number and where it
came from, and offer a chart when one helps.

## Read first

1. `schema.md`: every table and column, and whether it is a **fact** (read from a source) or a
   **judgment** (our classification). Read it before writing a query.
2. `README.md`: the headline numbers, the caveats, and how the lists relate.

## The two sides: don't mix them

- **Agents** do the work (the "servers"). They come from three lists: the ACP registry (`agents`), its
  queue of open pull requests (`queue`), and the docs Agents page. `agent_entities` merges all three,
  deduplicated, with `kind_group` and which lists each agent is in.
- **Clients** are the apps people use (`clients`), from the docs Clients page. `surface` says inside or
  outside an editor; `segment` and `category` say what kind.

When you give a count, say which side and which list it comes from.

## Where the data is

The latest snapshot is the newest folder in `snapshots/` (today, `snapshots/2026-11-30/`):
- `acp_landscape.duckdb`: every table, plus the views in `src/acp_landscape/views.sql`;
- `tables/*.parquet`: the same tables, one file each;
- `charts/`: the charts the talk uses, each in `light`, `dark` and `deck` themes.

Query with DuckDB from Python, read-only:

```sh
uv run python -c "import duckdb; c = duckdb.connect('snapshots/2026-11-30/acp_landscape.duckdb', read_only=True); print(c.sql('SELECT segment, count(*) FROM clients GROUP BY 1 ORDER BY 2 DESC'))"
```

Run `uv sync` once if `.venv/` is missing. Nothing here needs the network.

## Making a chart

- Use matplotlib and the styling in `src/acp_landscape/charts.py`: its `THEMES`, `style`, `figure`,
  `title` and `save` functions, and its `LABELS` for display names. Charts then match the talk.
- Put a new chart in `scratch/`, which git ignores, unless the person asks to add it to the repo. Make the
  `light` theme by default, and `deck` when the chart is for slides.
- Every chart's subtitle says the side, the list and the snapshot date.
- Open the image when it's done so the person can see it.

## Rules

- **Don't change the data to get an answer.** Raw files in `snapshots/<date>/raw/` are write-once.
  Classifications live only in `classification/`; change one only when the person asks, and say which
  rows changed. Then rebuild with `uv run acp-build --date <date>`.
- **Say when a number is judgment.** Categories, kinds, surfaces and removal reasons are our calls; the
  `note` columns say why.
- **Mind the caveats in the README**: clients are counted per product, not per listing; star counts are
  skewed, so use medians; `tag_*` columns are rough text matches.
- **Refreshing** (`bin/refresh`) collects new data from GitHub and needs `gh` logged in. Do it only when
  asked. If the build stops naming unclassified entries, show them to the person rather than guessing.
- Run `uv run pytest` after any code change.
