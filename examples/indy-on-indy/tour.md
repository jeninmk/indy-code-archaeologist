# indy-code-archaeologist — Indy tour

A first walk through the codebase: where users enter, then calm ground before hotspots. Every stop cites its history.

How to read a stop: *born* is when the module first appeared in git; *hotspot* (0-100) mixes how often the code changes with how much other code depends on it — a high number means 'understand this before you touch it'; *risk* is just the hotspot as low/medium/high. Nothing here judges any person, only code.

## Stop 1: tests/fixtures/rust

2 files, 6 lines, born 2026-12-21, hotspot 6 (low risk).
Born in: Phase 4: incremental dig, GitLab, schema v1, accessibility (205eb2096a, 2026-12-21).
First task: Safe first change: small, low-coupling ground.

## Stop 2: tests/fixtures/ts

2 files, 6 lines, born 2026-12-21, hotspot 6 (low risk).
Born in: Phase 4: incremental dig, GitLab, schema v1, accessibility (205eb2096a, 2026-12-21).
First task: Safe first change: small, low-coupling ground.

## Stop 3: tests/fixtures/go

2 files, 7 lines, born 2026-12-21, hotspot 7 (low risk).
Born in: Phase 4: incremental dig, GitLab, schema v1, accessibility (205eb2096a, 2026-12-21).
First task: Safe first change: small, low-coupling ground.

## Stop 4: tests/fixtures/java

2 files, 8 lines, born 2026-12-21, hotspot 7 (low risk).
Born in: Phase 4: incremental dig, GitLab, schema v1, accessibility (205eb2096a, 2026-12-21).
First task: Safe first change: small, low-coupling ground.

## Stop 5: tests

1 file, 250 lines, born 2026-12-18, hotspot 45 (medium risk).
Born in: Indy milestone 2: visual system map with decision timelines (78bea81077, 2026-12-18).
First task: Safe first change: small, low-coupling ground.

## Stop 6: skills/indy/scripts

3 files, 1253 lines, born 2026-12-18, hotspot 100 (high risk).
Born in: Indy milestone 2: visual system map with decision timelines (78bea81077, 2026-12-18).
First task: Read it and trace one request through it.
