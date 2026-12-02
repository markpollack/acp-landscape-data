# Schema

One snapshot lives in `snapshots/<date>/`. Every table is in three forms with the same rows:
`tables/<table>.jsonl`, `tables/<table>.parquet`, and a table in `acp_landscape.duckdb`.
Every row carries `snapshot_date`, so snapshots can be unioned and compared.

Columns are either **fact** (read from a source file) or **judgment** (from `classification/`).
A missing fact is null, never zero. Star counts are as GitHub reported them on the collection day.

**Dates.** Every entry is dated from its source's own history, not from when we first saw it:
registry agents from the registry's git history, clients from the clients page's git history,
queued submissions from the pull request. Timestamps are ISO 8601 strings with their original
offset; cast with `CAST(x AS TIMESTAMPTZ)` in DuckDB. Because history is re-derived on every
run, one snapshot already holds the full timeline; later snapshots add what changed since.

## clients — one row per distinct product on the official clients page

| column | kind | meaning |
|---|---|---|
| `client_id` | judgment | our stable id for the product |
| `name` | judgment | display name |
| `surface` | judgment | `in_editor`: the client is an editor, or a plugin inside one, and the agent works beside a document the user edits. `outside_editor`: everything else |
| `category` | judgment | second level, see the taxonomy below |
| `subtype` | judgment | for workbenches: `parallel_ade`, `multi_agent_shell`, `remote_console`, `editor_adjacent`; for chat: `channel_bridge` (one chat app to any agent), `team_workspace` (people and agents together), `personal_front_end`, `business_assistant`; for gateways: `app_calls_agent`, `protocol_bridge` (A2A, AHP), `transport` (WebSocket, HTTP, routing), `assistant_hub` |
| `segment` | derived | the story-level group: `editors` (in-editor categories), `dev_environments` (workbench, terminal, phone_remote), `chat_and_messaging` (chat_app, chat_bridge: people talk to an agent), `integration` (gateway: programs call an agent), `other` |
| `status` | judgment | `active` or `discontinued` |
| `editor_integration` | judgment | for `in_editor`: `native` (ACP built into the editor) or `plugin` |
| `host` | judgment | the editor, browser, notebook or engine a plugin lives in |
| `coding_focus` | judgment | `software_dev`, `general` (any task), `other_domain` (research, data, meetings, business) |
| `origin` | judgment | `major_vendor`, `company`, `independent` |
| `note` | judgment | why a call was made, especially a reclassification |
| `page_section` | fact | the page section of the product's main listing |
| `page_sections` | fact | every section the product is listed in |
| `listing_count` | fact | how many listings point at it |
| `first_listed_at` | fact | when any of its listings first appeared on the page (git history) |
| `days_listed` | fact | days from `first_listed_at` to the snapshot date |
| `reclassified` | derived | our surface disagrees with the page's section |
| `url`, `description` | fact | from the main listing |
| `github_*` | fact | repository metadata, when the listing links a GitHub repository |
| `tag_*` | derived | regular expression over the page and GitHub descriptions; a heuristic for slicing, read the text before quoting |
| `platform_*` | derived | platform names mentioned in the descriptions |
| `stack_ui_framework` | derived | the UI framework the repository's manifests declare most: `react` (includes Preact), `vue`, `svelte`, `solid`, `angular`, `lit`, `flutter`, `compose`, `gpui`, `egui`, `iced`, `dioxus`, `leptos`, `slint`, `qt`, `gradio`, `streamlit`, `swift`, `vanilla` (reviewed: plain JavaScript, no framework); null when none is declared or nothing was read |
| `stack_ui_frameworks` | derived | every UI framework declared, most-declared first (monorepos often have more than one) |
| `stack_app_shell` | derived | what the UI runs in: `electron`, `tauri`, `vscode_extension`, `jetbrains_plugin`, `obsidian_plugin`, `browser_extension`, `react_native`, `flutter`, `terminal` (Ink, OpenTUI, Ratatui, Bubble Tea, Textual and the like), `web`, `native_apple`, `android_or_desktop_native` (Jetpack Compose), `native_mobile` (reviewed), `native` |
| `stack_reviewed` | judgment | the three stack columns above come from `classification/stack.csv`, a reviewed call, rather than from the manifests |
| `stack_meta_frameworks` | derived | every app framework or build tool declared: `next`, `remix`, `nuxt`, `sveltekit`, `astro`, `expo` (often a mobile companion in the same repository), `vite` |
| `stack_ui_kits` | derived | UI and chat libraries declared: `tailwind`, `radix`, `shadcn`, `mui`, `antd`, `chakra`, `mantine`, `headlessui`, `daisyui`, `assistant-ui`, `vercel-ai-sdk`, `copilotkit`, `markdown`, `codemirror`, `monaco`, `xterm` |
| `stack_acp_sdk` | derived | the ACP SDK languages declared: `typescript`, `rust`, `python`, `kotlin`, `java`, `go` |

