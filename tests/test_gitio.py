"""git behavior the collectors rely on, checked against a real local repository."""

import subprocess

from acp_landscape.gitio import file_versions, show


def git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True,
                   env={"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
                        "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z",
                        "PATH": "/usr/bin:/bin"})


def test_file_versions_follow_a_rename_and_come_oldest_first(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / "old").mkdir()
    (tmp_path / "old" / "clients.mdx").write_text("- [A](https://a.dev)\n" * 20)
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "v1")
    (tmp_path / "old" / "clients.mdx").write_text("- [A](https://a.dev)\n" * 20 + "- [B](https://b.dev)\n")
    git(tmp_path, "commit", "-q", "-am", "v2")
    (tmp_path / "new").mkdir()
    git(tmp_path, "mv", "old/clients.mdx", "new/clients.mdx")
    git(tmp_path, "commit", "-q", "-m", "move")
    (tmp_path / "new" / "clients.mdx").write_text((tmp_path / "new" / "clients.mdx").read_text() + "- [C](https://c.dev)\n")
    git(tmp_path, "commit", "-q", "-am", "v4")

    versions = file_versions(tmp_path, "new/clients.mdx")
    assert [p for _, _, p in versions] == ["old/clients.mdx", "old/clients.mdx", "new/clients.mdx", "new/clients.mdx"]
    first_commit = versions[0][0]
    assert "B" not in show(tmp_path, first_commit, "old/clients.mdx")
    assert show(tmp_path, first_commit, "new/clients.mdx") is None
