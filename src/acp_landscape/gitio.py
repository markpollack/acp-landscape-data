"""Small wrappers over git and the gh CLI. Everything else in the package is pure."""

import json
import subprocess
import time


def run(*cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True).stdout


def clone(url, dest, sparse=None):
    """Clone with full history but blobs fetched on demand; optionally sparse."""
    args = ["git", "clone", "-q", "--filter=blob:none"]
    if sparse:
        args.append("--sparse")
    run(*args, url, str(dest))
    if sparse:
        run("git", "sparse-checkout", "set", *sparse, cwd=dest)


def head(repo):
    commit, date = run("git", "log", "-1", "--format=%H %cI", cwd=repo).split()
    return {"commit": commit, "committed_at": date}


def file_versions(repo, path):
    """[(commit, date, path_at_that_commit)] for every commit that changed `path`, oldest
    first, following renames."""
    # Not --reverse: git applies it before --follow and loses the file at its last rename.
    out = run("git", "log", "--follow", "--name-only", "--format=@@%H %cI", "--", path, cwd=repo)
    versions, commit, date = [], None, None
    for line in out.splitlines():
        if line.startswith("@@"):
            commit, date = line[2:].split()
        elif line.strip():
            versions.append((commit, date, line.strip()))
    return versions[::-1]


def show(repo, commit, path):
    """The file's text at a commit, or None if it does not exist there."""
    try:
        return run("git", "show", f"{commit}:{path}", cwd=repo)
    except subprocess.CalledProcessError:
        return None


def commit_message(repo, commit):
    subject, _, body = run("git", "log", "-1", "--format=%s%n%b", commit, cwd=repo).partition("\n")
    return subject.strip(), body.strip()


def gh_json(*args, attempts=4):
    """JSON from the gh CLI; None on 404; retries transient errors such as HTTP 502."""
    for i in range(attempts):
        try:
            return json.loads(run("gh", *args))
        except subprocess.CalledProcessError as e:
            if "Not Found" in e.stderr or "HTTP 404" in e.stderr:
                return None
            if i == attempts - 1:
                raise
            time.sleep(5 * (i + 1))


def gh_text(*args, attempts=4):
    """Text from the gh CLI; None on 404; retries transient errors such as HTTP 502."""
    for i in range(attempts):
        try:
            return run("gh", *args)
        except subprocess.CalledProcessError as e:
            if "Not Found" in e.stderr or "HTTP 404" in e.stderr:
                return None
            if i == attempts - 1:
                raise
            time.sleep(5 * (i + 1))
