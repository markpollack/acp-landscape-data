"""What each GitHub repository is built with: its UI framework, app shell, UI kits and ACP SDK.

Collection reads each repository's file tree and its build manifests (package.json, Cargo.toml,
pubspec.yaml, pyproject.toml, go.mod, Gradle files) into raw/github-manifests.jsonl. Detection is
pure: dependency names in those manifests, matched against the tables below. It is a heuristic,
like the tag_* columns: a dependency declared is not proof of how the UI is built.

Usage:  acp-collect-stack [--date YYYY-MM-DD] [--root DIR]
Adds raw/github-manifests.jsonl to an existing snapshot; refuses if the file exists.
"""

import argparse
import csv
import datetime as dt
import json
import pathlib
import re
import sys
import tomllib

from . import gitio

DEFAULT_ROOT = pathlib.Path(__file__).resolve().parents[2]

MANIFESTS = {  # file name -> how many of the shallowest copies to fetch
    "package.json": 12, "Cargo.toml": 4, "pubspec.yaml": 2, "pyproject.toml": 2, "go.mod": 2,
    "build.gradle.kts": 3, "build.gradle": 3, "Package.swift": 1,
}
MARKERS = ("tauri.conf.json", "components.json", "manifest.json", "plugin.xml")  # paths only
SKIP = re.compile(r"(^|/)(node_modules|vendor|dist|build|\.git|fixtures?|examples?|test|tests|__tests__|e2e|docs?|website|site|www|landing|promo[^/]*|scripts|tools|storybook|store-assets|benchmarks?)/")
MAX_BYTES = 200_000

# UI frameworks, in the order a tie is broken.
FRAMEWORKS = [
    ("react", ("react", "react-dom", "preact")),
    ("vue", ("vue",)),
    ("svelte", ("svelte",)),
    ("solid", ("solid-js",)),
    ("angular", ("@angular/core",)),
    ("lit", ("lit",)),
    ("flutter", ("flutter",)),
    ("compose", ("compose",)),
    ("gpui", ("gpui",)),
    ("egui", ("egui", "eframe")),
    ("iced", ("iced",)),
    ("dioxus", ("dioxus",)),
    ("leptos", ("leptos",)),
    ("slint", ("slint",)),
    ("qt", ("pyside6", "pyqt6", "pyqt5", "qt")),
    ("gradio", ("gradio",)),
    ("streamlit", ("streamlit",)),
    ("swift", ()),
]
REACT_UI = ("react-dom", "preact", "react-native", "next", "expo", "@vitejs/plugin-react", "@react-three/fiber")
TERMINAL = ("ink", "blessed", "ratatui", "crossterm-tui", "bubbletea", "textual", "rich", "@opentui/core",
            "@opentui/react", "tui-rs", "prompt_toolkit", "@clack/prompts")
META = [("next", ("next",)), ("remix", ("@remix-run/react", "@react-router/dev")), ("nuxt", ("nuxt",)),
        ("sveltekit", ("@sveltejs/kit",)), ("astro", ("astro",)), ("expo", ("expo",)), ("vite", ("vite",))]
KITS = [
    ("tailwind", ("tailwindcss",)),
    ("radix", ("@radix-ui/",)),
    ("shadcn", ("components.json",)),
    ("mui", ("@mui/material",)),
    ("antd", ("antd",)),
    ("chakra", ("@chakra-ui/react",)),
    ("mantine", ("@mantine/core",)),
    ("headlessui", ("@headlessui/react",)),
    ("daisyui", ("daisyui",)),
    ("assistant-ui", ("@assistant-ui/",)),
    ("vercel-ai-sdk", ("ai", "@ai-sdk/")),
    ("copilotkit", ("@copilotkit/",)),
    ("markdown", ("react-markdown", "streamdown", "marked", "markdown-it", "remark", "micromark")),
    ("codemirror", ("codemirror", "@codemirror/")),
    ("monaco", ("monaco-editor", "@monaco-editor/")),
    ("xterm", ("@xterm/xterm", "xterm")),
]
ACP_SDKS = [
    ("typescript", ("@agentclientprotocol/sdk", "@zed-industries/agent-client-protocol")),
    ("rust", ("agent-client-protocol",)),
    ("python", ("agent-client-protocol", "acp-sdk")),
    ("kotlin", ("acp-kotlin", "com.agentclientprotocol")),
    ("java", ("acp-core", "com.agentclientprotocol")),
    ("go", ("acp-go-sdk", "github.com/coder/acp-go-sdk")),
]


# ------------------------------------------------------------------------------------ collect

