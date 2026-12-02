#!/usr/bin/env python3
"""Starter charts from one snapshot's DuckDB database, in light and dark themes.

Usage:  acp-charts [--date YYYY-MM-DD]
Writes: snapshots/<date>/charts/<name>-<theme>.png

Colors follow the dataviz reference palette: categorical slot 1 (blue) and slot 2 (orange),
stepped separately for the light and dark surfaces. Each chart is a query; copy one to make
another.
"""

import argparse
import datetime as dt
import pathlib

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.lines  # noqa: E402
import matplotlib.ticker  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]

THEMES = {
    "light": {"surface": "#fcfcfb", "text": "#0b0b0b", "muted": "#52514e", "grid": "#e4e3df",
              "s1": "#2a78d6", "s2": "#eb6834", "s3": "#1baf7a", "s4": "#eda100", "s5": "#e87ba4"},
    "dark": {"surface": "#1a1a19", "text": "#f0efec", "muted": "#c3c2b7", "grid": "#383835",
             "s1": "#3987e5", "s2": "#d95926", "s3": "#199e70", "s4": "#c98500", "s5": "#d55181"},
    # The slide decks' navy background; the dark-mode series steps, text in the deck's own inks.
    "deck": {"surface": "#020915", "text": "#f2f5f9", "muted": "#c7c9ce", "grid": "#23272e",
             "s1": "#3987e5", "s2": "#d95926", "s3": "#199e70", "s4": "#c98500", "s5": "#d55181"},
}

LABELS = {
    "code_editor": "Code editors and IDEs", "knowledge_editor": "Knowledge and writing editors",
    "game_engine": "Game engine editors", "data_ide": "Database IDE",
    "workbench": "Desktop and web workbenches", "chat_bridge": "Chat bridges (Slack, Telegram…)",
    "chat_app": "Chat and assistant apps", "phone_remote": "Phone and remote control",
    "gateway": "Gateways and protocol bridges", "terminal": "Terminal and CLI",
    "orchestration": "Orchestration and scheduling", "framework": "Frameworks and SDKs",
    "notebook": "Notebooks and data tools", "domain_app": "Domain apps", "browser": "Browser",
    "dev_tool": "ACP developer tools",
    "coding_agent": "Coding agents", "agent_platform": "Agent platforms, fleets, routers",
    "general_agent": "General assistants", "developer_workflow": "Developer workflows",
    "domain_agent": "Domain agents", "unclear": "Unclear", "framework_q": "Frameworks",
    "major_vendor": "Large vendors", "ai_lab": "AI labs", "startup": "Startups",
    "independent": "Independents",
}


def style(ax, t):
    ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True))
    ax.set_facecolor(t["surface"])
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(t["grid"])
    ax.tick_params(colors=t["muted"], length=0, labelsize=10)
    ax.xaxis.grid(True, color=t["grid"], linewidth=0.8)
    ax.set_axisbelow(True)


def figure(t, w=10, h=6):
    fig, ax = plt.subplots(figsize=(w, h), dpi=150)
    fig.patch.set_facecolor(t["surface"])
    style(ax, t)
    return fig, ax


def title(fig, ax, t, main, sub, source):
    fig.text(0.02, 0.965, main, color=t["text"], fontsize=15, fontweight="bold", va="top")
    fig.text(0.02, 0.915, sub, color=t["muted"], fontsize=10.5, va="top")
    fig.text(0.02, 0.02, source, color=t["muted"], fontsize=8.5)


def save(fig, out, name, theme):
    fig.savefig(out / f"{name}-{theme}.png", facecolor=fig.get_facecolor())
    plt.close(fig)


