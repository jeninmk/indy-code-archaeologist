# Indy roadmap — who it serves and what to build next

Written Dec 21, 2026, after milestone 4 (publish). Indy today: three modes
(`why`, `map`, `timeline`), cited evidence, era detection, isometric layer
map with Atlas panel, token-cheap JSON, read-only.

## The four users

### 1. Software developer (mid-level, shipping features)
Needs: change code without breaking the reason it exists; review PRs fast;
estimate blast radius before touching a module.
Responsibilities: deliver features, fix bugs, review teammates' work.
How Indy helps today: `/indy why` before deleting or rewriting something
weird; map Deps tab for blast radius; timeline for "when did this change".
Gaps: no diff-aware mode ("what history does this PR touch?"), no
"who/what changes with this file" co-change view in the answer, no
hotspot warning (high churn + high coupling = risky to touch).

### 2. Scrum master / delivery lead
Needs: standups, sprint reviews, retros, stakeholder updates; evidence of
what actually shipped versus what was planned; spotting stalled areas.
Responsibilities: ceremonies, removing blockers, reporting progress.
How Indy helps today: timeline eras read like a release story; decision
pins show when big things landed.
Gaps: no date-range mode ("what shipped in the last sprint?"), no
per-author or per-team activity summary, no export shaped for a status
update (short markdown, no jargon), no stale-module report (untouched
areas that may be blocked or abandoned).

### 3. Engineering lead / architect
Needs: architecture decisions with receipts; onboarding senior hires;
tech-debt and migration planning; due diligence on an unfamiliar repo.
Responsibilities: technical direction, ADRs, risk, hiring, roadmap input.
How Indy helps today: map plus eras is an architecture review in one page;
every claim cited, inference labeled.
Gaps: no ADR export (decision records drafted from history), no
dependency-risk view (cycles, god modules, orphaned code), no comparison
mode (repo at two points in time, or two repos), no ownership map
(CODEOWNERS-style, from authorship) for review routing.

### 4. Beginner developer / new joiner
Needs: a mental model fast; vocabulary of the codebase; safe first tasks;
confidence to ask better questions.
Responsibilities: ramp up, small PRs, learn the stack.
How Indy helps today: map layers give the shape; Story tab explains a
module in plain language; short cited answers beat a 400-line README.
Gaps: no guided tour mode (ordered path through modules, easiest first),
no glossary extraction (domain terms from identifiers and commits), no
"good first issue" signals (small, well-tested, low-coupling modules),
answers assume git fluency.

## Cross-cutting gaps
- Performance on big repos: full-history dig every run; cache exists but
  incremental dig (`--since`) is not wired.
- Accuracy: import parsing is regex-based; dynamic imports, barrels, and
  monorepos with workspaces can mislead. No confidence labels on edges.
- Trust: no fixture test suite across languages; no versioned JSON schema
  documented for other skills.
- Reach: GitHub only for PR enrichment; GitLab/Bitbucket users get less.
- Accessibility: map is visual-first; no text-only equivalent of the map
  for screen readers or terminal-only agents.

## Plan

### Phase 1 — shipped Dec 21, 2026 — Daily-driver depth (developer + beginner)
1. `why --diff` / PR mode: given a branch or PR, list the decisions and
   history the change touches; flag reverts and prior fixes in the area.
2. Co-change + hotspot score per module in graph JSON and Deps tab
   (churn x coupling), with a one-line risk note.
3. `tour` mode: ordered onboarding path (entry points first, low-coupling
   before god modules), each stop with a 2-line story and a suggested
   first task. Writes `.indy/tour.md`.
Acceptance: each mode answers in the existing output contract; Bias and
Indy repos as fixtures; tests for scoring and tour ordering.

### Phase 2 — shipped Dec 21, 2026 — Team reporting (scrum master + lead)
4. `since <date|tag>` mode: shipped decisions in a window, grouped by
   era/module, exportable as plain-language status markdown.
5. Stale and orphan report: modules untouched for N months, modules
   nothing imports, cycles. One screen, cited.
6. Ownership map from authorship (top authors per module, bus-factor
   flag when one author owns >80% of recent commits). Decisions not
   people still applies: report coverage, never blame.
Acceptance: a sprint report generated from Bias history reads correctly
against the real PR list; ownership numbers reproducible from git log.

### Phase 3 — shipped Dec 21, 2026 — Architecture receipts (lead)
7. ADR export: draft architecture decision records from top decisions
   (context from commit/PR text, status inferred and labeled).
8. Compare mode: map/timeline diff between two refs (modules born/died,
   edges added, era boundary crossed).
9. Edge confidence: mark parsed imports exact vs inferred (alias/barrel),
   surface in Deps tab; monorepo workspace awareness.
Acceptance: ADR drafts need only human editing, not fact-checking;
compare on Bias Nov 23 vs Dec 18 shows the re-platform honestly.

### Phase 4 — shipped Dec 21, 2026 — Scale and trust (everyone)
10. Incremental dig with `--since <sha>` using the cache; target under
    5 seconds on a 10k-commit repo for repeat runs.
11. GitLab merge-request enrichment parity with GitHub PRs.
12. Documented, versioned JSON schema for graph/timeline outputs;
    fixture tests per language; text-only map summary for accessibility.
Acceptance: CI-style test run green; schema doc linked from SKILL.md;
a second agent skill can consume graph.json without reading Indy source.

## Non-goals
- Writing or fixing code (Indy explains; other skills edit).
- People analytics or performance scoring.
- Replacing ADRs, docs, or code review; Indy drafts and cites, humans decide.
