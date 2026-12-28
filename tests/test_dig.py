#!/usr/bin/env python3
"""Synthetic-repo tests for the indy skill scripts.

Runs standalone (python3 tests/test_dig.py) or under pytest.
Each test builds a tiny git repo with known history in a temp dir.
"""
import json
import os
import subprocess
import sys
import tempfile

SCRIPTS = os.path.join(os.path.dirname(__file__), "..",
                       "skills", "indy", "scripts")
DIG = os.path.join(SCRIPTS, "dig.py")
FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def sh(cwd, *args, env=None):
    e = {**os.environ, "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "t@t.t",
         "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "t@t.t",
         **(env or {})}
    subprocess.run(args, cwd=cwd, env=e, check=True, capture_output=True)


def init(repo):
    r = subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo,
                       capture_output=True)
    if r.returncode != 0:  # git < 2.28 has no -b
        sh(repo, "git", "init", "-q")
        sh(repo, "git", "symbolic-ref", "HEAD", "refs/heads/main")


def commit_file(repo, path, content, msg, env=None):
    full = os.path.join(repo, path)
    os.makedirs(os.path.dirname(full), exist_ok=True) \
        if os.path.dirname(path) else None
    with open(full, "w") as f:
        f.write(content)
    sh(repo, "git", "add", ".")
    sh(repo, "git", "commit", "-qm", msg, env=env)


def run(script, repo, *args, cache=True):
    extra = [] if cache else ["--no-cache"]
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, script),
                        "--repo", repo, *extra, *args],
                       capture_output=True, text=True)
    assert r.returncode == 0, (script, r.stderr)
    return json.loads(r.stdout)


def dig(repo, *args, **kw):
    return run("dig.py", repo, *args, **kw)


def test_why_and_why_string():
    with tempfile.TemporaryDirectory() as repo:
        init(repo)
        commit_file(repo, "auth.py",
                    "def login():\n    sleep(37)  # rate limit dodge\n",
                    "Add login with sleep(37) to dodge billing rate limit\n\n"
                    "Fixes #479. The billing API allows 1 req/min.")
        with open(os.path.join(repo, "auth.py"), "a") as f:
            f.write("\ndef logout():\n    pass\n")
        sh(repo, "git", "add", ".")
        sh(repo, "git", "commit", "-qm", "chore: format auth.py")
        commit_file(repo, "billing.py", "def charge():\n    pass\n",
                    "Replace sleep hack with queue (PR #910)")

        why = dig(repo, "--why", "auth.py:2", cache=False)
        assert why["main"]["issues"] == [479], why
        assert "billing API" in why["main"]["why"], why
        assert why["born"]["what"].startswith("Add login"), why

        s = dig(repo, "--why-string", "sleep(37)", cache=False)
        assert s["found"] and s["introduced"]["issues"] == [479], s

        tl = dig(repo, "--timeline", cache=False)
        whats = [d["what"] for d in tl["decisions"]]
        assert any("Replace sleep" in w for w in whats), whats
        assert not any(w.startswith("chore") for w in whats), whats

        err = dig(repo, "--why", "nope.py", cache=False)
        assert "error" in err, err


def test_graph_and_render():
    with tempfile.TemporaryDirectory() as repo:
        init(repo)
        commit_file(repo, "app/db.py", "def connect():\n    pass\n",
                    "Add app with db layer")
        commit_file(repo, "app/main.py", "from app.db import connect\n"
                    "import os\n", "Add app entry point")
        out = run("render.py", repo)
        assert out["modules"] >= 1 and os.path.exists(
            os.path.join(repo, ".indy", "map.html")), out
        g = json.load(open(os.path.join(repo, ".indy", "graph.json")))
        assert any(n["id"] == "app" for n in g["nodes"]), g["nodes"]
        # Building a map must not write the timeline report as a side effect.
        assert not os.path.exists(os.path.join(repo, ".indy", "timeline.md"))


