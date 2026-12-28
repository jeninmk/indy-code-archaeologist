# Indy — Code Archaeologist: Build Plan

Repo: `jeninmk/indy-code-archaeologist` · Skill name: `indy` · Commands: `/indy why`, `/indy map`, `/indy timeline`
Tagline: "It belongs in a museum. Your codebase's history, dug up and mapped."

## What it is

A public AI agent skill with two halves:
1. **Decision timeline** — digs git history, PRs, and issues; writes the story of why the codebase is the way it is, every claim cited (commit hash / PR / issue).
2. **System map** — interactive visual diagram of the codebase where each module carries its own timeline; a scrubber across the top replays the architecture growing over time, with major decisions pinned as markers.

Differentiator (verified Dec 18, 2026): line-level "why" skills exist (git-why, code-archaeology, git-archaeology-mcp) and structure maps exist (GitDiagram, CodeScene, import-graph tools; CodeSee acquired/gone, Sourcetrail archived), but no installable skill combines an interactive architecture map with per-module decision timelines.

## Design constraints (Jojo, Dec 18)

- Public skill for sharing; not tied to Jojo's stack.
- Widely used, token-efficient: Python 3 standard library only, zero pip installs.
- Composes with other skills: standard SKILL.md, read-only on the repo, structured JSON output, graceful degradation.
- Short, quick, easy replies, never dragged out: verdict first, ~10-line default cap, detail in generated files.

## Token budget design

The script language barely matters; what the agent must read does.

- Scripts write full evidence to a cache file (`.indy/cache.json` in the target repo, gitignored by suggestion) that the agent never reads whole.
- Scripts print only capped, compact JSON summaries to stdout: short keys, hard caps (max 25 decisions, max 40 modules by default), no raw git log dumps.
- `SKILL.md` stays ~120 lines: workflow + output contract only. Deep rules live in `references/` and load on demand (progressive disclosure).
- The HTML map is a bundled template; the agent fills a small JSON blob, `render.py` produces the page. The agent never writes HTML.
- Repeat runs reuse the cache and only dig new commits since the last dig (incremental).

## Repo structure

```
indy-code-archaeologist/
├── README.md                  # one-liner, install command, demo screenshot/GIF, modes
├── LICENSE                    # MIT
├── skills/
│   └── indy/
│       ├── SKILL.md           # ~120 lines: triggers, workflow, output contract
│       ├── scripts/
│       │   ├── dig.py         # git/PR/issue mining -> cache + compact summary
│       │   ├── graph.py       # import parsing -> module dependency graph JSON
│       │   └── render.py      # template + JSON -> self-contained HTML map
│       ├── references/
│       │   ├── eras.md        # era/decision detection rules (loaded on demand)
│       │   └── languages.md   # import-parsing rules per language
│       └── assets/
│           └── map-template.html  # interactive map + timeline scrubber (vanilla JS, no CDN)
├── examples/
│   └── indy-on-indy/          # demo output: Indy run on its own repo
└── tests/
    ├── test_dig.py            # synthetic-repo tests, standalone or pytest
    └── fixtures/              # tiny known repos: TS, Java, Go, Rust
```

Install: `npx skills add jeninmk/indy-code-archaeologist --skill indy` (also `gh skill install`). Works in Claude Code, Codex, Cursor via the open Agent Skills format.

## Modes

Started as three (`why`, `map`, `timeline`); the roadmap phases added
`diff`, `tour`, `since`, `health`, `adr`, and `compare` — all under the
same output contract. `--deep` on any mode for the long version; default
is fast.

- `/indy why <file[:line] | module | string>` — why this exists. Default reply: 3 lines (what introduced it, the PR/issue, whether the reason still holds).
- `/indy map` — generates the interactive HTML system map with per-module timelines + scrubber. Reply: one-line summary + file path.
- `/indy timeline` — decision history as text (eras, major decisions, cited). Reply: top ~8 decisions; full report written to `docs/archaeology/timeline.md` (or `.indy/timeline.md`).
- `--deep` flag on any mode for the long version. Default is fast.

## Scripts

