#!/usr/bin/env python3
"""Indy graph: build a module dependency graph joined with git history.

Parses imports (TypeScript/JavaScript/Svelte, Python, Java, Go, Rust)
with regex/AST-lite, standard library only. Writes .indy/graph.json and
prints a compact summary. Read-only on the repo except .indy/.

Usage: graph.py [--repo PATH] [--depth N] [--no-cache]
"""
import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dig  # noqa: E402

CODE_EXT = {".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".svelte",
            ".java", ".go", ".rs"}
SKIP_DIRS = {".git", ".indy", "node_modules", "__pycache__", ".venv",
             "venv", "dist", "build", "target", ".next", ".svelte-kit",
             "vendor", ".tox", "coverage"}
PY_IMPORT = re.compile(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))", re.M)
JS_IMPORT = re.compile(
    r"""(?:import|export)[^'"]*?from\s*['"]([^'"]+)['"]"""
    r"""|import\s*\(\s*['"]([^'"]+)['"]\s*\)"""
    r"""|require\(\s*['"]([^'"]+)['"]\s*\)"""
    r"""|import\s+['"]([^'"]+)['"]""")
JAVA_IMPORT = re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+);", re.M)
GO_IMPORT = re.compile(r'^\s*(?:[\w.]+\s+)?"([\w./-]+)"', re.M)
RUST_USE = re.compile(r"^\s*(?:pub\s+)?use\s+crate::([\w:]+)", re.M)
RUST_MOD = re.compile(r"^\s*(?:pub\s+)?mod\s+(\w+)\s*;", re.M)


def source_files(repo):
    out = []
    for root, dirs, files in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS
                   and not d.startswith(".")]
        for f in files:
            if os.path.splitext(f)[1] in CODE_EXT:
                out.append(os.path.relpath(os.path.join(root, f), repo))
    return sorted(out)


def read(repo, path):
    try:
        with open(os.path.join(repo, path), encoding="utf-8",
                  errors="ignore") as fh:
            return fh.read()
    except OSError:
        return ""


LAYOUT_SEGMENTS = [
    ("src", "main", "java"), ("src", "main", "kotlin"),
    ("src", "main", "scala"), ("src", "main", "resources"),
    ("src", "test", "java"), ("src", "test", "kotlin"),
    ("src", "test", "scala"), ("src", "test", "resources"),
]


def strip_layout(parts):
    """Drop build-layout segments (Maven/Gradle src/main/java etc.) so a
    module is 'auth-service', not 'auth-service/src/main'."""
    for layout in LAYOUT_SEGMENTS:
        n = len(layout)
        for i in range(len(parts) - n + 1):
            if tuple(parts[i:i + n]) == layout:
                return parts[:i] + parts[i + n:]
    return parts


def module_of(path, depth):
    parts = strip_layout(path.split("/"))
    if len(parts) <= depth:
        return "/".join(parts[:-1]) or "(root)"
    return "/".join(parts[:depth])


def pick_depth(files):
    """Depth whose module count lands closest to a readable ~18, so a
    repo does not collapse to a handful of mega-modules just because a
    shallow depth squeaks into range (Bias: depth 2 gives 6 modules,
    depth 3 gives 18). Ties go to the shallower, cleaner name, which
    keeps Maven services mapped to real names after layout stripping.
    Fallbacks: too many modules everywhere -> shallowest; too few (one
    top folder holds everything) -> deepest for the most detail."""
    counts = [(len({module_of(f, d) for f in files}), d) for d in (1, 2, 3)]
    in_range = [(n, d) for n, d in counts if 6 <= n <= 40]
    if in_range:
        return min(in_range, key=lambda c: (abs(c[0] - 18), c[1]))[1]
    if counts[0][0] > 40:
        return 1
    # Most modules wins; on ties the shallower (cleaner) name wins.
    return max(counts, key=lambda c: (c[0], -c[1]))[1]


