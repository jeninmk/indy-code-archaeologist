# Indy JSON schema (version 1)

Every Indy script output carries `"schema": 1`. Consumers should check
it and refuse unknown major versions. Fields are additive within a
version; removals or renames bump the version.

## dig.py outputs
Common: `schema`, `repo`, `commits`, `from`, `to`, `mode`, `cache`.
Decision briefs: `date`, `sha` (10 chars), `subject`, `author`,
`pr` (PR or MR numbers), `issues`, `score`. Modes: summary, why,
why-string, module, timeline, diff, since, adr.

## graph.py outputs
`.indy/graph.json`: `schema`, `repo`, `from`, `to`, `depth`,
`nodes`, `edges`, `decisions`, `eras`, `hotspots`.
Node: `id`, `files`, `lines`, `commits`, `born`, `latest`,
`decisions`, `external`, `churn`, `coupling`, `hotspot` (0-100),
`risk` (low|medium|high), `changes_with`, `authors`, `bus_factor`.
Edge: `from`, `to`, `w` (import count), `confidence`
(exact|alias|inferred; weakest link wins).
Modes: graph summary, tour, health, compare.

## Cache
`.indy/cache.json`: `schema`, `head` (commit the cache is current to),
`commits`. Digging is incremental from the cached head.
