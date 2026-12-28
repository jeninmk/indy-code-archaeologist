#!/usr/bin/env python3
"""Indy dig: mine git history for why code exists and how a repo evolved.

Read-only on the target repo (writes only its own .indy/ cache, unless
--no-cache). Python 3 standard library only. Prints one compact JSON
summary to stdout; full evidence goes to the cache file so an agent
never has to read raw history.

Usage:
  dig.py [--repo PATH] --why FILE[:LINE[-LINE]]
  dig.py [--repo PATH] --why-string "literal text"
  dig.py [--repo PATH] --timeline [--max 25]
  dig.py [--repo PATH] --module PATH
  dig.py [--repo PATH] --diff [BASE_REF]   (default: fork point from the
                         default branch on a feature branch, else HEAD~1)
Add --deep to raise caps. Errors are JSON too, never tracebacks.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict

SCHEMA = 1
PR_RE = re.compile(r"(?:Merge pull request #(\d+)|\(#(\d+)\)|PR #(\d+))", re.I)
MR_RE = re.compile(r"(?:merge request[^!\n]*!(\d+)|\(!(\d+)\)|MR !(\d+))", re.I)
ISSUE_RE = re.compile(r"(?:close[sd]?|fixe[sd]?|resolve[sd]?)\s+#(\d+)", re.I)
REF_RE = re.compile(r"#(\d+)")
REVERT_RE = re.compile(r'^Revert "(.+)"', re.I)
NOISE_RE = re.compile(
    r"^(chore|style|format|lint|prettier|eslint|bump|deps?|version|release|"
    r"rename|move|typo|docs?|ci|build)(\(.+\))?:", re.I)
DECISION_RE = re.compile(
    r"\b(add|introduce|replace|migrate|rewrite|remove|drop|switch|adopt|"
    r"redesign|refactor|fix|revert|implement|launch|ship)\b", re.I)
SEP = "\x1f"  # unit separator between git log fields
REC = "\x1e"  # record separator between commits


def git(repo, *args, check=False):
    r = subprocess.run(["git", "-C", repo, *args],
                       capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "git failed")
    return r.stdout if r.returncode == 0 else ""


def fail(msg):
    print(json.dumps({"error": msg}))
    sys.exit(0)


def parse_commits(raw):
    commits = []
    for rec in raw.split(REC):
        rec = rec.strip("\n")
        if not rec.strip():
            continue
        parts = rec.split(SEP)
        if len(parts) < 6:
            continue
        sha, date, author, subject, body, parents = parts[:6]
        files = []
        if len(parts) > 6:
            for line in parts[6].splitlines():
                m = re.match(r"(\d+|-)\t(\d+|-)\t(.+)", line)
                if m:
                    add = 0 if m.group(1) == "-" else int(m.group(1))
                    dele = 0 if m.group(2) == "-" else int(m.group(2))
                    files.append({"p": m.group(3), "a": add, "d": dele})
        prs = sorted({int(g) for m in PR_RE.finditer(subject + " " + body)
                      for g in m.groups() if g} |
                     {int(g) for m in MR_RE.finditer(subject + " " + body)
                      for g in m.groups() if g})
        issues = sorted({int(x) for x in ISSUE_RE.findall(subject + " " + body)})
        commits.append({
            "sha": sha[:10], "date": date[:10], "author": author,
            "subject": subject, "body": body.strip(),
            "merge": len(parents.split()) > 1,
            "files": files, "prs": prs, "issues": issues,
            "revert": bool(REVERT_RE.match(subject)),
            "noise": bool(NOISE_RE.match(subject)),
        })
    return commits


def all_commits(repo, use_cache=True):
    """Incremental: reuse .indy/cache.json when HEAD is unchanged, or
    dig only the new commits since the cached head."""
    fmt = SEP.join(["%H", "%aI", "%an", "%s", "%b", "%P"]) + REC
    head = git(repo, "rev-parse", "HEAD").strip()
    cache_path = os.path.join(repo, ".indy", "cache.json")
    if use_cache and head and os.path.exists(cache_path):
        try:
            cache = json.load(open(cache_path, encoding="utf-8"))
            cached = cache.get("commits", [])
            old_head = cache.get("head", "")
            if old_head == head and cached:
                return cached
            # Incremental dig only when the cached head is still an
            # ancestor; after a rebase/amend/force-push it is not, and a
            # range dig would silently keep rewritten commits. Fall back
            # to a full dig instead.
            ancestor = old_head and subprocess.run(
                ["git", "-C", repo, "merge-base", "--is-ancestor",
                 old_head, "HEAD"]).returncode == 0
            if ancestor and cached:
                raw = git(repo, "log", "--all", f"{old_head}..HEAD",
                          f"--pretty=format:{fmt}")
                fresh = parse_commits(raw)
                seen = {c["sha"] for c in fresh}
                return fresh + [c for c in cached
                                if c["sha"] not in seen]
        except (OSError, ValueError):
            pass
    raw = git(repo, "log", "--all", f"--pretty=format:{fmt}")
    return parse_commits(raw)


def commit_files(repo, sha):
    raw = git(repo, "diff-tree", "--no-commit-id", "--numstat", "-r",
              "--root", sha)
    files = []
    for line in raw.splitlines():
        m = re.match(r"(\d+|-)\t(\d+|-)\t(.+)", line)
        if m:
            files.append({"p": m.group(3),
                          "a": 0 if m.group(1) == "-" else int(m.group(1)),
                          "d": 0 if m.group(2) == "-" else int(m.group(2))})
    return files


def brief(c, with_body=False):
    out = {"sha": c["sha"], "date": c["date"], "by": c["author"],
           "what": c["subject"]}
    if c["prs"]:
        out["pr"] = c["prs"]
    if c["issues"]:
        out["issues"] = c["issues"]
    if c["revert"]:
        out["revert"] = True
    if with_body and c["body"]:
        out["why"] = c["body"][:600]
    return out


def repo_info(repo, commits):
    remote = git(repo, "remote", "get-url", "origin").strip()
    shallow = git(repo, "rev-parse", "--is-shallow-repository").strip() == "true"
    dates = [c["date"] for c in commits]
    info = {"repo": os.path.basename(os.path.abspath(repo)),
            "commits": len(commits),
            "from": min(dates) if dates else None,
            "to": max(dates) if dates else None,
            "authors": len({c["author"] for c in commits})}
    if remote:
        info["remote"] = remote
    if shallow:
        info["shallow"] = True
        info["note"] = "shallow clone: history may be incomplete; suggest git fetch --unshallow"
    return info


def why_file(repo, commits, target, deep):
    m = re.match(r"(.+?)(?::(\d+)(?:-(\d+))?)?$", target)
    path, start, end = m.group(1), m.group(2), m.group(3)
    if not os.path.exists(os.path.join(repo, path)):
        fail(f"file not found in repo: {path}")
    by_sha = {c["sha"]: c for c in commits}
    result = {"mode": "why", "target": target}

    if start:
        end = end or start
        raw = git(repo, "blame", "-w", "-C", "-C", "--porcelain",
                  "-L", f"{start},{end}", "--", path)
        owners = Counter()
        cur = None
        for line in raw.splitlines():
            if re.match(r"^[0-9a-f]{40} ", line):
                cur = line.split()[0][:10]
            elif line.startswith("\t") and cur:
                owners[cur] += 1
        result["lines"] = f"{start}-{end}"
        result["owners"] = [
            {**brief(by_sha[s], with_body=True), "lines": n}
            for s, n in owners.most_common(5) if s in by_sha]
        if owners:
            top = owners.most_common(1)[0][0]
            if top in by_sha:
                result["main"] = brief(by_sha[top], with_body=True)

    touching = []
    raw = git(repo, "log", "--follow", "--pretty=format:%H", "--", path)
    for sha in raw.split():
        c = by_sha.get(sha[:10])
        if c:
            touching.append(c)
    result["touches"] = len(touching)
    if touching:
        result["born"] = brief(touching[-1], with_body=True)
        result["latest"] = brief(touching[0])
        cap = 40 if deep else 12
        result["history"] = [brief(c) for c in touching[:cap]
                             if not c["noise"]][:cap]
        result["reverts"] = [brief(c) for c in touching if c["revert"]]
        co = Counter()
        for c in touching[:60]:
            for f in commit_files(repo, c["sha"]):
                if f["p"] != path:
                    co[f["p"]] += 1
        result["changes_with"] = [p for p, _ in co.most_common(5)]
    return result


def why_string(repo, commits, needle, deep):
    by_sha = {c["sha"]: c for c in commits}
    raw = git(repo, "log", "--all", "-S", needle, "--pretty=format:%H")
    hits = [by_sha[s[:10]] for s in raw.split() if s[:10] in by_sha]
    if not hits:
        return {"mode": "why-string", "target": needle, "found": False,
                "note": "string never added or removed in history"}
    return {"mode": "why-string", "target": needle, "found": True,
            "introduced": brief(hits[-1], with_body=True),
            "touches": [brief(c) for c in hits[:20 if deep else 8]]}


def decision_score(c):
    if c["noise"]:
        return -1
    score = 0
    if c["merge"] and c["prs"]:
        score += 3
    if c["revert"]:
        score += 3
    if c["issues"]:
        score += 2
    if DECISION_RE.search(c["subject"]):
        score += 1
    churn = sum(f["a"] + f["d"] for f in c["files"])
    if churn > 500:
        score += 2
    elif churn > 150:
        score += 1
    if len(c["body"]) > 200:
        score += 1
    return score


def _day(s):
    from datetime import date
    y, m, dd = map(int, s.split("-"))
    return date(y, m, dd)


def _split_at_gaps(ordered, min_gap):
    groups, cur = [], [ordered[0]]
    for prev, c in zip(ordered, ordered[1:]):
        if (_day(c["date"]) - _day(prev["date"])).days > min_gap:
            groups.append(cur)
            cur = [c]
        else:
            cur.append(c)
    groups.append(cur)
    return groups


def eras(commits):
    """Split history into eras.

    Primary boundary: quiet gaps over 45 days. A young or continuously
    active repo would be one era, which tells no story, so a single era
    spanning over 21 days is split into up to four phases at its largest
    internal gaps (at least 2 quiet days, at least 3 commits per phase).
    Each era carries its top decisions and the modules born inside it,
    so an agent can name the era from evidence instead of guessing.
    """
    if not commits:
        return []
    ordered = sorted(commits, key=lambda c: c["date"])
    groups = _split_at_gaps(ordered, 45)
    # Merge tiny eras (<3 commits) into the previous one.
    merged = []
    for g in groups:
        if merged and len(g) < 3:
            merged[-1].extend(g)
        else:
            merged.append(g)
    groups = merged
    span = (_day(ordered[-1]["date"]) - _day(ordered[0]["date"])).days
    if len(groups) == 1 and span > 21 and len(ordered) >= 12:
        gaps = sorted(
            ((_day(c["date"]) - _day(prev["date"])).days, i)
            for i, (prev, c) in enumerate(zip(ordered, ordered[1:]), 1))
        cuts = []
        for gap, i in sorted(gaps, reverse=True):
            if gap < 2 or len(cuts) >= 3:
                break
            if all(abs(i - j) >= 3 for j in cuts) and \
                    3 <= i <= len(ordered) - 3:
                cuts.append(i)
        if cuts:
            cuts.sort()
            groups, start = [], 0
            for cut in cuts + [len(ordered)]:
                groups.append(ordered[start:cut])
                start = cut
    births = module_births(commits)
    out = []
    for g in groups:
        top = [brief(c) for c in
               sorted(g, key=decision_score, reverse=True)[:3]
               if decision_score(c) > 0]
        out.append({
            "from": g[0]["date"], "to": g[-1]["date"],
            "commits": len(g),
            "decisions": sum(1 for c in g if decision_score(c) > 0),
            "modules_born": [b["module"] for b in births
                             if g[0]["date"] <= b["born"] <= g[-1]["date"]
                             and not b["module"].startswith(".")][:8],
            "top": top,
        })
    return out


def module_births(commits):
    born = {}
    for c in sorted(commits, key=lambda c: c["date"]):
        for f in c["files"]:
            parts = f["p"].split("/")
            if len(parts) < 2:
                continue  # a root-level file is not a module
            mod = "/".join(parts[:2]) if len(parts) > 2 else parts[0]
            if mod not in born:
                born[mod] = {"module": mod, "born": c["date"],
                             "by": brief(c)}
    return sorted(born.values(), key=lambda x: x["born"])


def timeline(repo, commits, max_n, deep, write_report=True):
    scored = sorted((c for c in commits if decision_score(c) > 0),
                    key=lambda c: (decision_score(c), c["date"]),
                    reverse=True)
    picked = sorted(scored[:max_n], key=lambda c: c["date"])
    era_list = eras(commits)
    result = {"mode": "timeline",
              "eras": era_list,
              "decisions": [brief(c, with_body=deep) for c in picked],
              "modules_born": module_births(commits)[:40 if deep else 20],
              "reverts": [brief(c) for c in commits if c["revert"]][:10]}
    if write_report:
        report = write_timeline_report(repo, era_list, picked, commits)
        if report:
            result["report"] = report
    return result


def write_timeline_report(repo, era_list, picked, commits):
    """Full cited timeline as markdown in .indy/; chat stays short."""
    try:
        cache_dir = os.path.join(repo, ".indy")
        os.makedirs(cache_dir, exist_ok=True)
        lines = [f"# {os.path.basename(os.path.abspath(repo))} — "
                 "decision timeline", "",
                 "Dug up by Indy, the code archaeologist. "
                 "Every claim cites its commit.", ""]
        for i, era in enumerate(era_list, 1):
            lines += [f"## Era {i}: {era['from']} to {era['to']}", "",
                      f"{era['commits']} commits, {era['decisions']} "
                      "candidate decisions." +
                      (f" Modules born: {', '.join(era['modules_born'])}."
                       if era["modules_born"] else ""), ""]
            for c in picked:
                if era["from"] <= c["date"] <= era["to"]:
                    cite = c["sha"] + "".join(
                        f", PR #{n}" for n in c["prs"]) + "".join(
                        f", issue #{n}" for n in c["issues"])
                    lines.append(f"- **{c['date']}** {c['subject']} "
                                 f"({cite})")
                    if c["body"]:
                        lines.append(f"  {c['body'].splitlines()[0][:300]}")
            lines.append("")
        path = os.path.join(cache_dir, "timeline.md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))
        return ".indy/timeline.md"
    except OSError:
        return None


def default_base(repo):
    """Review base for --diff: on a feature branch, the fork point from
    the default branch (the whole PR); elsewhere, the previous commit."""
    branch = git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
    origin_head = git(repo, "symbolic-ref", "-q", "--short",
                      "refs/remotes/origin/HEAD").strip()
    candidates = ([origin_head] if origin_head else []) + \
        ["origin/main", "origin/master", "main", "master"]
    for ref in candidates:
        if git(repo, "rev-parse", "--verify", "-q", ref).strip() == "":
            continue
        if branch and branch != ref.split("/")[-1]:
            mb = git(repo, "merge-base", ref, "HEAD").strip()
            if mb:
                return mb
        return "HEAD~1"
    return "HEAD~1"


def diff_mode(repo, commits, base, deep):
    """History a change touches: files in base..HEAD plus uncommitted,
    each with its born/latest/reverts and top decisions, so a reviewer
    sees what the diff is stepping on."""
    base = base or default_base(repo)
    if git(repo, "rev-parse", "--verify", "-q", base).strip() == "":
        fail(f"unknown base ref: {base}")
    changed = set(git(repo, "diff", "--name-only",
                      f"{base}...HEAD").split())
    changed |= set(git(repo, "diff", "--name-only", "HEAD").split())
    changed |= set(git(repo, "ls-files", "--others",
                       "--exclude-standard").split())
    # Indy's own output is not part of the change under review.
    changed = {f for f in changed
               if f != ".indy" and not f.startswith(".indy/")}
    by_sha = {c["sha"]: c for c in commits}
    files = []
    for path in sorted(changed):
        touching = []
        for sha in git(repo, "log", "--follow",
                       "--pretty=format:%H", "--", path).split():
            c = by_sha.get(sha[:10])
            if c:
                if not c["files"]:
                    c["files"] = commit_files(repo, c["sha"])
                touching.append(c)
        scored = sorted((c for c in touching if decision_score(c) > 0),
                        key=lambda c: (decision_score(c), c["date"]),
                        reverse=True)
        entry = {"file": path, "touches": len(touching)}
        if touching:
            entry["born"] = brief(touching[-1])
            entry["latest"] = brief(touching[0])
            entry["decisions"] = [brief(c) for c in
                                  scored[:6 if deep else 3]]
            reverts = [brief(c) for c in touching if c["revert"]]
            if reverts:
                entry["reverts"] = reverts
                entry["warning"] = ("this file was reverted before; "
                                    "check the reason still holds")
        else:
            entry["note"] = "new file, no history"
        files.append(entry)
    return {"mode": "diff", "base": base, "files_changed": len(files),
            "files": files[:40 if deep else 20],
            "warnings": [f["file"] for f in files if "warning" in f]}


def since_mode(repo, commits, ref, deep):
    """Sprint report: decisions shipped since a date or tag, grouped by
    module, plain language, written to .indy/since.md for status updates."""
    if re.match(r"\d{4}-\d{2}-\d{2}$", ref or ""):
        start = ref
    else:
        raw = git(repo, "log", "-1", "--pretty=format:%aI", ref or "")
        if not raw.strip():
            fail(f"unknown date or ref: {ref}")
        start = raw.strip()[:10]
    window = [c for c in commits if c["date"] >= start]
    for c in window:
        if not c["files"]:
            c["files"] = commit_files(repo, c["sha"])
    scored = sorted((c for c in window if decision_score(c) > 0),
                    key=lambda c: c["date"])
    by_module = {}
    for c in scored:
        mods = {"/".join(f["p"].split("/")[:2]) if "/" in f["p"]
                else "(root)" for f in c["files"]}
        for m in mods:
            by_module.setdefault(m, []).append(c)
    lines = [f"# Shipped since {start}", "",
             f"{len(window)} commits, {len(scored)} decisions, "
             f"{len(by_module)} areas touched. Dug up by Indy; "
             "every item cites its commit.", ""]
    for mod in sorted(by_module, key=lambda m: -len(by_module[m])):
        lines += [f"## {mod}", ""]
        for c in by_module[mod]:
            cite = c["sha"] + "".join(f", PR #{n}" for n in c["prs"])
            lines.append(f"- {c['date']} — {c['subject']} ({cite})")
        lines.append("")
    report = None
    try:
        os.makedirs(os.path.join(repo, ".indy"), exist_ok=True)
        with open(os.path.join(repo, ".indy", "since.md"), "w",
                  encoding="utf-8") as fh:
            fh.write("\n".join(lines))
        report = ".indy/since.md"
    except OSError:
        pass
    return {"mode": "since", "since": start, "commits": len(window),
            "decisions": [brief(c) for c in scored[-(40 if deep else 15):]],
            "areas": {m: len(cs) for m, cs in
                      sorted(by_module.items(),
                             key=lambda kv: -len(kv[1]))[:12]},
            "report": report}


def adr_mode(repo, commits, max_n):
    """Draft architecture decision records from top decisions.
    Context comes from commit/PR text; status and consequences are
    inference and labeled as such. Writes .indy/adr/NNNN-slug.md."""
    scored = sorted((c for c in commits if decision_score(c) > 0),
                    key=lambda c: (decision_score(c), c["date"]),
                    reverse=True)[:max_n]
    scored.sort(key=lambda c: c["date"])
    reverted = {m.group(1).lower() for c in commits if c["revert"]
                for m in [REVERT_RE.match(c["subject"])] if m}
    out_dir = os.path.join(repo, ".indy", "adr")
    os.makedirs(out_dir, exist_ok=True)
    written = []
    for i, c in enumerate(scored, 1):
        title = c["subject"]
        if c["merge"] and c["body"]:
            title = c["body"].splitlines()[0]
        slug = re.sub(r"[^a-z0-9]+", "-",
                      title.lower()).strip("-")[:48]
        status = ("superseded (inferred: later reverted)"
                  if c["subject"].lower() in reverted
                  else "accepted (inferred: still in history)")
        cite = c["sha"] + "".join(f", PR #{n}" for n in c["prs"]) + \
            "".join(f", issue #{n}" for n in c["issues"])
        body = c["body"] or "(no rationale recorded in the commit; " \
                            "ask the authors or check the PR)"
        text = (f"# ADR {i:04d}: {title}\n\n"
                f"- Date: {c['date']}\n- Status: {status}\n"
                f"- Evidence: {cite}\n\n"
                f"## Context\n\n{body}\n\n"
                f"## Decision\n\n{title}\n\n"
                "## Consequences\n\n"
                "(inference, to be completed by a human: what this "
                "made easier, what it made harder, what it foreclosed)\n")
        name = f"{i:04d}-{slug}.md"
        with open(os.path.join(out_dir, name), "w",
                  encoding="utf-8") as fh:
            fh.write(text)
        written.append({"adr": i, "title": title,
                        "date": c["date"], "file": f".indy/adr/{name}"})
    return {"mode": "adr", "written": written,
            "report": ".indy/adr/"}


def module(repo, commits, path, deep):
    touching = [c for c in commits
                if any(f["p"].startswith(path) for f in c["files"])]
    if not touching:
        fail(f"no history found for module: {path}")
    touching.sort(key=lambda c: c["date"])
    scored = sorted((c for c in touching if decision_score(c) > 0),
                    key=lambda c: (decision_score(c), c["date"]),
                    reverse=True)
    return {"mode": "module", "target": path,
            "born": brief(touching[0], with_body=True),
            "latest": brief(touching[-1]),
            "commits": len(touching),
            "authors": Counter(c["author"] for c in touching).most_common(5),
            "decisions": [brief(c, with_body=deep) for c in
                          sorted(scored[:25 if deep else 10],
                                 key=lambda c: c["date"])]}


def enrich_github(repo, result):
    """Best-effort PR/MR titles via gh or glab; silent when unavailable."""
    remote = git(repo, "remote", "get-url", "origin")
    tool = "glab" if "gitlab" in remote else "gh"
    if subprocess.run(["which", tool], capture_output=True).returncode != 0:
        result[tool] = f"unavailable: {'MR' if tool == 'glab' else 'PR'} " \
                       "titles not fetched"
        return
    prs = set()
    def collect(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k == "pr" and isinstance(v, list):
                    prs.update(v)
                else:
                    collect(v)
        elif isinstance(obj, list):
            for v in obj:
                collect(v)
    collect(result)
    titles = {}
    for n in sorted(prs)[:25]:
        cmd = (["glab", "mr", "view", str(n), "--output", "json"]
               if tool == "glab" else
               ["gh", "pr", "view", str(n), "--json", "title,state",
                "-q", ".title + \" (\" + .state + \")\""])
        r = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
        if tool == "glab" and r.returncode == 0 and r.stdout.strip():
            try:
                mr = json.loads(r.stdout)
                r.stdout = f"{mr.get('title', '')} ({mr.get('state', '')})"
            except ValueError:
                r.stdout = ""
        if r.returncode == 0 and r.stdout.strip():
            titles[str(n)] = r.stdout.strip()
    if titles:
        result["pr_titles"] = titles


def main():
    ap = argparse.ArgumentParser(description="Indy dig")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--why")
    ap.add_argument("--why-string")
    ap.add_argument("--timeline", action="store_true")
    ap.add_argument("--module")
    ap.add_argument("--diff", nargs="?", const="")
    ap.add_argument("--since")
    ap.add_argument("--adr", nargs="?", const=10, type=int)
    ap.add_argument("--max", type=int, default=25)
    ap.add_argument("--deep", action="store_true")
    ap.add_argument("--no-cache", action="store_true")
    args = ap.parse_args()

    repo = os.path.abspath(args.repo)
    if git(repo, "rev-parse", "--git-dir").strip() == "":
        fail(f"not a git repository: {repo}")
    commits = all_commits(repo, use_cache=not args.no_cache)
    if not commits:
        fail("repository has no commits")
    # Attach file lists only where needed (timeline/module scoring).
    if args.timeline or args.module:
        for c in commits:
            if not c["files"]:
                c["files"] = commit_files(repo, c["sha"])

    if args.why:
        result = why_file(repo, commits, args.why, args.deep)
    elif args.why_string:
        result = why_string(repo, commits, args.why_string, args.deep)
    elif args.module:
        result = module(repo, commits, args.module, args.deep)
    elif args.diff is not None:
        result = diff_mode(repo, commits, args.diff, args.deep)
    elif args.since:
        result = since_mode(repo, commits, args.since, args.deep)
    elif args.adr:
        result = adr_mode(repo, commits, args.adr)
    elif args.timeline:
        result = timeline(repo, commits, args.max, args.deep)
    else:
        result = {"mode": "summary"}
    result = {"schema": SCHEMA, **repo_info(repo, commits), **result}
    enrich_github(repo, result)

    if not args.no_cache:
        cache_dir = os.path.join(repo, ".indy")
        os.makedirs(cache_dir, exist_ok=True)
        with open(os.path.join(cache_dir, "cache.json"), "w") as fh:
            json.dump({"schema": SCHEMA,
                       "head": git(repo, "rev-parse", "HEAD").strip(),
                       "commits": [{k: v for k, v in c.items()
                                    if k != "body"} | {"body": c["body"][:2000]}
                                   for c in commits]}, fh)
        result["cache"] = ".indy/cache.json"
    print(json.dumps(result, separators=(",", ":")))


if __name__ == "__main__":
    main()