class Resolver:
    def __init__(self, repo, files, reader=None):
        self.repo = repo
        self.reader = reader or (lambda path: read(repo, path))
        self.files = set(files)
        self.by_stem = defaultdict(list)
        for f in files:
            stem = os.path.splitext(f)[0]
            self.by_stem[stem].append(f)
            self.by_stem[stem.replace("/", ".")].append(f)
        self.go_module = ""
        gomod = self.reader("go.mod")
        m = re.search(r"^module\s+(\S+)", gomod, re.M)
        if m:
            self.go_module = m.group(1)

    def resolve_path(self, cand, near=''):
        hit, _ = self.resolve_kind(cand, near)
        return hit

    def resolve_kind(self, cand, near=''):
        """(file, confidence): exact path, stem match, or inferred suffix."""
        cand = cand.strip("/")
        for suffix in ("", ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs",
                       ".svelte", ".java", ".go", ".rs",
                       "/index.ts", "/index.js", "/index.svelte",
                       "/__init__.py", "/mod.rs"):
            if cand + suffix in self.files:
                return cand + suffix, "exact"
        hits = self.by_stem.get(cand) or self.by_stem.get(
            cand.replace(".", "/"))
        if hits:
            return hits[0], "stem"
        # Suffix match: "app/collectors" -> "backend/app/collectors/x.py"
        suffixes = ("/" + cand + ".py", "/" + cand + "/__init__.py",
                    "/" + cand + ".ts", "/" + cand + "/index.ts")
        hits = [f for f in self.files if f.endswith(suffixes)]
        if not hits:
            return None, None
        # Prefer the hit sharing the longest prefix with the importer,
        # so backend/app/engine beats legacy src/engine for backend code.
        def common(f):
            n = 0
            for a, b in zip(f.split("/"), near.split("/")):
                if a != b:
                    break
                n += 1
            return n
        return max(hits, key=common), "inferred"

    def imports_of(self, path):
        """Yield (internal_file_or_None, external_name_or_None)."""
        text = self.reader(path)
        ext = os.path.splitext(path)[1]
        here = os.path.dirname(path)
        if ext == ".py":
            for m in PY_IMPORT.finditer(text):
                name = m.group(1) or m.group(2)
                if name.split(".")[0] in sys.stdlib_module_names:
                    continue
                hit, kind = self.resolve_kind(name.replace(".", "/"), here)
                if not hit:
                    hit, kind = self.resolve_kind(os.path.join(
                        here, name.replace(".", "/")))
                yield (hit, None if hit else name.split(".")[0], kind)
        elif ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".svelte"):
            for m in JS_IMPORT.finditer(text):
                name = next(g for g in m.groups() if g)
                if name.startswith("."):
                    hit, kind = self.resolve_kind(
                        os.path.normpath(os.path.join(here, name)))
                    yield (hit, None if hit else name, kind)
                elif name.startswith("$lib/") or name.startswith("@/"):
                    sub = name[5:] if name.startswith("$lib/") else name[2:]
                    hit = None
                    bases = ("frontend/src/lib", "src/lib", "src") \
                        if path.startswith("frontend/") else \
                        ("src", "src/lib", "frontend/src/lib")
                    for base in bases:
                        hit = self.resolve_path(
                            os.path.join(base, sub))
                        if hit:
                            break
                    yield (hit, None if hit else name,
                           "alias" if hit else None)
                else:
                    yield (None, name.split("/")[0], None)
        elif ext == ".java":
            for m in JAVA_IMPORT.finditer(text):
                name = m.group(1)
                hit, kind = self.resolve_kind(name.replace(".", "/"))
                if not hit:
                    suffix = name.replace(".", "/") + ".java"
                    hit = next((f for f in self.files
                                if f.endswith(suffix)), None)
                    kind = "inferred" if hit else None
                yield (hit, None if hit else name.split(".")[0], kind)
        elif ext == ".go":
            for m in GO_IMPORT.finditer(text):
                name = m.group(1)
                if self.go_module and name.startswith(self.go_module):
                    rel = name[len(self.go_module):].strip("/")
                    hit = next((f for f in self.files
                                if os.path.dirname(f) == rel), None)
                    yield (hit, None if hit else name,
                           "exact" if hit else None)
                elif "." in name.split("/")[0]:
                    yield (None, name, None)
        elif ext == ".rs":
            for m in RUST_USE.finditer(text):
                rel = "src/" + m.group(1).replace("::", "/")
                hit, kind = self.resolve_kind(rel)
                yield (hit, None if hit else m.group(1).split("::")[0], kind)
            for m in RUST_MOD.finditer(text):
                hit, kind = self.resolve_kind(os.path.join(here, m.group(1)))
                if hit:
                    yield (hit, None, kind)


