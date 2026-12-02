from acp_landscape.clients_page import display_name, history_tables, parse

PAGE = """---
title: Clients
---

Intro text with a - dash that is not a list.

## Editors and IDEs

- [Zed](https://zed.dev/docs/ai/external-agents)
- Emacs via [agent-shell.el](https://github.com/xenodium/agent-shell)
- [neovim](https://neovim.io)
  - through the [CodeCompanion](https://github.com/olimorris/codecompanion.nvim) plugin
  - through the [avante.nvim](https://github.com/yetone/avante.nvim) plugin
- Visual Studio Code
  - [ACP Client](https://github.com/formulahendry/vscode-acp) extension
- [Pulsar](https://pulsar-edit.dev) — through the [pulsar-acp-agent](https://github.com/hovancik/pulsar-acp-agent) package

## Desktop and Web

- [Orca](https://onorca.dev) ([GitHub](https://github.com/stablyai/orca)) — multi-agent workbench (macOS)
- [Braide](https://braide.dev) - Parallel sessions and worktrees
- [Orca](https://onorca.dev) — listed twice in one section
"""


def by_name(rows):
    return {r["name"]: r for r in rows}


def test_sections_names_urls_and_descriptions():
    rows = by_name(parse(PAGE))
    assert rows["Zed"]["section"] == "Editors and IDEs"
    assert rows["Zed"]["url"] == "https://zed.dev/docs/ai/external-agents"
    assert rows["Braide"]["description"] == "Parallel sessions and worktrees"
    assert rows["Pulsar"]["description"].startswith("through the [pulsar-acp-agent]")
    first_orca = next(r for r in parse(PAGE) if r["name"] == "Orca")
    assert first_orca["links"] == ["https://onorca.dev", "https://github.com/stablyai/orca"]


def test_plain_text_hosts_and_via_phrases():
    rows = by_name(parse(PAGE))
    assert "agent-shell.el" in rows                      # "Emacs via [x]" names the link
    vsc = rows["Visual Studio Code"]
    assert vsc["url"] is None and vsc["kind"] == "heading"
    assert vsc["entry_key"] == "name:visual-studio-code"


def test_nested_bullets_record_their_host_and_headings_are_marked():
    rows = by_name(parse(PAGE))
    assert rows["neovim"]["kind"] == "heading"
    assert rows["CodeCompanion"]["parent"] == "neovim" and rows["CodeCompanion"]["depth"] == 1
    assert rows["ACP Client"]["parent"] == "Visual Studio Code"
    assert rows["Zed"]["kind"] == "listing" and rows["Zed"]["parent"] is None


def test_listing_keys_are_unique_and_entry_keys_ignore_section():
    rows = parse(PAGE)
    keys = [r["listing_key"] for r in rows]
    assert len(keys) == len(set(keys))
    orcas = [r for r in rows if r["name"] == "Orca"]
    assert orcas[0]["entry_key"] == orcas[1]["entry_key"] == "onorca.dev"
    assert orcas[0]["listing_key"] != orcas[1]["listing_key"]


def test_front_matter_and_prose_are_not_listings():
    names = [r["name"] for r in parse(PAGE)]
    assert not any("dash" in n for n in names)


def test_history_tables_date_entries_and_keep_removed_ones():
    history = [
        {"commit": "c1", "date": "2026-01-01", "entries": [
            {"entry_key": "zed.dev", "name": "Zed", "section": "Editors"},
            {"entry_key": "gone.dev", "name": "Gone", "section": "Desktop"}]},
        {"commit": "c2", "date": "2026-02-01", "entries": [
            {"entry_key": "zed.dev", "name": "Zed", "section": "Editors and IDEs"},
            {"entry_key": "new.dev", "name": "New", "section": "Desktop"}]},
    ]
    entries, sizes, _ = history_tables(history)
    e = {x["entry_key"]: x for x in entries}
    assert e["zed.dev"]["first_seen_at"] == "2026-01-01" and e["zed.dev"]["present"]
    assert e["zed.dev"]["last_section"] == "Editors and IDEs"
    assert e["gone.dev"]["removed_at"] == "2026-02-01" and not e["gone.dev"]["present"]
    assert e["new.dev"]["first_seen_commit"] == "c2"
    assert [s["entries"] for s in sizes] == [2, 2]


def test_a_description_written_as_a_sub_bullet_is_not_a_listing():
    page = "## Frameworks\n\n- [AgentPool](https://agentpool.dev)\n  - with built-in ACP integration\n" \
           "- [neovim](https://neovim.io)\n  - through the [X](https://github.com/a/x) plugin\n"
    names = [r["name"] for r in parse(page)]
    assert names == ["AgentPool", "neovim", "X"]


def test_display_name_drops_markup_and_coming_soon():
    assert display_name("JetBrains _(coming soon)_") == display_name("JetBrains") == "jetbrains"
    assert display_name("`agents-features-acp`") == "agents-features-acp"


def v(commit, date, *entries):
    return {"commit": commit, "date": date,
            "entries": [{"entry_key": k, "name": n, "section": "S"} for k, n in entries]}


def test_a_changed_link_with_the_same_name_is_the_same_entry():
    history = [
        v("c1", "2025-10-01", ("name:jetbrains-coming-soon", "JetBrains _(coming soon)_")),
        v("c2", "2025-12-06", ("jetbrains.com/help/acp", "JetBrains")),
        v("c3", "2026-09-11", ("jetbrains.com/help/acp", "JetBrains"), ("cpcl.dev", "Capsule")),
        v("c4", "2026-11-16", ("jetbrains.com/help/acp", "JetBrains"), ("github.com/r/capsule", "Capsule")),
    ]
    entries, _, canon = history_tables(history)
    e = {x["name"]: x for x in entries}
    assert len(entries) == 2
    assert e["JetBrains"]["first_seen_at"] == "2025-10-01" and e["JetBrains"]["present"]
    assert e["JetBrains"]["aliases"] == ["jetbrains.com/help/acp"]
    assert e["Capsule"]["first_seen_at"] == "2026-09-11" and e["Capsule"]["present"]
    assert canon["github.com/r/capsule"] == "cpcl.dev"


def test_two_live_entries_with_the_same_name_stay_separate():
    history = [v("c1", "2026-01-01", ("a.dev/vs", "Poolside Assistant"), ("a.dev/vscode", "Poolside Assistant"))]
    entries, _, _ = history_tables(history)
    assert len(entries) == 2


def test_a_name_reused_after_a_real_removal_is_joined_only_when_the_old_entry_is_gone():
    history = [
        v("c1", "2026-01-01", ("old.dev", "Gone")),
        v("c2", "2026-02-01"),
        v("c3", "2026-03-01", ("new.dev", "Gone")),
    ]
    entries, _, _ = history_tables(history)
    [e] = entries
    assert e["times_relisted"] == 1 and e["first_seen_at"] == "2026-01-01"
