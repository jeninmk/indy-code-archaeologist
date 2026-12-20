# Era detection and decision scoring

Loaded on demand by the indy skill. The dig script implements these rules;
this file documents them so the agent can explain or override a result.

## Decisions

A commit is a candidate decision when it is not noise and scores above zero:

- Merge commit landing a PR: +3
- Revert: +3
- Closes/fixes an issue: +2
- Subject contains a decision verb (add, replace, migrate, rewrite, remove,
  switch, adopt, redesign, refactor, fix, implement, launch): +1
- Churn over 500 lines: +2; over 150 lines: +1
- Commit body over 200 characters (someone explained why): +1

Noise (score forced negative): subjects starting with chore/style/format/
lint/bump/deps/version/release/rename/move/typo/docs/ci/build.

Timeline mode returns the top-scoring decisions (default cap 25), in
chronological order. Prefer naming eras from the decisions inside them
("the collector era"), always with date ranges and citations.

## Eras

History is split at quiet gaps longer than 45 days. Eras with fewer than
3 commits merge into the previous era. A single era spanning more than
21 days (young or continuously active repo) is split into up to four
phases at its largest internal gaps, at least 2 quiet days and 3 commits
per phase, so the story still has chapters. Each era reports its commit
count, decision count, modules born inside it, and its top 3 decisions;
name the era from that evidence and cite it.

Timeline mode also writes `.indy/timeline.md`: every picked decision
grouped by era, cited by commit, PR, and issue. The map page shows the
same eras as clickable bands above the scrubber.
