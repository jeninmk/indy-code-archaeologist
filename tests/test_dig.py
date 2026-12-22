#!/usr/bin/env python3
"""Synthetic-repo tests for dig.py. Run: python3 tests/test_dig.py"""
import json
import os
import subprocess
import sys
import tempfile

DIG = os.path.join(os.path.dirname(__file__), "..",
                   "skills", "indy", "scripts", "dig.py")


def sh(cwd, *args, env=None):
    e = {**os.environ, "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "t@t.t",
         "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "t@t.t",
         **(env or {})}
    subprocess.run(args, cwd=cwd, env=e, check=True, capture_output=True)


def dig(repo, *args):
    r = subprocess.run([sys.executable, DIG, "--repo", repo, "--no-cache",
                        *args], capture_output=True, text=True)
    return json.loads(r.stdout)


def main():
    with tempfile.TemporaryDirectory() as repo:
        sh(repo, "git", "init", "-q")
        with open(os.path.join(repo, "auth.py"), "w") as f:
            f.write("def login():\n    sleep(37)  # rate limit dodge\n")
        sh(repo, "git", "add", ".")
        sh(repo, "git", "commit", "-qm",
           "Add login with sleep(37) to dodge billing rate limit\n\n"
           "Fixes #479. The billing API allows 1 req/min.")
        with open(os.path.join(repo, "auth.py"), "a") as f:
            f.write("\ndef logout():\n    pass\n")
        sh(repo, "git", "add", ".")
        sh(repo, "git", "commit", "-qm", "chore: format auth.py")
        with open(os.path.join(repo, "billing.py"), "w") as f:
            f.write("def charge():\n    pass\n")
        sh(repo, "git", "add", ".")
        sh(repo, "git", "commit", "-qm",
           "Replace sleep hack with queue (PR #910)")

        why = dig(repo, "--why", "auth.py:2")
        assert why["main"]["issues"] == [479], why
        assert "billing API" in why["main"]["why"], why
        assert why["born"]["what"].startswith("Add login"), why

        s = dig(repo, "--why-string", "sleep(37)")
        assert s["found"] and s["introduced"]["issues"] == [479], s

        tl = dig(repo, "--timeline")
        whats = [d["what"] for d in tl["decisions"]]
        assert any("Replace sleep" in w for w in whats), whats
        assert not any(w.startswith("chore") for w in whats), whats

        err = dig(repo, "--why", "nope.py")
        assert "error" in err, err
    print("all dig tests passed")


if __name__ == "__main__":
    main()


def test_graph_and_render():
    import tempfile as tf
    with tf.TemporaryDirectory() as repo:
        os.makedirs(os.path.join(repo, "app"))
        with open(os.path.join(repo, "app", "db.py"), "w") as f:
            f.write("def connect():\n    pass\n")
        with open(os.path.join(repo, "app", "main.py"), "w") as f:
            f.write("from app.db import connect\nimport os\n")
        sh(repo, "git", "init", "-q")
        sh(repo, "git", "add", ".")
        sh(repo, "git", "commit", "-qm", "Add app with db layer")
        scripts = os.path.join(os.path.dirname(__file__), "..",
                               "skills", "indy", "scripts")
        r = subprocess.run([sys.executable,
                            os.path.join(scripts, "render.py"),
                            "--repo", repo], capture_output=True, text=True)
        out = json.loads(r.stdout)
        assert out["modules"] >= 1 and os.path.exists(
            os.path.join(repo, ".indy", "map.html")), out
        g = json.load(open(os.path.join(repo, ".indy", "graph.json")))
        assert any(n["id"] == "app" for n in g["nodes"]), g["nodes"]
    print("graph+render test passed")


if __name__ == "__main__":
    test_graph_and_render()


def test_eras_and_timeline_report():
    import tempfile as tf
    with tf.TemporaryDirectory() as repo:
        sh(repo, "git", "init", "-q")
        env = dict(os.environ, GIT_AUTHOR_NAME="T", GIT_AUTHOR_EMAIL="t@t",
                   GIT_COMMITTER_NAME="T", GIT_COMMITTER_EMAIL="t@t")
        def commit(day, msg, fname):
            with open(os.path.join(repo, fname), "w") as f:
                f.write(msg)
            subprocess.run(["git", "-C", repo, "add", "."],
                           check=True, capture_output=True)
            e = dict(env, GIT_AUTHOR_DATE=f"2026-01-{day:02d}T10:00:00",
                     GIT_COMMITTER_DATE=f"2026-01-{day:02d}T10:00:00")
            subprocess.run(["git", "-C", repo, "commit", "-qm", msg],
                           check=True, capture_output=True, env=e)
        for d in (1, 2, 3):
            commit(d, f"Add module {d}", f"mod{d}.py")
        for d in (20, 21, 22):
            commit(d, f"Redesign module {d}", f"new{d}.py")
        scripts = os.path.join(os.path.dirname(__file__), "..",
                               "skills", "indy", "scripts")
        r = subprocess.run([sys.executable,
                            os.path.join(scripts, "dig.py"),
                            "--repo", repo, "--timeline"],
                           capture_output=True, text=True)
        out = json.loads(r.stdout)
        assert out["report"] == ".indy/timeline.md", out
        assert os.path.exists(os.path.join(repo, ".indy", "timeline.md"))
        assert len(out["eras"]) >= 1 and "decisions" in out["eras"][0]
    print("eras+timeline test passed")


if __name__ == "__main__":
    test_eras_and_timeline_report()


