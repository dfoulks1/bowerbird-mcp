---
title: Fact Test
tags: []
---

# Fact Test
[Your tool list and schemas show what is offered](#fact.11)

## A page that watches its own claims

**url.** The ASF's own words, fetched when a check runs: a contributor stays responsible for what they submit, AI-assisted or not.

[they are responsible for disclosing any copyrighted materials in submitted contributions that are not their original creation](#fact.2)

**file.** One line of code, pinned by number. If someone moves it, the fact drifts and you re-point it.

[VERSION = "2.3.5"](#fact.3)

**key.** A value at a path in a TOML file: no line numbers to rot.

[The package on disk is version 2.3.5](#fact.4)

**key, again, in YAML.** A switch in this collection's own config.

[Several people can seal one file here, because seal.extensions is on](#fact.5)

**git.** A tag is a promise about history. If it moves, this drifts.

[Release 2.3.0 is a tagged commit, and the tag stays where it is](#fact.6)

**git, a file at a revision.** The release steps as they stood at 2.2.0.

[The 2.2.0 release prompt is frozen at its tag](#fact.7)

**until.** A claim with a sell-by date. After it passes the fact drifts and asks to be rewritten, not renewed.

[This scratch page is for testing facts and can be deleted once 2.3.2 ships](#fact.8)

**manual.** What no machine can read. A person is asked; an agent's run skips it.

[Only the owner runs tools/qa.py; an agent never does](#fact.9)

**script.** A command declared in the root `bower.yaml`, run with no shell. Here: the newest tag reachable from `main`.

[v2.3.3](#fact.10)

## Works cited

~~~yaml fact
- id: 2
  kind: url
  source: https://www.apache.org/legal/generative-tooling.html
  by: claude
  tags:
  - asf
  - policy
  stale_after: 30
  last_checked: 2026-12-02
- id: 3
  kind: file
  source: ../../bowerbird_mcp.py#L642
  note: the release number lives here and in pyproject.toml; a test keeps them equal
  last_checked: 2026-12-02
- id: 4
  kind: key
  source: ../../pyproject.toml project.version
  confidence: high
  last_checked: 2026-12-02
- id: 5
  kind: key
  source: ../../bower.yaml seal.extensions
  last_checked: 2026-12-02
- id: 6
  kind: git
  source: tag v2.3.0
  last_checked: 2026-12-02
- id: 7
  kind: git
  source: file v2.2.0 docs-src/prompts/02-release-2.2.0.md
  as_of: '2026-11-23'
  last_checked: 2026-12-02
- id: 8
  kind: until
  source: '2026-12-31'
  last_checked: 2026-12-02
- id: 9
  kind: manual
  source: owner
  by: dfoulks
  stale_after: 90
- id: 10
  kind: script
  source: newtag
  last_checked: 2026-12-02
- id: 11
  kind: internal
  source: docs-src/agents.md
  last_checked: 2026-12-02
~~~