def build(repo, depth=None):
    files = source_files(repo)
    if not files:
        dig.fail("no source files found")
    depth = depth or pick_depth(files)
    resolver = Resolver(repo, files)
    modules = {}
    edges = Counter()
    edge_conf = {}
    external = defaultdict(Counter)
    for f in files:
        mod = module_of(f, depth)
        modules.setdefault(mod, {"id": mod, "files": 0, "lines": 0})
        modules[mod]["files"] += 1
        modules[mod]["lines"] += read(repo, f).count("\n") + 1
        for hit, ext_name, kind in resolver.imports_of(f):
            if hit:
                target = module_of(hit, depth)
                if target != mod:
                    edges[(mod, target)] += 1
                    rank = {"exact": 3, "alias": 2, "stem": 2,
                            "inferred": 1}.get(kind, 1)
                    key = (mod, target)
                    if rank < edge_conf.get(key, 9):
                        edge_conf[key] = rank
            elif ext_name and not ext_name.startswith((".", "$", "node:")):
                external[mod][ext_name] += 1
    for mod, node in modules.items():
        node["external"] = [n for n, _ in external[mod].most_common(6)]

    commits = dig.all_commits(repo)
    for c in commits:
        if not c["files"]:
            c["files"] = dig.commit_files(repo, c["sha"])
    for mod, node in modules.items():
        touching = [c for c in commits
                    if any(module_of(f["p"], depth) == mod
                           for f in c["files"] if
                           os.path.splitext(f["p"])[1] in CODE_EXT)]
        touching.sort(key=lambda c: c["date"])
        node["churn"] = sum(f["a"] + f["d"] for c in touching
                            for f in c["files"]
                            if module_of(f["p"], depth) == mod)
        co = Counter()
        for c in touching:
            for f in c["files"]:
                other = module_of(f["p"], depth)
                if other != mod and os.path.splitext(f["p"])[1] in CODE_EXT:
                    co[other] += 1
        node["changes_with"] = [{"module": m, "times": n}
                                for m, n in co.most_common(4)]
        authors = Counter(c["author"] for c in touching)
        node["authors"] = [{"name": a, "commits": n}
                           for a, n in authors.most_common(3)]
        top_share = (authors.most_common(1)[0][1] / len(touching)
                     if touching else 0)
        node["bus_factor"] = 1 if top_share > 0.8 and len(touching) >= 5 \
            else len([a for a, n in authors.items()
                      if n / max(1, len(touching)) > 0.2]) or 1
        if touching:
            node["born"] = touching[0]["date"]
            node["latest"] = touching[-1]["date"]
            node["commits"] = len(touching)
            scored = sorted(
                (c for c in touching if dig.decision_score(c) > 0),
                key=lambda c: (dig.decision_score(c), c["date"]),
                reverse=True)
            node["decisions"] = [dig.brief(c) for c in
                                 sorted(scored[:8], key=lambda c: c["date"])]
        else:
            node["born"] = node["latest"] = None
            node["commits"] = 0
            node["decisions"] = []
    # Hotspot: churn x coupling, scaled 0-100 against the worst module.
    coupling = Counter()
    for (a, b), w in edges.items():
        coupling[a] += w
        coupling[b] += w
    raw = {m: (n.get("churn", 0) * (1 + coupling[m])) ** 0.5
           for m, n in modules.items()}
    peak = max(raw.values()) or 1
    for mod, node in modules.items():
        node["coupling"] = coupling[mod]
        node["hotspot"] = round(100 * raw[mod] / peak)
        node["risk"] = ("high" if node["hotspot"] >= 70 else
                        "medium" if node["hotspot"] >= 40 else "low")
    return {
        "schema": dig.SCHEMA,
        **dig.repo_info(repo, commits),
        "depth": depth,
        "nodes": sorted(modules.values(), key=lambda n: n["id"]),
        "edges": [{"from": a, "to": b, "w": w,
                   "confidence": {3: "exact", 2: "alias",
                                  1: "inferred"}[edge_conf.get((a, b), 1)]}
                  for (a, b), w in sorted(edges.items())],
        "eras": dig.eras(commits),
        "decisions": dig.timeline(repo, commits, 25, False,
                                  write_report=False)["decisions"],
    }


ENTRY_HINTS = ("route", "app", "main", "page", "index", "server", "cli")