def clients_by_category(con, t, out, theme, date):
    rows = con.execute("""SELECT surface, category, count(*) n FROM clients
                      GROUP BY ALL ORDER BY surface DESC, n ASC""").fetchall()
    fig, ax = figure(t, 10, 6.6)
    names = [LABELS.get(c, c) for _, c, _ in rows]
    colors = [t["s1"] if s == "in_editor" else t["s2"] for s, _, _ in rows]
    bars = ax.barh(names, [n for *_, n in rows], color=colors, height=0.62)
    for b, (_, _, n) in zip(bars, rows):
        ax.text(b.get_width() + 0.4, b.get_y() + b.get_height() / 2, str(n), va="center",
                color=t["text"], fontsize=10)
    tot = con.execute("SELECT count(*) FILTER (WHERE surface='in_editor'), count(*) FROM clients").fetchone()
    ax.tick_params(axis="y", colors=t["text"])
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=t["s1"], label=f"Inside an editor ({tot[0]})"),
                       Patch(color=t["s2"], label=f"Outside an editor ({tot[1] - tot[0]})")],
              loc="lower right", frameon=False, labelcolor=t["text"], fontsize=10)
    fig.subplots_adjust(left=0.30, right=0.97, top=0.84, bottom=0.08)
    title(fig, ax, t, f"ACP clients: {tot[0]} of {tot[1]} live inside an editor",
          "Distinct products on the official clients page, by where the agent is used",
          f"Source: agentclientprotocol/agent-client-protocol, docs/get-started/clients.mdx, {date}. "
          "Categories are our classification.")
    save(fig, out, "clients-by-category", theme)


def registry_growth(con, t, out, theme, date):
    rows = con.execute("SELECT day, listed_agents FROM registry_growth ORDER BY day").fetchall()
    fig, ax = figure(t, 10, 5.4)
    ax.yaxis.grid(True, color=t["grid"], linewidth=0.8)
    ax.xaxis.grid(False)
    days = [d for d, _ in rows]
    vals = [int(v) for _, v in rows]
    ax.step(days, vals, where="post", color=t["s1"], linewidth=2)
    for label in ("2026-04-14", "2026-11-20"):
        v = int(con.execute(f"SELECT listed_agents FROM registry_growth WHERE day <= '{label}' "
                        "ORDER BY day DESC LIMIT 1").fetchone()[0])
        d = con.execute(f"SELECT DATE '{label}'").fetchone()[0]
        ax.plot([d], [v], "o", color=t["s1"], markersize=8, markeredgecolor=t["surface"], markeredgewidth=2)
        ax.annotate(f"{v} on {d:%b %-d}", (d, v), xytext=(-10, 12), textcoords="offset points",
                    color=t["text"], fontsize=10, ha="right")
    ax.annotate(f"{vals[-1]} today", (days[-1], vals[-1]), xytext=(0, -18), textcoords="offset points",
                color=t["text"], fontsize=10, ha="right")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.set_ylim(0, max(vals) * 1.18)
    fig.subplots_adjust(left=0.07, right=0.97, top=0.82, bottom=0.12)
    title(fig, ax, t, "ACP registry: listed agents since it opened",
          "Adds and relistings minus removals and parking, from the registry's git history",
          f"Source: github.com/agentclientprotocol/registry, history to {date}.")
    save(fig, out, "registry-growth", theme)


def queue_by_kind(con, t, out, theme, date):
    rows = con.execute("""SELECT kind, count(*) n FROM queue_subjects GROUP BY 1 ORDER BY n ASC""").fetchall()
    tot = con.execute("SELECT count(*), sum(open_prs) FROM queue_subjects").fetchone()
    fig, ax = figure(t, 10, 5)
    bars = ax.barh([LABELS.get(k, k) for k, _ in rows], [n for _, n in rows], color=t["s1"], height=0.6)
    for b, (_, n) in zip(bars, rows):
        ax.text(b.get_width() + 0.8, b.get_y() + b.get_height() / 2, str(n), va="center",
                color=t["text"], fontsize=10)
    ax.tick_params(axis="y", colors=t["text"])
    fig.subplots_adjust(left=0.30, right=0.97, top=0.80, bottom=0.11)
    title(fig, ax, t, f"Registry queue: {tot[0]} products waiting, most of them coding agents",
          f"Distinct products in {int(tot[1])} open submission pull requests, resubmissions counted once",
          f"Source: open pull requests on agentclientprotocol/registry, {date}. Kinds are our classification.")
    save(fig, out, "queue-by-kind", theme)


