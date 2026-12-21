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
nothing to pip install). The GitHub CLI (`gh`) is optional and adds PR titles.

## Use

Three modes, short answers by default:

- `/indy why src/auth.ts:42` — why this code exists, in 3 cited lines.
- `/indy map` — interactive HTML system diagram; click a module for its
  decision timeline, drag the scrubber through the repo's life.
- `/indy timeline` — the repo's eras and major decisions, cited.

Add `--deep` to any mode for the long version.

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
- Outputs (`.indy/graph.json`, timeline JSON) are stable formats other skills
  can build on.

## Status

Milestones 1-4 done (readability redesign and publish included): `dig.py` (history mining, `why`/`timeline` modes),
`graph.py` (module dependency graph joined with history), and `render.py`
(isometric layer map (zoom into each area, Atlas Story/Decisions/Deps panel, era scrubber); era detection with a cited `.indy/timeline.md` report),
verified against a real repository. See [PLAN.md](PLAN.md).

## License

MIT
