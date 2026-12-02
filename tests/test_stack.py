import json

from acp_landscape import stack


def row(files, markers=()):
    return {"repo": "o/r", "found": True, "files": files, "markers": list(markers)}


def pkg(**deps):
    return json.dumps({"dependencies": deps})


def test_a_react_electron_app_with_its_kits_and_the_typescript_acp_sdk():
    s = stack.detect(row({"package.json": pkg(react="19", electron="38", tailwindcss="4", **{"react-dom": "19"},
                                              **{"@radix-ui/react-dialog": "1", "@agentclientprotocol/sdk": "0.5"})},
                         markers=["components.json"]))
    assert s["stack_ui_framework"] == "react"
    assert s["stack_app_shell"] == "electron"
    assert s["stack_ui_kits"] == ["radix", "shadcn", "tailwind"]
    assert s["stack_acp_sdk"] == ["typescript"]


def test_a_tauri_app_is_found_from_its_config_and_its_frontend_framework_from_the_monorepo():
    s = stack.detect(row({"package.json": pkg(), "apps/desktop/package.json": pkg(svelte="5", **{"@sveltejs/kit": "2"}),
                          "apps/desktop/src-tauri/Cargo.toml": '[dependencies]\ntauri = "2"\nagent-client-protocol = "0.4"\n'},
                         markers=["apps/desktop/src-tauri/tauri.conf.json"]))
    assert (s["stack_ui_framework"], s["stack_app_shell"], s["stack_meta_frameworks"]) == ("svelte", "tauri", ["sveltekit"])
    assert s["stack_acp_sdk"] == ["rust"]


def test_a_vscode_extension_and_a_react_terminal_app_are_shells_not_web_apps():
    ext = stack.detect(row({"package.json": json.dumps({"engines": {"vscode": "^1.90"}, "dependencies": {"react": "19", "react-dom": "19"}})}))
    assert (ext["stack_ui_framework"], ext["stack_app_shell"]) == ("react", "vscode_extension")
    tui = stack.detect(row({"package.json": pkg(ink="6", react="19")}))
    assert (tui["stack_ui_framework"], tui["stack_app_shell"]) == (None, "terminal")


def test_a_rust_native_ui_and_a_go_terminal_ui():
    assert stack.detect(row({"Cargo.toml": '[dependencies]\ngpui = { git = "x" }\n'}))["stack_ui_framework"] == "gpui"
    go = stack.detect(row({"go.mod": "module x\n\nrequire (\n\tgithub.com/charmbracelet/bubbletea v1.3.0\n)\n"}))
    assert (go["stack_ui_framework"], go["stack_app_shell"]) == (None, "terminal")


def test_the_most_declared_framework_wins_and_all_are_kept():
    rd = {"react-dom": "19"}
    s = stack.detect(row({"a/package.json": pkg(react="19", **rd), "b/package.json": pkg(react="19", **rd),
                          "c/package.json": pkg(vue="3")}))
    assert s["stack_ui_framework"] == "react"
    assert s["stack_ui_frameworks"] == ["react", "vue"]


def test_nothing_read_is_null_not_a_guess():
    assert set(stack.detect(None).values()) == {None}
    assert set(stack.detect({"repo": "o/r", "found": False}).values()) == {None}
    assert set(stack.detect(row({"package.json": "not json"})).values()) == {None}


def test_manifest_paths_skip_vendored_and_example_copies_and_keep_the_shallowest():
    keep, markers = stack.manifest_paths(["package.json", "node_modules/x/package.json", "examples/a/package.json",
                                          "apps/web/package.json", "src-tauri/tauri.conf.json"])
    assert keep == ["package.json", "apps/web/package.json"]
    assert markers == ["src-tauri/tauri.conf.json"]


def test_a_website_or_tooling_package_does_not_make_a_native_app_a_react_app():
    s = stack.detect(row({"website/package.json": pkg(react="19", **{"react-dom": "19"}),
                          "tools/promo/package.json": pkg(react="19", **{"react-dom": "19"}),
                          "app/build.gradle.kts": 'plugins { alias(libs.plugins.kotlin.compose) }\nandroid { buildFeatures { compose = true } }'}))
    assert (s["stack_ui_framework"], s["stack_app_shell"]) == ("compose", "android_or_desktop_native")


def test_a_swift_app_reads_as_native_apple():
    s = stack.detect(row({"Core/Package.swift": "// swift-tools-version:5.9"}), language="Swift")
    assert (s["stack_ui_framework"], s["stack_app_shell"]) == ("swift", "native_apple")