def agents_by_maker(con, t, out, theme, date):
    rows = con.execute("""SELECT maker_type, count(*) n FROM agents GROUP BY 1 ORDER BY n ASC""").fetchall()
    fig, ax = figure(t, 10, 4.2)
    bars = ax.barh([LABELS.get(k, k) for k, _ in rows], [n for _, n in rows], color=t["s1"], height=0.58)
    for b, (_, n) in zip(bars, rows):
        ax.text(b.get_width() + 0.3, b.get_y() + b.get_height() / 2, str(n), va="center",
                color=t["text"], fontsize=10)
    ax.tick_params(axis="y", colors=t["text"])
    n = sum(r[1] for r in rows)
    fig.subplots_adjust(left=0.20, right=0.97, top=0.76, bottom=0.13)
    title(fig, ax, t, f"ACP registry: who makes the {n} listed agents",
          "Large vendors: Google, GitHub, Amazon, Meta, IBM, JetBrains, Block, Snowflake, Alibaba, Tencent",
          f"Source: agentclientprotocol/registry agent.json files, {date}. Maker types are our classification.")
    save(fig, out, "agents-by-maker", theme)


def clients_over_time(con, t, out, theme, date):
    """Cumulative current clients by the date each first appeared on the page, per surface."""
    fig, ax = figure(t, 10, 5.4)
    ax.yaxis.grid(True, color=t["grid"], linewidth=0.8)
    ax.xaxis.grid(False)
    top = 0
    for surface, color, label in (("outside_editor", t["s2"], "Outside an editor"),
                                  ("in_editor", t["s1"], "Inside an editor")):
        rows = con.execute(f"""
            SELECT CAST(first_listed_at AS TIMESTAMPTZ)::DATE AS day, count(*) AS n FROM clients
            WHERE surface = '{surface}' AND first_listed_at IS NOT NULL GROUP BY 1 ORDER BY 1""").fetchall()
        days, total, vals = [], 0, []
        for d, n in rows:
            total += n
            days.append(d)
            vals.append(total)
        ax.step(days, vals, where="post", color=color, linewidth=2, label=label)
        ax.annotate(f"{label}: {total}", (days[-1], total), xytext=(-6, 8), textcoords="offset points",
                    color=t["text"], fontsize=10, ha="right")
        top = max(top, total)
    ax.set_ylim(0, top * 1.15)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.legend(loc="upper left", frameon=False, labelcolor=t["text"], fontsize=10)
    fig.subplots_adjust(left=0.07, right=0.97, top=0.82, bottom=0.12)
    title(fig, ax, t, "ACP clients by when they joined the clients page",
          "Today's clients, counted from the day each first appeared; clients since removed are not shown",
          f"Source: git history of docs/get-started/clients.mdx in agentclientprotocol/agent-client-protocol, to {date}.")
    save(fig, out, "clients-over-time", theme)


SEGMENT_LABELS = [("editors", "s1", "IDEs and editors"),
                  ("dev_environments", "s2", "Development environments outside the editor"),
                  ("chat_and_messaging", "s3", "Chat and messaging (people)"),
                  ("integration", "s5", "Integration (programs)"),
                  ("other", "s4", "Frameworks, orchestration, notebooks, other")]


def segments_over_time(con, t, out, theme, date):
    """Cumulative current clients by first-listed date, one line per segment."""
    fig, ax = figure(t, 10.5, 5.8)
    ax.yaxis.grid(True, color=t["grid"], linewidth=0.8)
    ax.xaxis.grid(False)
    top = 0
    for seg, slot, label in SEGMENT_LABELS:
        rows = con.execute(f"""
            SELECT CAST(first_listed_at AS TIMESTAMPTZ)::DATE AS day, count(*) FROM clients
            WHERE segment = '{seg}' AND first_listed_at IS NOT NULL GROUP BY 1 ORDER BY 1""").fetchall()
        days, vals, total = [], [], 0
        for d, n in rows:
            total += n
            days.append(d)
            vals.append(total)
        ax.step(days, vals, where="post", color=t[slot], linewidth=2, label=f"{label} ({total})")
        top = max(top, total)
    ax.set_ylim(0, top * 1.12)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.legend(loc="upper left", frameon=False, labelcolor=t["text"], fontsize=10)
    fig.subplots_adjust(left=0.07, right=0.97, top=0.83, bottom=0.14)
    title(fig, ax, t, "Where ACP clients are growing",
          "Today's clients by the day each joined the clients page, grouped into five segments",
          "Development environments = workbenches, terminals, phone and remote control; chat = chat apps and bridges; "
          "integration = gateways.\n"
          f"Source: git history of the ACP clients page, to {date}. Segments are our classification.")
    save(fig, out, "segments-over-time", theme)