**Taxonomy.** `in_editor`: `code_editor`, `knowledge_editor` (Obsidian, Zotero, Markdown and LaTeX
writing), `game_engine` (Unity), `data_ide`. `outside_editor`: `workbench` (desktop or web
workspace for running coding agents, often several in parallel), `chat_app` (chat or assistant app,
not a coding workspace), `phone_remote` (steer agents on your own machines from a phone or another
device, or run them on the phone), `chat_bridge` (Slack, Telegram, Discord, WeChat, Lark, Matrix),
`terminal`, `orchestration` (workflows, schedules, task boards, DAGs), `gateway` (exposes ACP agents
over another protocol or transport: HTTP, A2A, AG-UI, OpenAI API, WebSocket), `notebook`,
`framework` (agent frameworks, SDKs, UI kits), `domain_app` (an app for another purpose that uses an
agent: meetings, reverse engineering, incidents, a launcher), `browser`, `dev_tool` (for ACP
developers).

**Stack columns.** Read from `raw/github-manifests.jsonl`: each repository's file tree and up to a
dozen of its shallowest build manifests (`package.json`, `Cargo.toml`, `pubspec.yaml`, `pyproject.toml`,
`go.mod`, Gradle files), skipping vendored, example and test copies. They say what a repository
*declares*, not how its UI is built: a dependency can be unused, and a repository that keeps its UI
elsewhere reads as null. Check the repository before quoting one. Snapshots collected before the file
existed have null stack columns; `acp-collect-stack --date <date>` adds it to an existing snapshot,
with each row's own `fetched_at`. Where the manifests mislead (several frontends in one repository, a website's
React, a native app beside a web console), `classification/stack.csv` holds the reviewed call and its reason.

## client_page_entries — every entry the clients page has ever listed

One row per `entry_key` (the normalized first URL of a bullet, section-independent), including
entries since removed: `name`, `last_section`, `first_seen_at`, `first_seen_commit`,
`removed_at`, `removed_commit`, `present`, `times_relisted`, `client_id` (when it is a current,
classified client).

## client_page_sizes — the page's size at every version

`date`, `commit`, `entries`.

## client_listings — one row per bullet on the page

`listing_key` (`<section>|<first URL>`), `page_section`, `line`, `depth`, `parent` (the host heading
for nested bullets), `name`, `url`, `description`, `client_id`, and `role`: `primary` (the product's
main listing), `also_listed` (the same product in another section, such as a mobile companion),
`variant` (another store or edition), `heading` (a host heading such as "Visual Studio Code").

## agents — one row per listed registry agent

