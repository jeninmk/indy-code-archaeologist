# Indy JSON schema (version 1)

Every Indy script output carries `"schema": 1`. Consumers should check
it and refuse unknown major versions. Fields are additive within a
version; removals or renames bump the version.

## Common fields (all outputs)

- `schema` (int), `repo` (name), `commits` (count dug), `from` / `to`
  (oldest/newest commit dates, YYYY-MM-DD), `authors` (count), `mode`.
- `remote`, `shallow`, `note` appear when relevant; `cache` is the
  cache path unless `--no-cache`.

## Decision briefs

A brief is a cited commit summary: `sha` (10 chars), `date`, `by`
(author name), `what` (commit subject). Optional: `pr` (PR or MR
numbers), `issues`, `revert` (true), `why` (commit body excerpt,
only with `--deep` or for primary targets).

## dig.py modes

`summary`, `why`, `why-string`, `module`, `timeline`, `diff`, `since`,
`adr`.

- `why`: `target`, optional `lines` + `owners` + `main`, `touches`,
  `born`, `latest`, `history`, `reverts`, `changes_with`.
- `why-string`: `target`, `found`, `introduced`, `touches`.
- `module`: `target`, `born`, `latest`, `commits`, `authors`,
  `decisions`.
- `timeline`: `eras`, `decisions`, `modules_born`, `reverts`, `report`
  (path to `.indy/timeline.md`).
- `diff`: `base` (default: fork point from the default branch on a
  feature branch, else `HEAD~1`), `files_changed`, `files` (each:
  `file`, `touches`, `born`, `latest`, `decisions`, optional `reverts`
  + `warning`), `warnings`.
- `since`: `since`, `commits`, `decisions`, `areas`, `report`.
- `adr`: `written` (each: `adr`, `title`, `date`, `file`), `report`.

## graph.py outputs

`.indy/graph.json`: `schema`, `repo`, `from`, `to`, `depth`,
`nodes`, `edges`, `decisions`, `eras`.

Node: `id`, `files`, `lines`, `commits`, `born`, `latest`,
`decisions`, `external`, `churn`, `coupling`, `hotspot` (0-100),
`risk` (low|medium|high), `changes_with`, `authors`, `bus_factor`.
Module ids strip build-layout segments (`src/main/java` etc.), so a
Maven service is `auth-service`, not `auth-service/src/main`.

Edge: `from`, `to`, `w` (import count), `confidence`
(exact|alias|inferred; weakest link wins).

Modes: graph summary (stdout: `modules`, `edges`, `hotspots`),
`tour` (`stops`, `report`), `health` (`stale`, `orphans`, `cycles`,
`single_author_modules`; `--stale-days` sets the stale threshold,
default 180), `compare` (`modules_born`, `modules_died`, `edges_added`,
`edges_removed`, `modules_then`, `modules_now`).

## Cache

`.indy/cache.json`: `schema`, `head` (commit the cache is current to),
`commits`. Digging is incremental from the cached head when it is still
an ancestor of HEAD; after a rebase or amend, Indy falls back to a full
dig automatically.