def manifest_paths(tree_paths):
    """The manifest copies to fetch, shallowest first, and the marker paths present."""
    keep, markers = [], []
    for name, limit in MANIFESTS.items():
        found = sorted((p for p in tree_paths if p.rsplit("/", 1)[-1] == name and not SKIP.search("/" + p)),
                       key=lambda p: (p.count("/"), p))
        keep += found[:limit]
    for p in tree_paths:
        if p.rsplit("/", 1)[-1] in MARKERS and not SKIP.search("/" + p):
            markers.append(p)
    return keep, sorted(markers)


def collect_repo(repo):
    tree = gitio.gh_json("api", f"repos/{repo}/git/trees/HEAD?recursive=1")
    row = {"repo": repo, "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "found": tree is not None}
    if not tree:
        return row
    paths = [t["path"] for t in tree.get("tree", []) if t.get("type") == "blob"]
    wanted, markers = manifest_paths(paths)
    row.update({"truncated": bool(tree.get("truncated")), "markers": markers, "files": {}})
    for path in wanted:
        text = gitio.gh_text("api", "-H", "Accept: application/vnd.github.raw", f"repos/{repo}/contents/{path}")
        if text is not None and len(text) <= MAX_BYTES:
            row["files"][path] = text
    return row


def client_repos(raw, overrides_csv):
    """The GitHub repositories of the clients: every repository the clients page links, plus the
    classification's overrides. Agents' repositories are not read; their UI is their clients'."""
    from .clients_page import parse
    from .normalize import github_repo
    repos = {github_repo(u) for r in parse((raw / "clients-page" / "clients.mdx").read_text()) for u in r["links"]}
    if overrides_csv.exists():
        repos |= {r["github_repo"] for r in csv.DictReader(open(overrides_csv))}
    found = {r["repo"] for r in map(json.loads, open(raw / "github-repos.jsonl")) if r.get("found")}
    return sorted(repos & found)


def collect(raw, overrides_csv=DEFAULT_ROOT / "classification" / "repo_overrides.csv"):
    repos = client_repos(raw, overrides_csv)
    out_path = raw / "github-manifests.jsonl"
    if out_path.exists():
        sys.exit(f"{out_path} exists; raw files are write-once")
    tmp = out_path.with_suffix(".partial")
    with open(tmp, "w") as out:
        for i, repo in enumerate(repos, 1):
            out.write(json.dumps(collect_repo(repo)) + "\n")
            print(f"{i}/{len(repos)} {repo}", file=sys.stderr)
    tmp.rename(out_path)
    return {"repositories": len(repos)}


# ------------------------------------------------------------------------------------ detect

def dependencies(path, text):
    """Dependency names a manifest declares, lower-cased; and, for package.json, its engines."""
    name = path.rsplit("/", 1)[-1]
    deps, engines = set(), set()
    try:
        if name == "package.json":
            data = json.loads(text)
            for key in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
                deps.update((data.get(key) or {}).keys())
            engines.update((data.get("engines") or {}).keys())
        elif name in ("Cargo.toml", "pyproject.toml"):
            data = tomllib.loads(text)
            if name == "Cargo.toml":
                for key in ("dependencies", "dev-dependencies", "build-dependencies"):
                    deps.update((data.get(key) or {}).keys())
                deps.update((data.get("workspace", {}).get("dependencies") or {}).keys())
            else:
                for spec in data.get("project", {}).get("dependencies", []) or []:
                    deps.add(re.split(r"[\s<>=!~\[;]", spec, maxsplit=1)[0])
                deps.update((data.get("tool", {}).get("poetry", {}).get("dependencies") or {}).keys())
        elif name == "pubspec.yaml":
            deps.update(re.findall(r"^\s{2}([a-z_][a-z0-9_]*):", text, re.M))
            if re.search(r"^\s+flutter:", text, re.M):
                deps.add("flutter")
        elif name == "go.mod":
            deps.update(m.split("/")[-1] if "bubbletea" in m else m for m in re.findall(r"^\s*([\w.\-/]+)\s+v", text, re.M))
        elif name.startswith("build.gradle"):
            if re.search(r"compose", text, re.I):
                deps.add("compose")
            if re.search(r"org\.jetbrains\.intellij|intellijPlatform", text):
                deps.add("intellij-plugin")
            deps.update(re.findall(r"com\.agentclientprotocol[:\w.\-]*", text))
        elif name == "Package.swift":
            deps.add("swift-package")
    except (ValueError, tomllib.TOMLDecodeError, AttributeError, TypeError):
        pass
    return {d.lower() for d in deps}, engines


def _has(deps, names):
    return any(d == n or (n.endswith("/") and d.startswith(n)) for d in deps for n in names)


def detect(row, language=None):
    """The stack columns for one repository's raw manifests row; all None when nothing was read."""
    empty = {"stack_ui_framework": None, "stack_ui_frameworks": None, "stack_app_shell": None,
             "stack_meta_frameworks": None, "stack_ui_kits": None, "stack_acp_sdk": None}
    if not row or not row.get("found"):
        return empty
    files, markers = row.get("files", {}), row.get("markers", [])
    deps, engines, counts = set(), set(), {}
    terminal_react = False
    gradle_seen = set()
    for path, text in files.items():
        if SKIP.search("/" + path):     # rows collected before a SKIP entry was added
            continue
        d, e = dependencies(path, text)
        deps |= d
        engines |= e
        for fw, names in FRAMEWORKS:
            if _has(d, names):
                if fw == "react" and not _has(d, REACT_UI):
                    terminal_react = terminal_react or _has(d, ("ink", "@opentui/react"))
                    continue    # React without a renderer for a screen: Ink, OpenTUI, or a library
                if path.rsplit("/", 1)[-1].startswith("build.gradle") and fw in gradle_seen:
                    continue    # one Gradle project declares Compose in its root and app build files
                gradle_seen.add(fw) if path.rsplit("/", 1)[-1].startswith("build.gradle") else None
                counts[fw] = counts.get(fw, 0) + 1
    if language == "Swift" and "swift-package" in deps:
        counts["swift"] = counts.get("swift", 0) + 1
    order = [fw for fw, _ in FRAMEWORKS]
    found = sorted(counts, key=lambda fw: (-counts[fw], order.index(fw)))
    marker_names = {m.rsplit("/", 1)[-1] for m in markers}

    primary = found[0] if found else None
    web = ("react", "vue", "svelte", "solid", "angular", "lit")
    if "vscode" in engines:
        shell = "vscode_extension"
    elif "intellij-plugin" in deps:
        shell = "jetbrains_plugin"
    elif "obsidian" in deps:
        shell = "obsidian_plugin"
    elif primary in web or primary is None and (deps & {"electron", "tauri"} or "tauri.conf.json" in marker_names):
        if "electron" in deps:
            shell = "electron"
        elif "tauri.conf.json" in marker_names or _has(deps, ("@tauri-apps/",)) or "tauri" in deps:
            shell = "tauri"
        elif "react-native" in deps or "expo" in deps:
            shell = "react_native"
        elif _has(deps, ("wxt", "plasmo", "@types/chrome", "webextension-polyfill")):
            shell = "browser_extension"
        elif primary:
            shell = "web"
        else:
            shell = None
    elif primary == "compose":
        shell = "android_or_desktop_native"
    elif primary == "flutter":
        shell = "flutter"
    elif primary == "swift":
        shell = "native_apple"
    elif primary in ("gradio", "streamlit"):
        shell = "web"
    elif primary:
        shell = "native"
    elif terminal_react or _has(deps, TERMINAL):
        shell = "terminal"
    elif "swift-package" in deps:
        shell = "native_apple"
    else:
        shell = None

    meta = [m for m, names in META if _has(deps, names)]
    kits = sorted({k for k, names in KITS if _has(deps, names) or (k == "shadcn" and "components.json" in marker_names)})
    acp = sorted({lang for lang, names in ACP_SDKS if _has(deps, names)} & _acp_languages(files))
    return {
        "stack_ui_framework": found[0] if found else None,
        "stack_ui_frameworks": found or None,
        "stack_app_shell": shell,
        "stack_meta_frameworks": meta or None,
        "stack_ui_kits": kits or None,
        "stack_acp_sdk": acp or None,
    }


def _acp_languages(files):
    """Which SDK languages a repository's manifests could declare, so a Rust crate name is not read
    from a package.json and so on."""
    langs = set()
    for path in files:
        name = path.rsplit("/", 1)[-1]
        langs |= {"package.json": {"typescript"}, "Cargo.toml": {"rust"}, "pyproject.toml": {"python"},
                  "go.mod": {"go"}, "build.gradle.kts": {"kotlin", "java"},
                  "build.gradle": {"kotlin", "java"}}.get(name, set())
    return langs


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--date")
    p.add_argument("--root", type=pathlib.Path, default=DEFAULT_ROOT)
    args = p.parse_args()
    date = args.date or sorted(d.name for d in (args.root / "snapshots").iterdir() if d.is_dir())[-1]
    print(json.dumps(collect(args.root / "snapshots" / date / "raw"), indent=2))


if __name__ == "__main__":
    main()