AGENT_GROUP_LABELS = [("coding", "s1", "Coding agents"),
                      ("platform", "s2", "Frameworks and agent platforms"),
                      ("general", "s3", "General-purpose, non-coding, unclear"),
                      ("domain", "s4", "Domain agents"),
                      ("workflow", "s5", "Developer workflows")]

AGENT_SOURCES = {
    "acp-registry": ("agents-registry-over-time", "ACP agents in the registry",
                     "Today's listed agents by the day each was first listed, by kind",
                     "Source: git history of the ACP registry"),
    "acp-registry-queue": ("agents-queue-over-time", "ACP agents waiting in the registry's queue",
                           "Today's open submissions by the day each product first opened a pull request, by kind",
                           "Source: open pull requests of the ACP registry; resubmissions count once"),
    "acp-agents-page": ("agents-page-over-time", "ACP agents on the docs Agents page",
                        "Today's entries by the day each joined the Agents page, by kind",
                        "Source: git history of the ACP docs Agents page"),
    None: ("agents-all-over-time", "All ACP agents, every list merged",
           "Each agent once, by the day it first appeared on any list: registry, queue or Agents page",
           "Sources: the ACP registry, its open pull requests and the docs Agents page, joined by product"),
}


def agent_kinds_over_time(con, t, out, theme, date, source):
    """Cumulative agents by the day each appeared, one line per kind group: one catalog, or all merged."""
    name, main, sub, src = AGENT_SOURCES[source]
    fig, ax = figure(t, 10.5, 5.8)
    ax.yaxis.grid(True, color=t["grid"], linewidth=0.8)
    ax.xaxis.grid(False)
    top, handles = 0, []
    for group, slot, label in AGENT_GROUP_LABELS:
        if source is None:
            sql = f"""SELECT CAST(first_seen_at AS TIMESTAMPTZ)::DATE, count(*) FROM agent_entities
                      WHERE kind_group = '{group}' GROUP BY 1 ORDER BY 1"""
        else:
            sql = f"""SELECT CAST(c.first_seen_at AS TIMESTAMPTZ)::DATE, count(DISTINCT c.entity_id)
                      FROM catalog_entries c JOIN agent_entities a USING (entity_id)
                      WHERE c.source = '{source}' AND c.present AND a.kind_group = '{group}'
                      GROUP BY 1 ORDER BY 1"""
        days, vals, total = [], [], 0
        for d, n in con.execute(sql).fetchall():
            total += n
            days.append(d)
            vals.append(total)
        if days:
            days.append(dt.date.fromisoformat(date))  # each line runs to the snapshot date
            vals.append(total)
            line, = ax.step(days, vals, where="post", color=t[slot], linewidth=2, label=f"{label} ({total})")
        else:
            line = matplotlib.lines.Line2D([], [], color=t[slot], linewidth=2, label=f"{label} (0)")
        handles.append(line)
        top = max(top, total)
    ax.set_ylim(0, top * 1.12)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.legend(handles=handles, loc="upper left", frameon=False, labelcolor=t["text"], fontsize=10)
    fig.subplots_adjust(left=0.07, right=0.97, top=0.83, bottom=0.14)
    title(fig, ax, t, main, sub,
          "Kinds: platforms = frameworks, fleets and routers; general = general assistants, non-coding and unclear.\n"
          f"{src}, to {date}. Kinds are our classification.")
    save(fig, out, name, theme)


