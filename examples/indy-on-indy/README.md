# Example: Indy digs its own repo

Generated Dec 28, 2026 by running Indy on `jeninmk/indy-code-archaeologist`
itself — no hand-editing. This is what you get when you ask your agent to
use the skill on any repo.

- [`tour.md`](tour.md) — from `/indy tour`: a beginner's ordered walk
  through the codebase, calm modules before hotspots, a first task per
  stop. Start here if you are new to a repo.
- [`map.md`](map.md) — the text-only system map from `/indy map`: every
  module with its size, age, hotspot score, and dependencies.
- [`map.html`](map.html) — the interactive version of the same map.
  Download it and open it in a browser: click a module for its story,
  drag the scrubber to replay the architecture growing over time.
- [`timeline.md`](timeline.md) — from `/indy timeline`: the repo's
  decision history, every claim cited to a commit.

A `/indy why` answer in chat looks like this (three lines, cited):

> `sleep(37)` came from a1b2c3d (2024-03-11, PR #482) to dodge a rate
> limit in the billing API (issue #479). The API raised its limit in
> 2025 (PR #910), so the reason no longer holds; safe to remove.

To regenerate these files against the latest history:

```bash
python3 skills/indy/scripts/dig.py --repo . --timeline
python3 skills/indy/scripts/graph.py --repo . --tour
python3 skills/indy/scripts/render.py --repo .
cp .indy/timeline.md .indy/map.md .indy/tour.md .indy/map.html \
   examples/indy-on-indy/
```