def snapshot(repo, ref, depth):
    """Modules and edges at a git ref, without checking it out."""
    raw = dig.git(repo, "ls-tree", "-r", "--name-only", ref)
    files = [f for f in raw.splitlines()
             if os.path.splitext(f)[1] in CODE_EXT
             and not any(part in SKIP_DIRS or part.startswith(".")
                         for part in f.split("/")[:-1])]
    def reader(path):
        return dig.git(repo, "show", f"{ref}:{path}")
    resolver = Resolver(repo, files, reader=reader)
    modules, edges = set(), set()
    for f in files:
        mod = module_of(f, depth)
        modules.add(mod)
        for hit, _ext, _kind in resolver.imports_of(f):
            if hit:
                target = module_of(hit, depth)
                if target != mod:
                    edges.add((mod, target))
    return modules, edges


def plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def summary_md(graph):
    """Text-only map: screen readers, terminals, and agents alike."""
    lines = [f"# {graph['repo']} — system map (text)",
             f"{graph['from']} to {graph['to']}, "
             f"{len(graph['nodes'])} modules, {len(graph['edges'])} "
             "dependencies. Generated by Indy.", ""]
    for n in sorted(graph["nodes"], key=lambda x: -x["commits"]):
        deps = [e["to"] for e in graph["edges"] if e["from"] == n["id"]]
        lines.append(
            f"- **{n['id']}** ({plural(n['files'], 'file')}, "
            f"{plural(n['commits'], 'commit')}, "
            f"born {n['born']}, hotspot {n.get('hotspot', 0)}/100 "
            f"{n.get('risk', 'low')} risk)"
            + (f" depends on {', '.join(deps)}" if deps else ""))
    lines += ["", "## Eras", ""]
    for era in graph.get("eras", []):
        lines.append(f"- {era['from']} to {era['to']}: "
                     f"{era['commits']} commits, "
                     f"{era['decisions']} decisions")
    return "\n".join(lines) + "\n"


def compare(repo, graph, ref):
    if dig.git(repo, "rev-parse", "--verify", "-q",
               ref + "^{commit}").strip() == "":
        dig.fail(f"unknown ref: {ref}")
    old_mods, old_edges = snapshot(repo, ref, graph["depth"])
    new_mods = {n["id"] for n in graph["nodes"]}
    new_edges = {(e["from"], e["to"]) for e in graph["edges"]}
    return {"mode": "compare", "repo": graph["repo"], "from_ref": ref,
            "modules_born": sorted(new_mods - old_mods),
            "modules_died": sorted(old_mods - new_mods),
            "edges_added": [list(e) for e in sorted(new_edges - old_edges)],
            "edges_removed": [list(e) for e in
                              sorted(old_edges - new_edges)],
            "modules_then": len(old_mods), "modules_now": len(new_mods)}


def health(repo, graph, stale_days=180):
    """Stale, orphaned, and cyclic modules: one screen, cited dates."""
    from datetime import date
    def day(s):
        y, m, d = map(int, s.split("-")); return date(y, m, d)
    last = day(graph["to"]) if graph.get("to") else None
    imported = {e["to"] for e in graph["edges"]}
    stale = [{"module": n["id"], "latest": n["latest"],
              "days_quiet": (last - day(n["latest"])).days}
             for n in graph["nodes"]
             if n["latest"] and last
             and (last - day(n["latest"])).days >= stale_days]
    orphans = [n["id"] for n in graph["nodes"]
               if n["id"] not in imported and n["commits"] > 0]
    # cycles via DFS on module edges
    adj = {}
    for e in graph["edges"]:
        adj.setdefault(e["from"], []).append(e["to"])
    cycles, seen = [], set()
    def dfs(node, stack):
        if node in stack:
            cyc = stack[stack.index(node):] + [node]
            key = frozenset(cyc)
            if key not in seen:
                seen.add(key); cycles.append(cyc)
            return
        if len(stack) > 12:
            return
        for nxt in adj.get(node, []):
            dfs(nxt, stack + [node])
    for n in adj:
        dfs(n, [])
    bus = [{"module": n["id"], "authors": n["authors"]}
           for n in graph["nodes"] if n.get("bus_factor") == 1
           and n["commits"] >= 5]
    return {"mode": "health", "repo": graph["repo"],
            "stale_days": stale_days, "stale": stale,
            "orphans": orphans, "cycles": cycles[:10],
            "single_author_modules": bus}