def test_eras_and_timeline_report():
    with tempfile.TemporaryDirectory() as repo:
        init(repo)
        for d in (1, 2, 3):
            commit_file(repo, f"mod{d}.py", f"# mod {d}\n", f"Add module {d}",
                        env={"GIT_AUTHOR_DATE": f"2026-01-{d:02d}T10:00:00",
                             "GIT_COMMITTER_DATE": f"2026-01-{d:02d}T10:00:00"})
        for d in (20, 21, 22):
            commit_file(repo, f"new{d}.py", f"# new {d}\n",
                        f"Redesign module {d}",
                        env={"GIT_AUTHOR_DATE": f"2026-01-{d:02d}T10:00:00",
                             "GIT_COMMITTER_DATE": f"2026-01-{d:02d}T10:00:00"})
        out = dig(repo, "--timeline", cache=False)
        assert out["report"] == ".indy/timeline.md", out
        assert os.path.exists(os.path.join(repo, ".indy", "timeline.md"))
        assert len(out["eras"]) >= 1 and "decisions" in out["eras"][0]


def test_diff_hotspot_tour():
    with tempfile.TemporaryDirectory() as repo:
        init(repo)
        commit_file(repo, "app/main.py", "from app.db import connect\n",
                    "Add app entry and db layer")
        commit_file(repo, "app/db.py", "def connect():\n    pass\n",
                    "Add db layer")
        with open(os.path.join(repo, "app", "db.py"), "a") as f:
            f.write("# retry once\n")
        sh(repo, "git", "add", ".")
        sh(repo, "git", "commit", "-qm", "Fix db connect retry")
        out = dig(repo, "--diff", "HEAD~1", cache=False)
        assert out["mode"] == "diff" and out["files_changed"] == 1, out
        assert out["files"][0]["file"] == "app/db.py", out
        out = run("graph.py", repo, "--tour")
        assert out["mode"] == "tour" and out["stops"], out
        tour_md = open(os.path.join(repo, ".indy", "tour.md")).read()
        assert "hotspot" in tour_md and "How to read a stop" in tour_md


def test_diff_default_base_on_feature_branch():
    with tempfile.TemporaryDirectory() as repo:
        init(repo)
        commit_file(repo, "app/db.py", "def connect():\n    pass\n",
                    "Add db layer")
        sh(repo, "git", "checkout", "-qb", "feature/login")
        commit_file(repo, "app/login.py", "def login():\n    pass\n",
                    "Add login endpoint")
        commit_file(repo, "app/login_test.py", "def test_login():\n    pass\n",
                    "Add login test")
        # No base given: should review the whole branch (fork point from
        # main), not just the last commit.
        out = dig(repo, "--diff", cache=False)
        assert out["mode"] == "diff", out
        assert out["files_changed"] == 2, out


def test_incremental_cache_survives_rebase():
    with tempfile.TemporaryDirectory() as repo:
        init(repo)
        commit_file(repo, "a.py", "x = 1\n", "Add a")
        first = dig(repo)  # writes .indy/cache.json at HEAD
        assert first["commits"] == 1, first
        # Amend the cached commit itself; the cached head is no longer
        # an ancestor of HEAD, so the cache must not be trusted.
        sh(repo, "git", "commit", "-q", "--amend", "-m", "Add a, revised")
        second = dig(repo)  # must fall back to a full dig, not trust cache
        assert "error" not in second, second
        assert second["commits"] == 1, second
        # And a normal new commit still digs incrementally without error.
        commit_file(repo, "c.py", "z = 3\n", "Add c")
        third = dig(repo)
        assert third["commits"] == 2, third


