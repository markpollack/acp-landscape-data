-- Convenience views over one snapshot. Each is plain SQL over the tables.

-- Clients counted once per product, by the two levels of the taxonomy.
CREATE VIEW client_categories AS
SELECT surface, category, count(*) AS clients,
       sum(github_stars) AS github_stars_known,
       count(github_stars) AS clients_with_star_data,
       min(first_listed_at) AS earliest_listed
FROM clients
GROUP BY ALL
ORDER BY surface, clients DESC;

-- The page's own sections against our surface: where the page and the taxonomy disagree.
CREATE VIEW section_vs_surface AS
SELECT page_section, surface, category, count(*) AS clients
FROM clients
GROUP BY ALL
ORDER BY page_section, clients DESC;

-- Listed agents per day: +1 per add or relisting, -1 per removal or parking; renames are 0.
CREATE VIEW registry_growth AS
WITH steps AS (
    SELECT CAST(date AS TIMESTAMPTZ)::DATE AS day, sum(listed_delta) AS delta
    FROM registry_events
    GROUP BY 1
)
SELECT day, delta, sum(delta) OVER (ORDER BY day) AS listed_agents
FROM steps
ORDER BY day;

-- Entries on the clients page at the end of each day it changed.
CREATE VIEW clients_page_growth AS
SELECT CAST(date AS TIMESTAMPTZ)::DATE AS day, arg_max(entries, date) AS entries
FROM client_page_sizes
GROUP BY 1
ORDER BY 1;

-- Current clients by the month they first appeared on the page, split by surface.
CREATE VIEW clients_by_month_listed AS
SELECT date_trunc('month', CAST(first_listed_at AS TIMESTAMPTZ))::DATE AS month, surface, count(*) AS clients
FROM clients
GROUP BY ALL
ORDER BY month, surface;

-- Every delisting from the registry, with its reason.
CREATE VIEW registry_removals AS
SELECT CAST(date AS TIMESTAMPTZ)::DATE AS day, agent_id, event, removal_kind, removal_summary,
       commit_subject, pr
FROM registry_events
WHERE listed_delta < 0
ORDER BY day;

-- Each distinct submitted product in the queue, with how often it was submitted.
CREATE VIEW queue_subjects AS
SELECT subject, any_value(kind) AS kind, bool_or(community_adapter) AS community_adapter,
       any_value(maker) AS maker, count(*) AS open_prs, min(created_at) AS first_submitted,
       max(age_days) AS oldest_age_days,
       bool_or(review_decision IS NOT NULL) AS any_review_decision
FROM queue
WHERE kind <> 'maintenance' AND subject IS NOT NULL
GROUP BY subject
ORDER BY first_submitted;

-- Products that appear in more than one catalog.
CREATE VIEW entities_across_catalogs AS
SELECT entity_id, list(DISTINCT source ORDER BY source) AS sources, count(DISTINCT source) AS catalogs,
       list(DISTINCT name) AS names, min(first_seen_at) AS first_seen_anywhere
FROM catalog_entries
GROUP BY entity_id
HAVING count(DISTINCT source) > 1
ORDER BY catalogs DESC, first_seen_anywhere;
