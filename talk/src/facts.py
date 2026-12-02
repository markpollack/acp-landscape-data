"""Every number the talk quotes, from one snapshot.

    uv run python talk/src/facts.py 2026-11-30

Prints a JSON object. The slides in talk/src/deck.html quote these values; rerun after a refresh
and update the slides where a value changed.
"""
import json
import sys
from pathlib import Path

import duckdb

DATE = sys.argv[1] if len(sys.argv) > 1 else "2026-11-30"
ROOT = Path(__file__).resolve().parents[2]
con = duckdb.connect(str(ROOT / "snapshots" / DATE / "acp_landscape.duckdb"), read_only=True)
Q4 = "2026-10-01"
APRIL = "2026-04-14"


def one(sql):
    return con.execute(sql).fetchone()[0]


def rows(sql):
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def pairs(sql):
    return {str(k): v for k, v in con.execute(sql).fetchall()}


f = {"snapshot": DATE}

# Lists
f["registry_agents"] = one("SELECT count(*) FROM agents")
f["registry_feeds"] = pairs("SELECT feed, count(*) FROM registry_feeds GROUP BY 1 ORDER BY 1")
f["queue_prs"] = one("SELECT count(*) FROM queue")
f["queue_prs_adding_agent"] = one("SELECT count(*) FROM queue WHERE adds_new_agent")
f["queue_distinct_products"] = one("SELECT count(*) FROM queue_subjects")
f["agents_page"] = one("SELECT count(*) FROM catalog_entries WHERE source='acp-agents-page' AND present")
f["agents_page_not_in_registry"] = one("""
    SELECT count(*) FROM catalog_entries p WHERE p.source='acp-agents-page' AND p.present
    AND p.entity_id NOT IN (SELECT entity_id FROM catalog_entries WHERE source='acp-registry' AND present)""")
f["agents_all_lists"] = one("SELECT count(*) FROM agent_entities")
f["agents_all_lists_by_group"] = pairs("SELECT kind_group, count(*) FROM agent_entities GROUP BY 1 ORDER BY 2 DESC")

# Registry
f["registry_by_kind"] = pairs("SELECT kind, count(*) FROM agents GROUP BY 1 ORDER BY 2 DESC")
f["registry_on_april_14"] = one(f"SELECT listed_agents FROM registry_growth WHERE day <= DATE '{APRIL}' ORDER BY day DESC LIMIT 1")
f["registry_peak"] = rows("SELECT day, listed_agents FROM registry_growth ORDER BY listed_agents DESC, day DESC LIMIT 1")[0]
f["registry_listed_since_april"] = one(f"SELECT count(*) FROM agents WHERE CAST(first_listed_at AS TIMESTAMPTZ) > TIMESTAMPTZ '{APRIL}'")
f["registry_since_april_by_maker_type"] = pairs(f"""SELECT maker_type, count(*) FROM agents
    WHERE CAST(first_listed_at AS TIMESTAMPTZ) > TIMESTAMPTZ '{APRIL}' GROUP BY 1 ORDER BY 2 DESC""")
f["registry_since_april"] = rows(f"""SELECT name, maker, maker_type, CAST(first_listed_at AS TIMESTAMPTZ)::DATE AS listed
    FROM agents WHERE CAST(first_listed_at AS TIMESTAMPTZ) > TIMESTAMPTZ '{APRIL}' ORDER BY listed""")
f["registry_non_coding"] = rows("SELECT name, kind, maker FROM agents WHERE kind <> 'coding_agent' ORDER BY kind, name")
f["removals_by_kind"] = pairs("SELECT removal_kind, count(*) FROM registry_removals GROUP BY 1 ORDER BY 2 DESC")
f["removals_total"] = one("SELECT count(*) FROM registry_removals")
f["quarantine_spans"] = one("SELECT count(*) FROM quarantine")

