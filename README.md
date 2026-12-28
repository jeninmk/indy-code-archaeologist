# Indy — Code Archaeologist

*It belongs in a museum. Your codebase's history, dug up and mapped.*

[![skills.sh](https://skills.sh/b/jeninmk/indy-code-archaeologist)](https://skills.sh/jeninmk/indy-code-archaeologist)

![Indy demo: isometric layer map of a real codebase, zooming into a module](assets/demo.svg)

Indy is an AI agent skill that does code archaeology: it digs through git
history, pull requests, and issues to explain **why** code exists, writes a
cited **decision timeline** of how a codebase evolved, and draws an
interactive **system map** where every module carries its own history, with a
timeline scrubber that replays the architecture growing over time.

Line-level "why" tools exist. Structure maps exist. Indy is the combination:
architecture plus archaeology in one picture, every claim cited to a commit,
PR, or issue.

## Install

```bash
npx skills add jeninmk/indy-code-archaeologist --skill indy
```

Works with Claude Code, Codex, Cursor, and other agents that support the
open Agent Skills format. Requires git and Python 3 (standard library only,
nothing to pip install). The GitHub CLI (`gh`) and GitLab CLI (`glab`) are
optional and add PR/MR titles.

## Use

Short answers by default, every claim cited:

- `/indy why src/auth.ts:42` — why this code exists, in 3 cited lines.
- `/indy map` — interactive isometric HTML system diagram; click a module
  for its Story/Decisions/Deps, drag the scrubber through the repo's life.
  Also writes a text map (`.indy/map.md`) for screen readers and terminals.
- `/indy timeline` — the repo's eras and major decisions, cited.
- `/indy diff [base]` — the history a change touches before you review it;
  flags files that were reverted before. Base defaults to where your branch
  forked from the default branch (the whole PR), or `HEAD~1` on trunk.
- `/indy tour` — beginner onboarding path: entry points first, calm modules
  before hotspots, a first task per stop.
- `/indy since <date|tag>` — sprint report: what shipped in the window, in
  plain language for status updates.
- `/indy health` — stale modules, orphans nothing imports, dependency
  cycles, and single-author coverage risks.
- `/indy adr [n]` — draft architecture decision records from the top
  decisions, inference labeled as inference.
- `/indy compare <ref>` — modules and edges born and died since a ref.

Add `--deep` to any mode for the long version.

## New to reading code?

Indy doubles as a way to learn an unfamiliar codebase, no git expertise
needed. Five minutes:

1. **Take the tour.** Ask your agent: `use indy to tour this repo`. You
   get `.indy/tour.md` — an ordered walk that starts where the program
   starts (entry points), visits calm code before risky code, and gives
   you one safe first task per stop.
2. **Look at the map.** `use indy to map this repo`, then open
   `.indy/map.html` in a browser. Each block is a module; its height is
   how much work has happened there. Drag the timeline scrubber to watch
   the system grow from its first commit. (No display? `.indy/map.md` is
   the same map as plain text.)
3. **Ask why, in plain words.** `use indy to explain why src/auth.ts
   exists`. Every answer cites the commit, PR, or issue it came from —
   you can click through and read the real discussion.

Words Indy uses, translated: a **module** is a folder of related code; a
**dependency edge** means one module imports another; **born** is when a
module first appeared; **churn** is how often code changes; a **hotspot**
(0-100) is busy *and* heavily depended on — learn it before changing it;
**orphan** means nothing imports a module (maybe dead code); **stale**
means untouched for months; **era** is a chapter of the repo's history;
**bus factor 1** means only one person has ever worked there (a knowledge
risk, never a criticism). See [examples/](examples) for real output.

## How it works

- Bundled Python scripts do the digging deterministically: git log/blame,
  PR and issue references, revert and rename detection, noise filtering
  (formatters, mass renames), era detection, and import parsing for
  TypeScript/JavaScript, Python, Java, Go, and Rust.
- Scripts print one compact, capped JSON summary; full evidence is cached in
  `.indy/` so raw history never floods the agent's context. Token-cheap by design.
- The agent synthesizes the narrative from that evidence. Every claim cites a
  commit hash, PR, or issue; inference is labeled as inference.
- The map is a self-contained HTML file rendered from a template: no server,
  no CDN, works offline, easy to share.
- Read-only on your repo. Indy writes only to `.indy/` and never modifies code.
- Digging is incremental from `.indy/cache.json`, so repeat runs only mine
  new commits. Module hotspots (churn x coupling), co-change, ownership,
  and edge confidence (exact/alias/inferred) ride along in the graph.
- Every JSON output carries `"schema": 1`, documented in
  `skills/indy/references/schema.md`, so other skills can compose safely.

## Status

Milestones 1-4 (build, isometric map, publish on skills.sh and
agentskill.sh) and all four roadmap phases shipped Dec 21, 2026: diff
warnings, hotspots, tour, sprint reports, health, ownership, ADRs, compare,
edge confidence, incremental dig, GitLab support, versioned JSON schema,
and a text-only accessible map. Verified against real repositories
(including itself — see [examples/](examples)), with TypeScript, Java, Go,
and Rust fixtures in the test suite. See [PLAN.md](PLAN.md) and
[ROADMAP.md](ROADMAP.md).

## License

MIT