Facts: `agent_id`, `name`, `version`, `description`, `authors`, `license`, `open_source_license`
(false only when the licence says proprietary), `distribution` (`binary`, `npx`, `uvx`),
`npm_package`, `has_preview`, `repository`, `lineage_id` (the id it was first listed under),
`previous_ids`, `first_listed_at`, `days_listed`, `times_delisted`, `quarantined`,
`quarantine_reason`, `times_quarantined`, `github_*`. Derived: `acp_adapter` (the
description says wrapper or adapter). Judgment: `kind` (`coding_agent`, `domain_agent`,
`framework`, `non_coding`), `maker`, `maker_type` (`major_vendor`, `ai_lab`, `startup`,
`independent`).

## registry_events — the registry's git history

`date`, `agent_id`, `lineage_id`, `event`, `from_id`, `listed_delta`, `commit`,
`commit_subject`, `pr`, `pr_title`; for delistings, the judgment columns `removal_kind`
(`auth_policy`, `failed_checks`, `rename`, `merged`, `consolidated`, `incidental`, `unexplained`)
and `removal_summary`, from `classification/removals.csv`. Events: `added`,
`removed`, `renamed`, `parked` and `unparked` (the registry delists an agent by moving it under a
directory starting with `_` and relists it by moving it back), `added_parked`, `deleted_parked`.
`listed_delta` is +1, 0 or −1 for the count of listed agents.

## quarantine — spans of time an agent's automatic updates were held back

`agent_id`, `quarantined_at`, `quarantine_commit`, `released_at`, `release_commit`, `reason` (as
first written in `quarantine.json`). A quarantined agent stays listed.

## catalog_entries — every entry of every catalog, normalized

`source` (`acp-registry`, `acp-clients-page`, `acp-agents-page`; more as catalogs are added, see
`catalogs.csv`), `entry_ref`, `name`, `entry_kind` (`agent` or `client`), `first_seen_at`,
`removed_at`, `present`, `identity_keys` (`repo:owner/name`, `pkg:npm-name`, `url:host/path`,
strongest first), `site_keys` and `entity_id`. Entries sharing any identity key, or joined as
`same` in `classification/identity.csv`, are one product. Names alone never join entries.

## match_candidates — possible duplicates awaiting review

Pairs of present entries from different catalogs that share a site (`site:augmentcode.com`) or a
display name (`name:fast-agent`) but are not yet one entity: `source`, `entry_ref`, `name`,
`same_as_source`, `same_as_ref`, `same_as_name`, `signals`. Review each into
`classification/identity.csv` with `relation` `same` or `different`; reviewed pairs leave this
table.

## registry_feeds — which agents each published registry feed carries

`agent_id`, `feed` (`registry` for Zed and most clients, `registry-for-jetbrains`,
`registry-for-jetbrains-preview`, `registry-for-jetbrains-air`), `version`.

## queue — one row per open registry pull request

Facts: `pr`, `title`, `url`, `author`, `created_at`, `updated_at`, `age_days` (to the snapshot
date), `is_draft`, `review_decision`, `labels`, `agent_dirs`, `adds_new_agent`. Judgment:
`subject` (the product, the same across resubmissions), `kind` (`coding_agent`,
`developer_workflow`, `domain_agent`, `general_agent`, `agent_platform`, `framework`, `unclear`,
`maintenance`), `community_adapter` (an unofficial adapter for someone else's agent), `maker`
(named only for known companies), `note`.

## registry_pr_history — merged and closed registry pull requests

`pr`, `title`, `outcome` (`merged`, `closed_unmerged`), `created_at`, `ended_at`, `days_open`,
`author`, `agent_dirs`.

## snapshot

Source commits and collection time for the snapshot.

## Views (DuckDB only)

`client_categories`, `section_vs_surface`, `registry_growth` (listed agents per day),
`clients_page_growth` (page entries per day), `clients_by_month_listed`, `registry_removals`
(every delisting with its reason), `queue_subjects` (distinct queued products, resubmissions
counted once), `entities_across_catalogs` (products in more than one catalog). Definitions are
in `src/acp_landscape/views.sql`.