### dig.py (history mining)
- Inputs: repo path, optional target (file/module/string), `--since <sha>` for incremental.
- Runs read-only git only: `log`, `blame -w -C -C`, `show`, `diff-tree`; follows renames; detects reverts; extracts PR/issue references from commit messages (`#123`, `Merge pull request #N`, issue URLs).
- If `gh` CLI is available and the remote is GitHub, enriches top decisions with PR titles/bodies and linked issues (capped, e.g. 25 PRs). Without `gh`, works from git alone and reports that in one line.
- Filters noise: formatter sweeps, mass renames, version bumps tagged `noise` and excluded from decisions.
- Detects era boundaries: churn spikes, module births/deaths, long quiet periods, big-merge clusters.
- Output: full evidence to cache; compact summary JSON to stdout (eras, candidate decisions with citations, module birth/last-touch dates, hotspots).
- Failure modes return clear JSON, never crash: shallow clone, empty repo, binary files, uncommitted lines.

### graph.py (system map data)
- Parses imports with regex/AST-lite per language: TypeScript/JavaScript, Python, Java, Go, Rust (v1). No external parsers.
- Builds module-level graph (folder/package granularity by default; file level on drill-down), resolves relative imports, marks external dependencies as boundary nodes.
- Joins graph nodes with dig.py module history: born date, decision count, last major decision, churn.
- Output: compact graph JSON (nodes, edges, per-node timeline summary).

### render.py (map page)
- Fills `map-template.html` with graph + timeline JSON; outputs one self-contained HTML file (no CDN, works offline, shareable).
- Map UI: clickable modules, side panel with that module's decision timeline, top timeline scrubber that shows/hides modules by birth date and pins major decisions, era bands.
- Also emits a Mermaid diagram export for people who want it in docs/PRs.

## SKILL.md outline (~120 lines)

- Frontmatter: `name: indy`, description that triggers only on history/architecture questions ("why does this code exist", "map this codebase", "how did this system evolve", onboarding to an unfamiliar repo) and explicitly not on writing/fixing code.
- Workflow per mode: run script, read compact summary, synthesize, answer.
- Evidence rule: every claim cites a commit hash, PR, or issue; inference labeled as inference; describe decisions, not people.
- Output contract: verdict first; no preamble; default ≤10 lines; detail in files; one-line degradation notices.
- Composability notes: read-only; writes only to `.indy/` (and timeline report where asked); JSON outputs documented for other skills; never assumes other skills exist.

## MVP milestones

1. **Scaffold + dig.py v1** — repo, SKILL.md skeleton, history mining with citations, `/indy why` working end to end on Bias.
2. **graph.py + render.py v1** — module graph for TS/Python, static interactive map with click-for-timeline, `/indy map`.
3. **Timeline scrubber + eras** — agent-written era narrative, decision pins, `/indy timeline`.
4. **Polish + publish** — README with demo GIF (Bias map), tests on fixture repos, Java/Go/Rust import parsing, `npx skills add` verified in Claude Code + Codex, submit to skill directories.

## Demo and proof

Run Indy on `jeninmk/Bias` first: Jojo knows its real history (collectors, redesign PRs, loader saga), so the timeline's accuracy is verifiable. The generated map becomes the README hero image and a portfolio link.

## Open questions — resolved Dec 21, 2026

- Cache location: `.indy/` in the target repo, with a suggested
  .gitignore line. Incremental from the cached head; falls back to a full
  dig after rebase/amend.
- Era naming: agent-named from era evidence (top decisions, modules
  born), always with date ranges and citations; names labeled inference.
- `/indy why` stays self-contained; composability is via the versioned
  JSON outputs (schema v1), not skill dependencies.

## Readability milestone — resolved Dec 21, 2026

Draft rounds A/B/C then B1 Globe / B2 Circuit / B3 Orbit (looks in
~/workspace/your_files/indy/looks/) converged on Look D: the shipped
isometric layer map with the Atlas tabbed panel (Story/Decisions/Deps),
era bands, and decision pins over a timeline scrubber. Later hardened:
`.indy/map.md` text-only equivalent for accessibility, edge confidence
labels, and hotspot sizing.