SUBTYPE_LABELS = {"channel_bridge": "Bridge one chat app to any agent",
                  "team_workspace": "Team workspace: people and agents together",
                  "personal_front_end": "Personal chat front end",
                  "business_assistant": "Business assistant"}


def chat_breakdown(con, t, out, theme, date):
    rows = con.execute("""SELECT subtype, count(*) FILTER (WHERE category = 'chat_bridge') AS bridges,
                                 count(*) FILTER (WHERE category = 'chat_app') AS apps, count(*) AS n
                          FROM clients WHERE segment = 'chat_and_messaging'
                          GROUP BY 1 ORDER BY n ASC""").fetchall()
    fig, ax = figure(t, 10, 4.6)
    names = [SUBTYPE_LABELS.get(r[0], r[0]) for r in rows]
    bridges = [r[1] for r in rows]
    apps = [r[2] for r in rows]
    ax.barh(names, bridges, color=t["s3"], height=0.6, label="Chat bridges (into Slack, Telegram, WeChat…)")
    ax.barh(names, apps, left=bridges, color=t["s1"], height=0.6, label="Chat apps (their own interface)",
            edgecolor=t["surface"], linewidth=2)
    for i, r in enumerate(rows):
        ax.text(r[3] + 0.3, i, str(r[3]), va="center", color=t["text"], fontsize=10)
    ax.tick_params(axis="y", colors=t["text"])
    ax.legend(loc="lower right", frameon=False, labelcolor=t["text"], fontsize=9.5)
    total = sum(r[3] for r in rows)
    ax.set_xlim(0, max(r[3] for r in rows) * 1.1)
    fig.subplots_adjust(left=0.36, right=0.97, top=0.78, bottom=0.12)
    title(fig, ax, t, f"Chat and messaging: {total} clients",
          "What each one is for, from its own description",
          f"Source: ACP clients page, {date}. Kinds are our classification.")
    save(fig, out, "chat-breakdown", theme)


def new_per_quarter(con, t, out, theme, date):
    """New clients per quarter, one small panel per segment; the current quarter is partial."""
    rows = con.execute("""
        SELECT segment, date_trunc('quarter', CAST(first_listed_at AS TIMESTAMPTZ))::DATE AS q, count(*)
        FROM clients WHERE first_listed_at IS NOT NULL GROUP BY ALL""").fetchall()
    quarters = sorted({q for _, q, _ in rows})
    counts = {(s, q): n for s, q, n in rows}
    as_of = con.execute(f"SELECT DATE '{date}'").fetchone()[0]
    current = max(quarters)
    fig, axes = plt.subplots(1, len(SEGMENT_LABELS), figsize=(14, 4.8), dpi=150, sharey=True)
    fig.patch.set_facecolor(t["surface"])
    top = max(counts.values())
    for ax, (seg, slot, label) in zip(axes, SEGMENT_LABELS):
        style(ax, t)
        ax.xaxis.grid(False)
        ax.yaxis.grid(True, color=t["grid"], linewidth=0.8)
        vals = [counts.get((seg, q), 0) for q in quarters]
        for i, (q, v) in enumerate(zip(quarters, vals)):
            partial = q == current
            ax.bar(i, v, width=0.66, color=t["surface"] if partial else t[slot], edgecolor=t[slot],
                   linewidth=1.6, hatch="////" if partial else None)
            if v:
                ax.text(i, v + top * 0.02, str(v), ha="center", va="bottom", color=t["text"], fontsize=9)
        ax.set_xticks(range(len(quarters)))
        ax.set_xticklabels([f"Q{(q.month - 1) // 3 + 1}\n{q.year}" for q in quarters], fontsize=8.5)
        ax.set_title(label.replace(" outside the editor", "\noutside the editor")
                     .replace(" (", "\n(").replace("Frameworks, orchestration, notebooks, other",
                                                    "Frameworks, orchestration,\nnotebooks, other"),
                     color=t["text"], fontsize=10, loc="left")
        ax.set_ylim(0, top * 1.15)
    fig.subplots_adjust(left=0.05, right=0.99, top=0.70, bottom=0.17, wspace=0.12)
    fig.text(0.02, 0.965, "New ACP clients per quarter, by segment", color=t["text"], fontsize=15,
             fontweight="bold", va="top")
    fig.text(0.02, 0.905, f"Today's clients by the quarter each joined the clients page; the hatched bar is the "
             f"current quarter, to {as_of:%b %-d}", color=t["muted"], fontsize=10.5, va="top")
    fig.text(0.02, 0.02, f"Source: git history of the ACP clients page, to {date}. Clients since removed are not "
             "counted. Segments are our classification.", color=t["muted"], fontsize=8.5)
    save(fig, out, "new-per-quarter", theme)


