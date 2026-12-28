#!/usr/bin/env python3
"""Indy render: turn .indy/graph.json into a self-contained map page.

Usage: render.py [--repo PATH] [--out PATH]
Runs graph.py first when graph.json is missing or --fresh is given.
Prints a compact JSON summary; the agent never writes HTML.
"""
import argparse
import html
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "assets", "map-template.html")


def main():
    ap = argparse.ArgumentParser(description="Indy render")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--out")
    ap.add_argument("--fresh", action="store_true")
    args = ap.parse_args()
    repo = os.path.abspath(args.repo)
    graph_path = os.path.join(repo, ".indy", "graph.json")
    if args.fresh or not os.path.exists(graph_path):
        r = subprocess.run([sys.executable,
                            os.path.join(HERE, "graph.py"),
                            "--repo", repo],
                           capture_output=True, text=True)
        if r.returncode != 0 or '"error"' in r.stdout:
            print(r.stdout.strip() or
                  json.dumps({"error": r.stderr.strip() or "graph failed"}))
            return
    with open(graph_path) as fh:
        graph = json.load(fh)
    with open(TEMPLATE, encoding="utf-8") as fh:
        page = fh.read()
    page = page.replace("__REPO__", html.escape(graph.get("repo", "repo")))
    page = page.replace("__DATA__",
                        json.dumps(graph, separators=(",", ":"))
                        .replace("</script>", "<\\/script>"))
    out = args.out or os.path.join(repo, ".indy", "map.html")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(page)
    sys.path.insert(0, HERE)
    import graph as graph_mod
    md_path = os.path.join(repo, ".indy", "map.md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write(graph_mod.summary_md(graph))
    print(json.dumps({
        "map": os.path.relpath(out, repo),
        "map_text": ".indy/map.md",
        "modules": len(graph["nodes"]),
        "edges": len(graph["edges"]),
        "decisions": len(graph.get("decisions", [])),
        "from": graph.get("from"), "to": graph.get("to"),
    }, separators=(",", ":")))


if __name__ == "__main__":
    main()