def tour(repo, graph):
    """Beginner onboarding path: entry points first, then calm modules
    before hot ones. Writes .indy/tour.md, returns compact summary."""
    def rank(n):
        entry = 0 if any(h in n["id"].lower() for h in ENTRY_HINTS) else 1
        # Among entry points, the living ones first: a legacy app folder
        # untouched since the re-platform is not where users enter now.
        latest = [-int(p) for p in (n["latest"] or "0000-00-00").split("-")]
        return (entry, latest, n["hotspot"], n["lines"])
    stops = sorted(graph["nodes"], key=rank)
    lines = [f"# {graph['repo']} — Indy tour", "",
             "A first walk through the codebase: where users enter, then "
             "calm ground before hotspots. Every stop cites its history.",
             "",
             "How to read a stop: *born* is when the module first appeared "
             "in git; *hotspot* (0-100) mixes how often the code changes "
             "with how much other code depends on it — a high number means "
             "'understand this before you touch it'; *risk* is just the "
             "hotspot as low/medium/high. Nothing here judges any person, "
             "only code.", ""]
    out = []
    for i, n in enumerate(stops, 1):
        first = n["decisions"][0] if n["decisions"] else None
        task = ("Read it and trace one request through it."
                if n["risk"] == "high" else
                "Safe first change: small, low-coupling ground.")
        lines += [f"## Stop {i}: {n['id']}", "",
                  f"{plural(n['files'], 'file')}, "
                  f"{plural(n['lines'], 'line')}, born "
                  f"{n['born']}, hotspot {n['hotspot']} ({n['risk']} risk).",
                  (f"Born in: {first['what']} ({first['sha']}, "
                   f"{first['date']})." if first else ""),
                  f"First task: {task}", ""]
        out.append({"stop": i, "module": n["id"], "risk": n["risk"],
                    "hotspot": n["hotspot"],
                    "born_in": first["what"] if first else None})
    try:
        os.makedirs(os.path.join(repo, ".indy"), exist_ok=True)
        with open(os.path.join(repo, ".indy", "tour.md"), "w",
                  encoding="utf-8") as fh:
            fh.write("\n".join(lines))
        report = ".indy/tour.md"
    except OSError:
        report = None
    return {"mode": "tour", "repo": graph["repo"], "stops": out,
            "report": report}


def main():
    ap = argparse.ArgumentParser(description="Indy graph")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--depth", type=int)
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--tour", action="store_true")
    ap.add_argument("--health", action="store_true")
    ap.add_argument("--stale-days", type=int, default=180)
    ap.add_argument("--compare")
    args = ap.parse_args()
    repo = os.path.abspath(args.repo)
    if dig.git(repo, "rev-parse", "--git-dir").strip() == "":
        dig.fail(f"not a git repository: {repo}")
    graph = build(repo, args.depth)
    if args.compare:
        print(json.dumps(compare(repo, graph, args.compare),
                         separators=(",", ":")))
        return
    if args.health:
        print(json.dumps(health(repo, graph, args.stale_days),
                         separators=(",", ":")))
        return
    if args.tour:
        print(json.dumps(tour(repo, graph), separators=(",", ":")))
        return
    if not args.no_cache:
        os.makedirs(os.path.join(repo, ".indy"), exist_ok=True)
        with open(os.path.join(repo, ".indy", "graph.json"), "w") as fh:
            json.dump(graph, fh)
    summary = {k: graph[k] for k in
               ("repo", "commits", "from", "to", "depth") if k in graph}
    summary["modules"] = [{"id": n["id"], "files": n["files"],
                           "born": n["born"], "commits": n["commits"]}
                          for n in graph["nodes"]]
    summary["edges"] = len(graph["edges"])
    summary["hotspots"] = [
        {"id": n["id"], "hotspot": n["hotspot"], "risk": n["risk"],
         "churn": n["churn"], "coupling": n["coupling"]}
        for n in sorted(graph["nodes"], key=lambda n: -n["hotspot"])[:5]]
    if not args.no_cache:
        summary["graph"] = ".indy/graph.json"
    print(json.dumps(summary, separators=(",", ":")))


if __name__ == "__main__":
    main()