def test_maven_layout_modules():
    with tempfile.TemporaryDirectory() as repo:
        init(repo)
        commit_file(repo,
                    "auth-service/src/main/java/com/x/Auth.java",
                    "package com.x;\npublic class Auth {}\n",
                    "Add auth service")
        commit_file(repo,
                    "task-service/src/main/java/com/y/Task.java",
                    "package com.y;\nimport com.x.Auth;\npublic class Task {}\n",
                    "Add task service")
        out = run("graph.py", repo)
        ids = [m["id"] for m in out["modules"]]
        assert "auth-service" in ids and "task-service" in ids, ids
        assert not any("src/main" in i for i in ids), ids
        g = json.load(open(os.path.join(repo, ".indy", "graph.json")))
        assert any(e["from"] == "task-service" and e["to"] == "auth-service"
                   for e in g["edges"]), g["edges"]


def test_since_and_health():
    with tempfile.TemporaryDirectory() as repo:
        init(repo)
        commit_file(repo, "app/main.py", "from app.db import connect\n",
                    "Add app with db layer")
        commit_file(repo, "app/db.py", "from app.main import run\n",
                    "Add db back edge")
        out = dig(repo, "--since", "2000-01-01", cache=False)
        assert out["mode"] == "since" and out["commits"] == 2, out
        assert os.path.exists(os.path.join(repo, ".indy", "since.md"))
        out = run("graph.py", repo, "--health")
        assert out["mode"] == "health" and "orphans" in out, out


def test_adr_compare_confidence():
    with tempfile.TemporaryDirectory() as repo:
        init(repo)
        commit_file(repo, "app/main.py", "from app.db import connect\n",
                    "Add app entry")
        commit_file(repo, "app/db.py", "def connect():\n    pass\n",
                    "Add db layer\n\n"
                    "Needed a persistence boundary before collectors land.")
        out = dig(repo, "--adr", "3", cache=False)
        assert out["mode"] == "adr" and out["written"], out
        out = run("graph.py", repo, "--compare", "HEAD")
        assert out["mode"] == "compare" and not out["modules_born"], out


def test_fixtures_and_schema():
    for lang in ("ts", "java", "go", "rust"):
        with tempfile.TemporaryDirectory() as repo:
            subprocess.run(["cp", "-r", os.path.join(FIXTURES, lang) + "/.",
                            repo], check=True)
            init(repo)
            sh(repo, "git", "add", ".")
            sh(repo, "git", "commit", "-qm", f"Add {lang} fixture")
            out = run("graph.py", repo)
            assert "error" not in out, (lang, out)
            graph = json.load(open(os.path.join(repo, ".indy",
                                                "graph.json")))
            assert graph["schema"] == 1 and graph["edges"], (lang, graph)
            assert all(e["confidence"] in ("exact", "alias", "inferred")
                       for e in graph["edges"]), lang


def test_depth_and_diff_excludes_indy():
    # Depth must not collapse to mega-modules when a deeper split is
    # closer to a readable count, and --diff must ignore .indy/ output.
    with tempfile.TemporaryDirectory() as repo:
        for top in ("backend", "frontend"):
            for sub in ("app", "lib", "routes", "tests"):
                for pkg in ("core", "util"):
                    d = os.path.join(repo, top, sub, pkg)
                    os.makedirs(d)
                    with open(os.path.join(d, "mod.py"), "w") as f:
                        f.write("x = 1\n")
        init(repo)
        sh(repo, "git", "add", ".")
        sh(repo, "git", "commit", "-qm", "Add backend and frontend modules")
        run("graph.py", repo)
        graph = json.load(open(os.path.join(repo, ".indy", "graph.json")))
        assert graph["depth"] == 3, graph["depth"]
        assert len(graph["nodes"]) >= 8, [n["id"] for n in graph["nodes"]]
        out = run("dig.py", repo, "--diff", "HEAD")
        assert not any(f["file"].startswith(".indy/")
                       for f in out["files"]), out["files"]


ALL_TESTS = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]

if __name__ == "__main__":
    for t in ALL_TESTS:
        t()
        print(f"pass: {t.__name__}")
    print(f"all {len(ALL_TESTS)} tests passed")
