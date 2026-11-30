# Question record: ADR-006, a loader hook and the `[sphinx]` add-on

Mode: new. Questions: 12. Topic (owner's pick): loader hook + `[sphinx]` add-on. Status: round 1 pending.

## Premises (checked 2026-11-24)

| Premise | Check | Result |
|---|---|---|
| Next ADR number is 006 | `docs-src/decisions/` holds ADR-001 to 005; `git log --all -S'ADR-006'` | free |
| ADR-002 already rules a loader registry and names `[sphinx]` | `ADR-002-format-plugins.md` Decision, "Extras" | yes; built `partial`, owed "org-roam and sphinx extras"; Ask 1 (registry shape) still open |
| `register_format` covers markdown-family formats only | `bowerbird_mcp.py` `Profile`, `register_format` | yes; a profile is read as `markdown` |
| Non-markdown loaders are hard-wired in core | `sync`: `{"skos": load_skos, "asciidoc": load_adoc}.get(fmt, load_md)`; `source_files`: `SKOS_FILES`, `ADOC_FILES`; `FORMATS` tuple | yes; entry points cannot add one |
| `load_adoc` is the template for a loader | returns `(title, meta, tags, chunks, links)`; about 30 lines | yes |
| TODO.md queues it | `TODO.md` lines 60 to 64 | yes |

## Defaulted (mechanism with one plain answer; `veto:` to change)

| Item | Default | Why |
|---|---|---|
| Loader signature | the one `load_adoc` has: `(p, b, key, fmt) -> (title, meta, tags, chunks, link targets)` | every loader already has it |
| Discovery | the existing entry-point group `bowerbird.formats`; the add-on's `register(bb)` calls `bb.register_loader(...)` | ADR-002 |
| Tool tier for a loader format | the `asciidoc` tier (passages, reindex, seal, history) | same kind of read-only index |
| Packaging | module `bowerbird_sphinx.py` in the one wheel; extra `[sphinx]` a switch | ADR-002 amendment, one package |
| Where this record lives | `docs-src/prompts/` | ADR-001 and 002 records are there; `docs/bbq` does not exist |
| Landing | file only until the owner picks; no commit, no PR | CLAUDE.md: confirm the trailer before any commit |

veto: any line above.

## Round 1

- Q1 scope: **reST and MyST** (recommended; owner chose).
- Q2 retrofit: **hook only, leave core's skos and asciidoc alone** (recommended; owner chose).
- Q3 parser: **hand-parse, no dependency** (recommended; owner chose).
- Q4 name: owner asked back: "are there other formats that use rst or MyST, i.e. should they get the same treatment wikilinks did?" Answered in the round 2 lead-in; Q4 re-asked; owner asked again whether other dialects exist. Searched: docutils (base; Pelican, Nikola, plain rst), Sphinx (roles, toctree), MyST in two engines (myst-parser inside Sphinx/Docutils; mystmd, a separate JS tool), Jupyter Book (Sphinx, or mystmd). Not checked: how far mystmd's links differ. Q4 re-asked a second time with a base-plus-layer option.
- Q4 outcome: owner said "put this in the todo please": the rst base, mystmd and the dialects went to `TODO.md` (the rst family entry). Format name `sphinx` is the owner's own word (`bowerbird-mcp[sphinx]`). **Owed:** whether the rst reader is split into a reusable function; defaulted to yes, one module, two functions.

## Round 2

- Q5 release: **2.3.1** (owner chose over the recommended 2.4.0). Note for the ADR: 2.3.1 already carries the cross-repo `git` facts; TODO.md scoped 2.3.1 as UI polish.
- Q6 lint: **yes, an optional `lint` callable** (recommended; owner chose).
- Q7 toctree: **entries count as links** (recommended; owner chose). Globs not expanded.

## Round 3

- Q8 stability: **`register_loader` experimental until 2.4** (recommended; owner chose).
- Q9 anything to protect or avoid: **nothing more**.
