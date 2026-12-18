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


def module_of(path, depth):
    parts = path.split("/")
    if len(parts) <= depth:
        return "/".join(parts[:-1]) or "(root)"
    return "/".join(parts[:depth])


def pick_depth(files):
    for depth in (3, 2, 1):
        mods = {module_of(f, depth) for f in files}
        if 6 <= len(mods) <= 40:
            return depth
    return 2


class Resolver:
    def __init__(self, repo, files):
        self.repo = repo
        self.files = set(files)
        self.by_stem = defaultdict(list)
        for f in files:
            stem = os.path.splitext(f)[0]
            self.by_stem[stem].append(f)
            self.by_stem[stem.replace("/", ".")].append(f)
        self.go_module = ""
        gomod = read(repo, "go.mod")
        m = re.search(r"^module\s+(\S+)", gomod, re.M)
        if m:
            self.go_module = m.group(1)

    def resolve_path(self, cand, near=''):
        cand = cand.strip("/")
        for suffix in ("", ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs",
                       ".svelte", ".java", ".go", ".rs",
                       "/index.ts", "/index.js", "/index.svelte",
                       "/__init__.py", "/mod.rs"):
            if cand + suffix in self.files:
                return cand + suffix
        hits = self.by_stem.get(cand) or self.by_stem.get(
            cand.replace(".", "/"))
        if hits:
            return hits[0]
        # Suffix match: "app/collectors" -> "backend/app/collectors/x.py"
        suffixes = ("/" + cand + ".py", "/" + cand + "/__init__.py",
                    "/" + cand + ".ts", "/" + cand + "/index.ts")
        hits = [f for f in self.files if f.endswith(suffixes)]
        if not hits:
            return None
        # Prefer the hit sharing the longest prefix with the importer,
        # so backend/app/engine beats legacy src/engine for backend code.
        def common(f):
            n = 0
            for a, b in zip(f.split("/"), near.split("/")):
                if a != b:
                    break
                n += 1
            return n
        return max(hits, key=common)

    def imports_of(self, path):
        """Yield (internal_file_or_None, external_name_or_None)."""
        text = read(self.repo, path)
        ext = os.path.splitext(path)[1]
        here = os.path.dirname(path)
        if ext == ".py":
            for m in PY_IMPORT.finditer(text):
                name = m.group(1) or m.group(2)
                if name.split(".")[0] in sys.stdlib_module_names:
                    continue
                hit = (self.resolve_path(name.replace(".", "/"), here) or
                       self.resolve_path(os.path.join(
                           here, name.replace(".", "/"))))
                yield (hit, None if hit else name.split(".")[0])
        elif ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".svelte"):
            for m in JS_IMPORT.finditer(text):
                name = next(g for g in m.groups() if g)
                if name.startswith("."):
                    hit = self.resolve_path(
                        os.path.normpath(os.path.join(here, name)))
                    yield (hit, None if hit else name)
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
                    yield (hit, None if hit else name)
                else:
                    yield (None, name.split("/")[0])
        elif ext == ".java":
            for m in JAVA_IMPORT.finditer(text):
                name = m.group(1)
                hit = self.resolve_path(name.replace(".", "/"))
                if not hit:
                    suffix = name.replace(".", "/") + ".java"
                    hit = next((f for f in self.files
                                if f.endswith(suffix)), None)
                yield (hit, None if hit else name.split(".")[0])
        elif ext == ".go":
            for m in GO_IMPORT.finditer(text):
                name = m.group(1)
                if self.go_module and name.startswith(self.go_module):
                    rel = name[len(self.go_module):].strip("/")
                    hit = next((f for f in self.files
                                if os.path.dirname(f) == rel), None)
                    yield (hit, None if hit else name)
                elif "." in name.split("/")[0]:
                    yield (None, name)
        elif ext == ".rs":
            for m in RUST_USE.finditer(text):
                rel = "src/" + m.group(1).replace("::", "/")
                hit = self.resolve_path(rel)
                yield (hit, None if hit else m.group(1).split("::")[0])
            for m in RUST_MOD.finditer(text):
                hit = self.resolve_path(os.path.join(here, m.group(1)))
                if hit:
                    yield (hit, None)


def build(repo, depth=None):
    files = source_files(repo)
    if not files:
        dig.fail("no source files found")
    depth = depth or pick_depth(files)
    resolver = Resolver(repo, files)
    modules = {}
    edges = Counter()
    external = defaultdict(Counter)
    for f in files:
        mod = module_of(f, depth)
        modules.setdefault(mod, {"id": mod, "files": 0, "lines": 0})
        modules[mod]["files"] += 1
        modules[mod]["lines"] += read(repo, f).count("\n") + 1
        for hit, ext_name in resolver.imports_of(f):
            if hit:
                target = module_of(hit, depth)
                if target != mod:
                    edges[(mod, target)] += 1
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
    return {
        **dig.repo_info(repo, commits),
        "depth": depth,
        "nodes": sorted(modules.values(), key=lambda n: n["id"]),
        "edges": [{"from": a, "to": b, "w": w}
                  for (a, b), w in sorted(edges.items())],
        "eras": dig.eras(commits),
        "decisions": dig.timeline(repo, commits, 25, False)["decisions"],
    }


def main():
    ap = argparse.ArgumentParser(description="Indy graph")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--depth", type=int)
    ap.add_argument("--no-cache", action="store_true")
    args = ap.parse_args()
    repo = os.path.abspath(args.repo)
    if dig.git(repo, "rev-parse", "--git-dir").strip() == "":
        dig.fail(f"not a git repository: {repo}")
    graph = build(repo, args.depth)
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
    if not args.no_cache:
        summary["graph"] = ".indy/graph.json"
    print(json.dumps(summary, separators=(",", ":")))


if __name__ == "__main__":
    main()
