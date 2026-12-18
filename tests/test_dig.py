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
