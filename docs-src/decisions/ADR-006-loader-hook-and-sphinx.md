---
status: proposed
status-note: drafted 2026-11-24 from the owner's answers; awaiting ratification
owner: dfoulks
kind: architecture
built: not started
proof: queued in TODO.md (the rst family and the loader registry)
supersedes: nothing
amends: nothing
consulted: "Claude Sonnet 5.5 (options and drafting)"
revisit-when: "a second consumer of register_loader (org-roam, or an rst or mystmd add-on) shows the signature is wrong; at 2.4 the hook leaves experimental"
---
# ADR-006 — A `register_loader` hook for non-markdown formats, and `[sphinx]` as its first user

## Decision

Release 2.3.1 adds `register_loader` to core: an add-on registers a format that is not markdown by giving its file
globs, a loader with the signature `load_adoc` already has, `(path, bundle, key, fmt) -> (title, meta, tags, chunks, link
targets)`, and an optional `lint` callable. Add-ons reach it through the existing entry-point group `bowerbird.formats`.
Core's own `skos` and `asciidoc` loaders stay where they are. The hook is documented as experimental until 2.4.

`bowerbird-mcp[sphinx]` is its first user: one module, `bowerbird_sphinx.py`, in the one wheel, with `format: sphinx`.
It reads reStructuredText (`.rst`) and MyST (`.md`), with no new dependency: headings by underline, one passage per
section, links from `:doc:`, `:ref:` and MyST `{doc}`, `toctree` entries counted as links, and lint for a link that points
nowhere. A format added this way gets the `asciidoc` tool tier.

## Context

ADR-002 rules a registry for formats and names `[sphinx]` among the extras; its Ask 1 (the registry's shape) is open and
`[sphinx]` is owed. `register_format` serves only the markdown family: a `Profile` is read as `markdown`. A non-markdown
format is hard-wired in core: `sync` dispatches `{"skos": load_skos, "asciidoc": load_adoc}.get(fmt, load_md)`, and
`source_files` and `FORMATS` list the formats by name, so an entry point cannot add one. `TODO.md` carries both the loader
registry and `[sphinx]`. (Question record `docs-src/prompts/2026-11-24-adr-sphinx-loader.md`, premises table.)

Q1: scope is reST and MyST. Q2: core's loaders are left alone. Q3: hand-parse, no dependency. Q5: release 2.3.1. Q6: lint
travels with the loader, as ADR-002 says. Q7: `toctree` entries are links. Q8: the hook is experimental until 2.4. Q4, the
name and whether rst gets a shared base like wikilinks, went to `TODO.md`: `format: sphinx` is the owner's own word, and a
`[rst]` base and a `[mystmd]` layer wait for a real project.

Drivers:
- A format that is not markdown must be addable without editing core (ADR-002).
- One wheel, no new dependency (ADR-002 amendment, "I hate dependency management").
- Smallest diff to tested code: skos and asciidoc dispatch must not change.
- Most Sphinx projects are reST, and a growing share is MyST: both need reading.

## Alternatives

### A `register_loader` hook, `[sphinx]` on it, core loaders untouched (chosen: it keeps ADR-002's rule that a tool's part lives in its add-on, and leaves tested core code alone)
- Good: org-roam and later formats use the same seam. No behaviour change for existing formats.
- Bad: two dispatch paths coexist (core's two, and the hook). The signature is untested by a second user, hence experimental.

### Move skos and asciidoc onto the hook too
- Good: one path, and core proves the hook.
- Bad: a refactor of `sync`, `source_files`, `FORMATS` and the tiers, on code with tests. Not chosen for 2.3.1.

### A built-in `rst` format in core, like asciidoc
- Good: no new API.
- Bad: core learns Sphinx's roles. Overruled: the specific part lives in the add-on.

### A MyST-only `[sphinx]` as a markdown `Profile`
- Good: about 45 lines, no hook.
- Bad: skips reST, which is most of Sphinx. Not chosen.

### Parse with docutils
- Good: an exact section tree.
- Bad: heavy, and it fails on Sphinx-only roles and directives unless stubbed. Not chosen (hand-parse).

### Release in 2.4.0 (the recommendation; overruled)
- Good: a new plugin API and format is a minor bump, and 2.3.1 was scoped as UI polish.
- Bad: waits. The owner chose 2.3.1.

### A shared `rst` base and `[sphinx]` as two add-ons now
- Good: the ADR-002 shape exactly.
- Bad: two format names before a second dialect has a user. Deferred to `TODO.md`.

## Consequences

- Core gains one small registry and a test that skos, asciidoc and markdown dispatch is unchanged.
- `[sphinx]` follows the shortcuts `load_adoc` has: `.. include::`, `literalinclude`, autodoc and glob `toctree` entries are not followed. Each gets a `shortcut:` comment.
- A plain rst folder under `format: sphinx` gets headings and passages and no role links.
- 2.3.1 grows beyond UI polish (it already holds the cross-repo `git` facts); `TODO.md` and the CHANGELOG say so.
- ADR-002's owed `[sphinx]` and its Ask 1 are answered here; its header changes when this is built, by amendment.

Steps, each with a test: (1) `register_loader` and its entry-point path, with a stub loader (test: a registered format is indexed, and skos, asciidoc and markdown dispatch are unchanged); (2) the reST reader (headings by underline, sections as passages); (3) links: roles, MyST `{doc}`, `toctree`; (4) the lint rule; (5) docs: `formats/sphinx.md`, `formats.md`, CHANGELOG, TODO.

## Asks left open

1. Whether the rst reader is a separate, reusable function in `bowerbird_sphinx.py` (defaulted: yes, one module, two functions).
2. Veto on the defaults in the record: loader signature, `bowerbird.formats`, the `asciidoc` tool tier, one wheel.

## History

- 2026-11-24: drafted from the owner's answers (record `docs-src/prompts/2026-11-24-adr-sphinx-loader.md`, 12 questions asked, 9 used). Not yet ratified.
