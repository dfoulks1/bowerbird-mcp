---
title: Fact Test
tags: []
---

# Fact Test
[fact.internal]{last_checked: 2026-11-30}(docs-src/agents.md)tool list shows what this server offers, and each tool's schema gives its arguments[fact.end]

## A page that watches its own claims

**url.** The ASF's own words, fetched when a check runs: a contributor stays responsible for what they submit, AI-assisted or not.

[fact.url]{id: 2, by: claude, tags: [asf, policy], stale_after: 30, last_checked: 2026-11-30}(https://www.apache.org/legal/generative-tooling.html)they are responsible for disclosing any copyrighted materials in submitted contributions that are not their original creation[fact.end]

**file.** One line of code, pinned by number. If someone moves it, the fact drifts and you re-point it.

[fact.file]{id: 3, note: "the release number lives here and in pyproject.toml; a test keeps them equal", last_checked: 2026-11-30}(../../bowerbird_mcp.py#L642)VERSION = "2.3.2"[fact.end]

**key.** A value at a path in a TOML file: no line numbers to rot.

[fact.key]{id: 4, confidence: high, last_checked: 2026-11-30}(../../pyproject.toml project.version)The package on disk is version 2.3.2[fact.end]

**key, again, in YAML.** A switch in this collection's own config.

[fact.key]{id: 5, last_checked: 2026-11-30}(../../bower.yaml seal.extensions)Several people can seal one file here, because seal.extensions is on[fact.end]

**git.** A tag is a promise about history. If it moves, this drifts.

[fact.git]{id: 6, last_checked: 2026-11-30}(tag v2.3.0)Release 2.3.0 is a tagged commit, and the tag stays where it is[fact.end]

**git, a file at a revision.** The release steps as they stood at 2.2.0.

[fact.git]{id: 7, as_of: 2026-11-23, last_checked: 2026-11-30}(file v2.2.0 docs-src/prompts/02-release-2.2.0.md)The 2.2.0 release prompt is frozen at its tag[fact.end]

**until.** A claim with a sell-by date. After it passes the fact drifts and asks to be rewritten, not renewed.

[fact.until]{id: 8, last_checked: 2026-11-30}(2026-12-31)This scratch page is for testing facts and can be deleted once 2.3.2 ships[fact.end]

**manual.** What no machine can read. A person is asked; an agent's run skips it.

[fact.manual]{id: 9, by: dfoulks, stale_after: 90}(owner)Only the owner runs tools/qa.py; an agent never does[fact.end]

**script.** A command declared in the root `bower.yaml`, run with no shell. Here: the newest tag reachable from `main`.

[fact.script]{id: 10, last_checked: 2026-11-30}(newtag)v2.3.0[fact.end]