# Queue
f["queue_products_by_kind"] = pairs("SELECT kind, count(*) FROM queue_subjects GROUP BY 1 ORDER BY 2 DESC")
f["queue_prs_with_review_decision"] = one("SELECT count(*) FROM queue WHERE review_decision IS NOT NULL")
f["queue_median_age_days"] = one("SELECT median(age_days) FROM queue")
f["merged_prs"] = one("SELECT count(*) FROM registry_pr_history WHERE outcome='merged'")
f["merged_median_hours_open"] = round(one("SELECT median(days_open) * 24 FROM registry_pr_history WHERE outcome='merged'"), 1)
f["queue_developer_workflows"] = rows("""SELECT subject, min(pr) AS pr, max(age_days) AS waiting_days, any_value(note) AS note
    FROM queue WHERE kind='developer_workflow' GROUP BY subject ORDER BY waiting_days DESC""")
f["queue_non_coding"] = rows("""SELECT subject, kind, min(pr) AS pr, any_value(note) AS note FROM queue
    WHERE kind IN ('domain_agent','general_agent','agent_platform') GROUP BY subject, kind ORDER BY kind, subject""")

# Clients
f["clients"] = one("SELECT count(*) FROM clients")
f["clients_in_editor"] = one("SELECT count(*) FROM clients WHERE surface='in_editor'")
f["clients_by_segment"] = pairs("SELECT segment, count(*) FROM clients GROUP BY 1 ORDER BY 2 DESC")
f["clients_q4_by_segment"] = pairs(f"""SELECT segment, count(*) FROM clients
    WHERE CAST(first_listed_at AS TIMESTAMPTZ) >= TIMESTAMPTZ '{Q4}' GROUP BY 1 ORDER BY 2 DESC""")
f["clients_by_quarter_segment"] = rows("""SELECT segment, date_trunc('quarter', CAST(first_listed_at AS TIMESTAMPTZ))::DATE AS quarter,
    count(*) AS n FROM clients GROUP BY ALL ORDER BY segment, quarter""")
f["dev_env_by_category"] = pairs("SELECT category, count(*) FROM clients WHERE segment='dev_environments' GROUP BY 1 ORDER BY 2 DESC")
f["workbench_by_subtype"] = pairs("SELECT subtype, count(*) FROM clients WHERE category='workbench' GROUP BY 1 ORDER BY 2 DESC")
f["workbench_software_dev"] = one("SELECT count(*) FROM clients WHERE category='workbench' AND coding_focus='software_dev'")
f["workbench_top_stars"] = rows("""SELECT name, github_stars FROM clients WHERE category='workbench' AND github_stars IS NOT NULL
    ORDER BY github_stars DESC LIMIT 5""")
f["workbench_median_stars"] = one("SELECT median(github_stars) FROM clients WHERE category='workbench'")
f["chat_by_subtype"] = pairs("SELECT subtype, count(*) FROM clients WHERE segment='chat_and_messaging' GROUP BY 1 ORDER BY 2 DESC")
f["chat_by_category"] = pairs("SELECT category, count(*) FROM clients WHERE segment='chat_and_messaging' GROUP BY 1 ORDER BY 2 DESC")
f["chat_team_workspace_software"] = one("SELECT count(*) FROM clients WHERE subtype='team_workspace' AND coding_focus='software_dev'")
f["chat_examples"] = rows("""SELECT subtype, name, github_stars, left(coalesce(description, ''), 140) AS description
    FROM clients WHERE segment='chat_and_messaging'
    QUALIFY row_number() OVER (PARTITION BY subtype ORDER BY github_stars DESC NULLS LAST) <= 4
    ORDER BY subtype, github_stars DESC NULLS LAST""")
f["integration_by_subtype"] = pairs("SELECT subtype, count(*) FROM clients WHERE segment='integration' GROUP BY 1 ORDER BY 2 DESC")
f["integration_max_stars"] = one("SELECT max(github_stars) FROM clients WHERE segment='integration'")
f["outside_ide_workflow_tools"] = rows("""SELECT name, category, github_stars FROM clients
    WHERE name IN ('acp-runner','PrismaLens','acpdbg','GetPullRequest','Orchestrator.inc') ORDER BY name""")

print(json.dumps(f, indent=1, default=str))