def test_diff_hotspot_tour():
    import tempfile as tf
    with tf.TemporaryDirectory() as repo:
        os.makedirs(os.path.join(repo, "app"))
        with open(os.path.join(repo, "app", "main.py"), "w") as f:
            f.write("from app.db import connect\n")
        with open(os.path.join(repo, "app", "db.py"), "w") as f:
            f.write("def connect():\n    pass\n")
        sh(repo, "git", "init", "-q"); sh(repo, "git", "add", ".")
        sh(repo, "git", "commit", "-qm", "Add app entry and db layer")
        with open(os.path.join(repo, "app", "db.py"), "a") as f:
            f.write("# retry once\n")
        sh(repo, "git", "add", ".")
        sh(repo, "git", "commit", "-qm", "Fix db connect retry")
        scripts = os.path.join(os.path.dirname(__file__), "..",
                               "skills", "indy", "scripts")
        r = subprocess.run([sys.executable, os.path.join(scripts, "dig.py"),
                            "--repo", repo, "--diff", "HEAD~1"],
                           capture_output=True, text=True)
        out = json.loads(r.stdout)
        assert out["mode"] == "diff" and out["files_changed"] == 1, out
        assert out["files"][0]["file"] == "app/db.py", out
        r = subprocess.run([sys.executable,
                            os.path.join(scripts, "graph.py"),
                            "--repo", repo, "--tour"],
                           capture_output=True, text=True)
        out = json.loads(r.stdout)
        assert out["mode"] == "tour" and out["stops"], out
        assert os.path.exists(os.path.join(repo, ".indy", "tour.md"))
        g = json.load(open(os.path.join(repo, ".indy", "graph.json"))) \
            if os.path.exists(os.path.join(repo, ".indy", "graph.json")) \
            else None
    print("diff+hotspot+tour test passed")


if __name__ == "__main__":
    test_diff_hotspot_tour()


def test_since_and_health():
    import tempfile as tf
    with tf.TemporaryDirectory() as repo:
        os.makedirs(os.path.join(repo, "app"))
        for name, body in [("main.py", "from app.db import connect\n"),
                           ("db.py", "from app.main import run\n")]:
            with open(os.path.join(repo, "app", name), "w") as f:
                f.write(body)
        sh(repo, "git", "init", "-q"); sh(repo, "git", "add", ".")
        sh(repo, "git", "commit", "-qm", "Add app with db layer")
        scripts = os.path.join(os.path.dirname(__file__), "..",
                               "skills", "indy", "scripts")
        r = subprocess.run([sys.executable, os.path.join(scripts, "dig.py"),
                            "--repo", repo, "--since", "2000-01-01"],
                           capture_output=True, text=True)
        out = json.loads(r.stdout)
        assert out["mode"] == "since" and out["commits"] == 1, out
        assert os.path.exists(os.path.join(repo, ".indy", "since.md"))
        r = subprocess.run([sys.executable,
                            os.path.join(scripts, "graph.py"),
                            "--repo", repo, "--health"],
                           capture_output=True, text=True)
        out = json.loads(r.stdout)
        assert out["mode"] == "health" and "orphans" in out, out
    print("since+health test passed")


if __name__ == "__main__":
    test_since_and_health()


def test_adr_compare_confidence():
    import tempfile as tf
    with tf.TemporaryDirectory() as repo:
        os.makedirs(os.path.join(repo, "app"))
        with open(os.path.join(repo, "app", "main.py"), "w") as f:
            f.write("from app.db import connect\n")
        with open(os.path.join(repo, "app", "db.py"), "w") as f:
            f.write("def connect():\n    pass\n")
        sh(repo, "git", "init", "-q"); sh(repo, "git", "add", ".")
        sh(repo, "git", "commit", "-qm", "Add app with db layer",
           "-m", "Needed a persistence boundary before collectors land.")
        scripts = os.path.join(os.path.dirname(__file__), "..",
                               "skills", "indy", "scripts")
        r = subprocess.run([sys.executable, os.path.join(scripts, "dig.py"),
                            "--repo", repo, "--adr", "3"],
                           capture_output=True, text=True)
        out = json.loads(r.stdout)
        assert out["mode"] == "adr" and out["written"], out
        r = subprocess.run([sys.executable,
                            os.path.join(scripts, "graph.py"),
                            "--repo", repo, "--compare", "HEAD"],
                           capture_output=True, text=True)
        out = json.loads(r.stdout)
        assert out["mode"] == "compare" and not out["modules_born"], out
    print("adr+compare+confidence test passed")


if __name__ == "__main__":
    test_adr_compare_confidence()


def test_fixtures_and_schema():
    import tempfile as tf
    fixtures = os.path.join(os.path.dirname(__file__), "fixtures")
    scripts = os.path.join(os.path.dirname(__file__), "..",
                           "skills", "indy", "scripts")
    for lang in ("ts", "java", "go", "rust"):
        with tf.TemporaryDirectory() as repo:
            subprocess.run(["cp", "-r", os.path.join(fixtures, lang) + "/.",
                            repo], check=True)
            sh(repo, "git", "init", "-q"); sh(repo, "git", "add", ".")
            sh(repo, "git", "commit", "-qm", f"Add {lang} fixture")
            r = subprocess.run([sys.executable,
                                os.path.join(scripts, "graph.py"),
                                "--repo", repo],
                               capture_output=True, text=True)
            out = json.loads(r.stdout)
            assert "error" not in out, (lang, out)
            graph = json.load(open(os.path.join(repo, ".indy",
                                                "graph.json")))
            assert graph["schema"] == 1 and graph["edges"], (lang, graph)
            assert all(e["confidence"] in ("exact", "alias", "inferred")
                       for e in graph["edges"]), lang
    print("fixtures+schema test passed")


if __name__ == "__main__":
    test_fixtures_and_schema()
