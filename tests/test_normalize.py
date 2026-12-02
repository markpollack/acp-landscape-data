from acp_landscape.normalize import (github_repo, group_entities, identity_keys, normalize_url,
                                     npm_package, slug)


def test_github_repo_normalizes_case_suffix_and_subpaths():
    assert github_repo("https://github.com/JetBrains/koog/tree/develop/examples/notebooks/acp") == "jetbrains/koog"
    assert github_repo("https://github.com/Open-ACP/OpenACP.git") == "open-acp/openacp"
    assert github_repo("github.com/a/b") == "a/b"
    assert github_repo("https://www.github.com/a/b/") == "a/b"


def test_github_repo_rejects_other_hosts_and_bare_owners():
    assert github_repo("https://gitlab.com/a/b") is None
    assert github_repo("https://github.com/only-owner") is None
    assert github_repo(None) is None


def test_normalize_url_drops_scheme_www_and_trailing_slash_but_keeps_query():
    assert normalize_url("https://www.Zed.dev/docs/ai/") == "zed.dev/docs/ai"
    assert normalize_url("https://marketplace.visualstudio.com/items?itemName=x.y") == \
        "marketplace.visualstudio.com/items?itemName=x.y"
    assert normalize_url("https://github.com/Foo/Bar#readme") == "github.com/foo/bar"
    assert normalize_url("") is None


def test_npm_package_strips_versions_and_keeps_scopes():
    assert npm_package("@agentclientprotocol/claude-agent-acp@0.109.0") == "@agentclientprotocol/claude-agent-acp"
    assert npm_package("acp-connector@1.2.3") == "acp-connector"
    assert npm_package("plain") == "plain"
    assert npm_package(None) is None


def test_identity_keys_are_ordered_strongest_first_and_deduplicated():
    keys = identity_keys("https://github.com/o/r", urls=["https://o.dev", "https://github.com/O/R"],
                         packages=["@s/p@1.0"])
    assert keys == ["repo:o/r", "pkg:@s/p", "url:o.dev"]


def test_group_entities_joins_entries_that_share_any_key_transitively():
    groups = group_entities([
        ("registry|a", ["repo:o/a", "pkg:a"]),
        ("page|x", ["url:a.dev"]),
        ("page|y", ["repo:o/a"]),
        ("other|z", ["pkg:a", "url:a.dev"]),
        ("page|lonely", ["repo:o/lonely"]),
    ])
    assert groups["registry|a"] == groups["page|x"] == groups["page|y"] == groups["other|z"]
    assert groups["page|lonely"] != groups["registry|a"]
    assert groups["page|lonely"] == "repo:o/lonely"


def test_group_entities_id_is_stable_regardless_of_input_order():
    a = group_entities([("1", ["repo:b"]), ("2", ["repo:b", "url:a"])])
    b = group_entities([("2", ["repo:b", "url:a"]), ("1", ["repo:b"])])
    assert a == b == {"1": "repo:b", "2": "repo:b"}


def test_slug():
    assert slug("Visual Studio Code") == "visual-studio-code"
    assert slug(None) == ""


def test_site_key_groups_subdomains_and_skips_shared_hosts():
    from acp_landscape.normalize import site_key
    assert site_key("https://docs.augmentcode.com/cli/acp") == "augmentcode.com"
    assert site_key("https://www.augmentcode.com") == "augmentcode.com"
    assert site_key("https://phil65.github.io/agentpool/") == "phil65.github.io"
    assert site_key("https://github.com/a/b") is None
    assert site_key("https://marketplace.visualstudio.com/items?itemName=x") is None
    assert site_key(None) is None
