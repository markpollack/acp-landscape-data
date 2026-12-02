"""Identity: turn the many ways a catalog names a product into comparable keys.

Catalogs disagree on names ("Claude Agent", "claude-acp", "Claude Code"), so entries are matched
on stronger keys first: a GitHub repository, then a package name, then a web address. A name
slug is kept for display and as a last resort, never for matching across catalogs.
"""

import re
from urllib.parse import urlsplit

GITHUB = re.compile(r"^(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)", re.I)


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


def github_repo(url):
    """'owner/name' in lower case for any github.com URL, or None.

    >>> github_repo("https://github.com/JetBrains/koog/tree/develop/examples")
    'jetbrains/koog'
    """
    m = GITHUB.match((url or "").strip())
    if not m:
        return None
    owner, name = m.group(1), m.group(2)
    name = re.sub(r"\.git$", "", name)
    return f"{owner}/{name}".lower()


def normalize_url(url):
    """A comparable form of a web address: no scheme, no www, no trailing slash or fragment.

    Query strings are kept, because marketplace items are named by them
    (marketplace.visualstudio.com/items?itemName=...).
    """
    if not url:
        return None
    url = url.strip()
    repo = github_repo(url)
    if repo:
        return f"github.com/{repo}"
    parts = urlsplit(url if "://" in url else f"https://{url}")
    host = parts.netloc.lower().removeprefix("www.")
    path = parts.path.rstrip("/")
    query = f"?{parts.query}" if parts.query else ""
    return f"{host}{path}{query}" or None


def npm_package(spec):
    """'@scope/name' or 'name' from an npm spec such as '@scope/name@1.2.3', or None."""
    if not spec:
        return None
    spec = spec.strip()
    if spec.startswith("@"):
        scope, _, rest = spec[1:].partition("/")
        name = rest.split("@", 1)[0]
        return f"@{scope}/{name}".lower() if name else None
    return spec.split("@", 1)[0].lower() or None


# Hosts shared by many unrelated products: a site key on them would join strangers.
SHARED_HOSTS = {"github.com", "gitlab.com", "npmjs.com", "pypi.org", "crates.io", "huggingface.co",
                "marketplace.visualstudio.com", "open-vsx.org", "plugins.jetbrains.com", "docs.google.com",
                "medium.com", "youtube.com", "x.com", "twitter.com", "play.google.com", "apps.apple.com"}
SHARED_SUFFIXES = ("github.io", "vercel.app", "netlify.app", "pages.dev", "readthedocs.io", "gitbook.io")


def site_key(url):
    """The site a web address belongs to, for proposing matches: the last two labels of the host
    (three under shared suffixes such as github.io), or None for shared hosts and GitHub URLs.

    >>> site_key("https://docs.augmentcode.com/cli/acp")
    'augmentcode.com'
    """
    if not url or github_repo(url):
        return None
    host = urlsplit(url if "://" in url else f"https://{url}").netloc.lower().removeprefix("www.").split(":")[0]
    labels = host.split(".")
    if len(labels) < 2:
        return None
    suffix = ".".join(labels[-2:])
    if suffix in SHARED_SUFFIXES:
        return ".".join(labels[-3:]) if len(labels) >= 3 else None
    if host in SHARED_HOSTS or suffix in SHARED_HOSTS:
        return None
    return suffix


def identity_keys(repository=None, urls=(), packages=()):
    """Every key an entry can be matched on, strongest first, each prefixed with its kind."""
    keys = []
    for u in [repository, *urls]:
        r = github_repo(u)
        if r and f"repo:{r}" not in keys:
            keys.append(f"repo:{r}")
    for p in packages:
        n = npm_package(p)
        if n and f"pkg:{n}" not in keys:
            keys.append(f"pkg:{n}")
    for u in urls:
        if u and not github_repo(u):
            n = normalize_url(u)
            if n and f"url:{n}" not in keys:
                keys.append(f"url:{n}")
    return keys


def group_entities(entries):
    """Union entries that share any identity key; return {entry_ref: entity_id}.

    `entries` is an iterable of (entry_ref, keys). The entity id is the smallest key in the
    group, so it is stable across runs as long as the keys are.
    """
    parent = {}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    refs = []
    for ref, keys in entries:
        node = ("ref", ref)
        parent.setdefault(node, node)
        refs.append(node)
        for k in keys:
            kn = ("key", k)
            parent.setdefault(kn, kn)
            union(node, kn)
    groups = {}
    for node in refs:
        groups.setdefault(find(node), []).append(node)
    out = {}
    for members in groups.values():
        keys = sorted(k for (kind, k), root in ((n, find(n)) for n in parent)
                      if kind == "key" and root == find(members[0]))
        entity = keys[0] if keys else f"ref:{members[0][1]}"
        for _, ref in members:
            out[ref] = entity
    return out
