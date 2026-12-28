# indy-code-archaeologist — decision timeline

Dug up by Indy, the code archaeologist. Every claim cites its commit.

## Era 1: 2026-12-18 to 2026-12-22

12 commits, 10 candidate decisions. Modules born: skills/indy, tests, tests/fixtures, assets.

- **2026-12-18** Indy milestone 2: visual system map with decision timelines (78bea81077)
  graph.py parses imports (TS/JS/Svelte, Python, Java, Go, Rust) into a
- **2026-12-18** Indy milestone 1: scaffold, SKILL.md, dig.py history mining (de643811f8)
  Skill /indy with why/module/timeline modes. Python 3 stdlib only,
- **2026-12-20** Indy milestone 3: eras and timeline polish (36b98f9d75)
  Era detection now splits a single long era into up to four phases at
- **2026-12-20** Fix SKILL.md: map mode is built, point agents at graph.py/render.py (b1403e73a1)
  Milestone 2 shipped the map scripts, but SKILL.md still carried the
- **2026-12-21** Readability: isometric layer map with Atlas panel (af7ae3f2ab)
  Rebuild map-template.html around the chosen Look D: codebase as
- **2026-12-21** Phase 4: incremental dig, GitLab, schema v1, accessibility (205eb2096a, PR #123)
  Digging reuses .indy/cache.json keyed by HEAD and only mines new
- **2026-12-21** Phase 3: ADR export, compare mode, edge confidence (9ed0c0ddc6)
  dig.py --adr [n] drafts architecture decision records into
- **2026-12-21** Phase 2: sprint report, health check, ownership (2a2f7e5465)
  dig.py --since <date|tag> writes a plain-language sprint report
- **2026-12-21** Phase 1: diff mode, hotspots, tour mode, roadmap (d966779f56)
  dig.py --diff [base] reports the history a change touches, warning
- **2026-12-21** Publish: README animated demo and skills.sh badge (73d97c8ee2)
  Animated SVG demo of the isometric layer map on a real codebase