UI_FAMILIES = [("react", "React"), ("gpui", "Rust native (GPUI, egui)"), ("egui", None), ("swift", "Swift (Apple)"),
               ("compose", "Kotlin Compose"), ("vue", "Vue"), ("vanilla", "Plain JavaScript"),
               ("flutter", "Flutter"), ("svelte", "Svelte"), ("solid", "Solid")]


def client_ui_frameworks(con, t, out, theme, date):
    rows = dict(con.execute("""SELECT stack_ui_framework, count(*) FROM clients
                               WHERE github_repo IS NOT NULL GROUP BY 1""").fetchall())
    rows["gpui"] = rows.get("gpui", 0) + rows.pop("egui", 0)
    none = rows.pop(None, 0)
    fams = [(key, label, rows.get(key, 0)) for key, label in UI_FAMILIES if label and rows.get(key)]
    fams.sort(key=lambda f: f[2])
    with_ui = sum(n for *_, n in fams)
    react = rows.get("react", 0)
    rust_react = con.execute("""SELECT count(*) FROM clients WHERE stack_ui_framework = 'react'
                                AND github_language <> 'TypeScript' AND github_language <> 'JavaScript'""").fetchone()[0]
    fig, ax = figure(t, 10, 5.6)
    bars = ax.barh([label for _, label, _ in fams], [n for *_, n in fams], height=0.62,
                   color=[t["s1"] if key == "react" else t["muted"] for key, _, _ in fams])
    for b, (_, _, n) in zip(bars, fams):
        ax.text(b.get_width() + 0.6, b.get_y() + b.get_height() / 2, str(n), va="center", color=t["text"], fontsize=10)
    ax.tick_params(axis="y", colors=t["text"])
    fig.subplots_adjust(left=0.27, right=0.97, top=0.80, bottom=0.12)
    title(fig, ax, t, f"React draws {react} of the {with_ui} ACP client UIs we can read",
          f"Clients with a public repository, by the UI framework their manifests declare. {rust_react} of the React\n"
          f"ones are labelled another language on GitHub (often a Rust/Tauri shell). Another {none} declare none:\n"
          "chat bridges, CLIs and plugins without a UI of their own.",
          f"Source: the clients' GitHub repositories (package.json, Cargo.toml, Gradle and others), snapshot {date}; "
          "14 reviewed calls in classification/stack.csv.")
    save(fig, out, "client-ui-frameworks", theme)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--date")
    args = p.parse_args()
    date = args.date or sorted(d.name for d in (ROOT / "snapshots").iterdir() if d.is_dir())[-1]
    snap = ROOT / "snapshots" / date
    out = snap / "charts"
    out.mkdir(exist_ok=True)
    con = duckdb.connect(str(snap / "acp_landscape.duckdb"), read_only=True)
    for theme, t in THEMES.items():
        plt.rcParams["font.family"] = "DejaVu Sans"
        for chart in (clients_by_category, clients_over_time, segments_over_time, new_per_quarter, chat_breakdown,
                      registry_growth,
                      queue_by_kind, agents_by_maker, client_ui_frameworks):
            chart(con, t, out, theme, date)
        for source in AGENT_SOURCES:
            agent_kinds_over_time(con, t, out, theme, date, source)
    print("wrote", ", ".join(sorted(f.name for f in out.glob("*.png"))))


if __name__ == "__main__":
    main()
