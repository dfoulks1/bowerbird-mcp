# Build prompt: `register_loader` and the `[sphinx]` add-on (ADR-006)

For an agent working in this repository. Drafted 2026-12-04 with Claude Sonnet 5.5; the owner has not reviewed it.

## Goal

Add `register_loader` to core, and `bowerbird_sphinx.py` as its first user, so `format: sphinx` indexes a Sphinx project (reStructuredText and MyST) for `passages`, `seal` and `lint`. Read `docs-src/decisions/ADR-006-loader-hook-and-sphinx.md` first. It is the decision. This prompt is the build.

## Before you start

- ADR-006 is `proposed`. If it is still not `accepted` when you begin, build on a branch and say so in your report. Do not ratify it (a person does).
- The ADR says release 2.3.1. That is out of date: 2.3.7 is shipped. Target **2.3.8** unless the owner says otherwise. Do not bump the version; the owner does.
- Read `load_adoc` (`bowerbird_mcp.py`, near line 2479). It is the template: `(p, b, key, fmt) -> (title, meta, tags, chunks, link targets)`, about 30 lines.
- Read the places a format is named: `FORMATS`, `ADOC_FILES`, `source_files`, `sync` (the `{"skos": ..., "asciidoc": ...}.get(fmt, load_md)` dispatch), `TIERS`, format detection near line 2784, and `load_plugins` with its `bowerbird.formats` entry-point group.

## Build

1. **Core: `register_loader(name, globs, loader, lint=None)`.** Keep it small.
   - A registry beside `PROFILES`, filled through the existing `bowerbird.formats` entry-point group.
   - `FORMATS`, `source_files` and `sync` consult it. skos and asciidoc dispatch must not change: leave them where they are.
   - A registered format gets the `asciidoc` tier (passages, seal, history). It is read-only: the bundle is never edited.
   - Document it as **experimental until 2.4**.
2. **`bowerbird_sphinx.py`**, one module in the one wheel, `format: sphinx`. No new dependency, hand-parsed.
   - reST (`.rst`): headings by underline (and overline), one passage per section, long sections cut as `chunks()` does.
   - MyST (`.md`): headings as Markdown; `{doc}` and `{ref}` roles.
   - Links from `:doc:`, `:ref:`, and `toctree` entries (each entry counts as a link; globs are not expanded).
   - `lint`: a link that points nowhere.
   - Strip comments (`.. comment` blocks, `<!-- -->`) from passages, as core now does for HTML comments.
3. **Packaging.** An extra `sphinx = []` in `pyproject.toml` (a switch, like `obsidian`), the module in the wheel list, the entry point under `bowerbird.formats`. Match how `bowerbird_obsidian` is registered. The wheel check in QA lists the add-on modules: update it.
4. **Shortcuts.** Not followed: `.. include::`, `literalinclude`, autodoc, glob `toctree` entries. Each gets a one-line `shortcut: <the limit>, <when to upgrade>` comment.

## Tests

In `test_bowerbird_mcp.py`, in the style of the existing ones:
- Dispatch for markdown, skos and asciidoc is unchanged.
- A small reST tree and a small MyST tree (made-up files in a temp folder): headings, passages, `:doc:` and toctree links, a broken link caught by `lint`.
- A plain `.rst` folder under `format: sphinx` gets passages and no role links.
- The `passages -O text` output of a hit from a `.rst` file.

## Docs

- A page `docs-src/formats/sphinx.md`, modeled on the shortest existing format page. State the shortcuts. Use the cited form for any fact; never the pre-2.3.4 one-span syntax.
- Add it to `mkdocs.yml`, the formats list in `docs-src/formats.md`, and `docs-src/getting-started.md` where formats are listed.
- `docs-src/tools.md` is generated: change the docstrings, then run `docs_tools.py`.
- `CHANGELOG.md`: one entry under the next version.
- Update ADR-006's `built:` line only through the `makeadr` skill (an amendment). Do not edit its ruled text.

## Stop at

- **Ratifying ADR-006.** A person does.
- **Sealing.** Never run `seal`, ratify, or `verify --attest`. The owner seals, in the modal or a terminal.
- **`tools/QA.sh`.** The owner runs it. Run narrow checks only: the new tests, `uvx ruff check`, `mypy` on the one file.
- **Commit and push.** Ask for the provenance trailer first (the exact string Claude Code is configured with) and whether a human reviews the docs.
- **`TODO.md`.** Tick the sphinx and loader-registry lines, and nothing else.

## Not in scope

An `rst` base shared with other dialects, `mystmd`, and org-roam: they wait in `TODO.md` for a real project. Moving skos and asciidoc onto the hook: not chosen in ADR-006.

## Report

Say what you built, which checks you ran and which you did not, and every shortcut. Name each tool or MCP server you called, and the model used.
