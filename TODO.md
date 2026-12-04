# TODO

Only what is open. What is done is in `CHANGELOG.md`.

## For 2.3.5

* Time `serve` on a real large collection. Measured only on a synthetic 2,000-page one: first request 5.9 s before the backlink fix, 1.9 s after, 0.24 s with `serve --index`; a page view 9.5 s to 0.1 s.
* Click through `serve` in a browser (only tested over HTTP): the cited form's claim link and the Facts list, the Check button on a fact card, "Check facts" in the ⚙ menu, the plan page for a `url` fact, the drift banner.
* Check in a browser that a fact's metadata (`{...}`) is hidden in the text and shown only in the Facts tab.
* `tools/tour.py`: `--auto` is tested; the prompts, your seal step and the `serve` chapter are not. Decide where it is linked (nothing links it yet).
* Not timed: `ask()` and the facts renderer. Highlighting big code files is slow (see Troubleshooting); consider a size cap below 512 KB (`MAXSIZE`, `bowerbird_serve.py`).
* Checking a whole bower from `serve` is left out on purpose: `factcheck` on the command line does it.

## Needs a person or a real environment

- [ ] Each format against a real vault (Obsidian, Foam, Dendron, Logseq). Only made-up collections have been tested (each format's page says which); the rules came from each tool's
      documentation, read second-hand, and the unconfirmed ones are listed on the page (case rules, duplicate names, what a tool does with links in code).
- [ ] A real MCP call for an `mcp` fact (it needs a `.mcp.json` and a server); every other kind has run for real.

## Later

### Facts

- [ ] ADR-004 follow-ups: flip `okf.records` to `files` in 3.0 with a warning before; decide whether `okf import` runs by itself when a bundle ships; a test of `okf export` into a `files` collection and of the serve seal dialog on an OKF concept in `files` mode.
- [ ] Fact kinds nobody has asked for yet: scoped claims, and a quote to watch for paraphrases.
- [ ] Semantic mode passes a contradiction (a paraphrase scores 0.62 to 0.80, a swapped noun 0.65 to 0.80, so the score cannot tell them apart): require numbers and proper nouns to appear verbatim, or a second check.
- [ ] A captcha or login page with a lot of text still reads as a drift; only a redirect to another host and a page with almost no words are called an error.
- [ ] `okf import` gives a block fact of kind `file`, `key` and the rest the resource `<kind>:<source>`; decide what OKF readers should see for them.
- [ ] Fact badge sizes: S is a bare check mark in the badge, M adds the date (`✓ 2026-12-02`), L is `checked 2026-12-02 (same value)` for when the value match matters. One setting, rendered by `bowerbird_badge` (and the `serve` copy until the two renderers merge).

### Seals

Everything optional about sealing belongs to the `seal-extensions` add-on (`bowerbird_seal_extensions.py`, in the one package), each feature off by default and switched on under `seal:` in `bower.yaml`; plain seals work unchanged
without it. Built there: several signers, a quorum and `seal.count`.

- [ ] **Seal count, what is left.** `seal.count` is built (`list`, `passages`, search rank, `seal check`'s `most_sealed`). Left: show N in the `serve` tree, and rank a search by it for OKF (an OKF concept's count is shown, from its frontmatter seals, but only ledger seals move a search rank).
- [ ] **Does a quorum gate an ADR's `accepted`?** Check it. If not, ratifying at N people is the one real gap (this replaces the vote tally: no object or abstain).
- [ ] **Multi-seal lock** (with the `rtc` branch, v3). A locked file with several sealers: unlocking asks each sealer to break their own seal, each break a ledger entry, and a ledgered owner override covers a departed sealer. Locks and `hooks/lock_guard.py` already stop writes (agents included); this is only the N-person unlock. Builds on the `rtc` branch, which stays off `main` until you say.

### Formats

- [ ] Format add-ons, what is read but not followed (take one when a real vault needs it): links inside Obsidian `.canvas` and `.base` files; Dendron schemas and wildcard and
      range references; Logseq `{{query}}` and `config.edn` keys other than the file name format and the journal title format; the Logseq database version.
- [ ] Other markups, each its own loader and extra: `[org-roam]` (org-mode, ID links) and `[sphinx]` (reStructuredText, `:ref:`, toctrees). They are not profiles of
      markdown, so they need the loader registry below.
- [ ] The rst family, past `[sphinx]`: Docutils rst is the shared base (plain rst repos, `README.rst`, Pelican, Nikola); Sphinx adds roles and `toctree`; MyST runs on two engines, myst-parser (inside Sphinx, covered by `[sphinx]`)
      and mystmd (a separate JS tool, its own dialect, unchecked: how far its links differ). Split a `[rst]` base from `[sphinx]` and add `[mystmd]` when a real project needs one (ADR-006, Q4).
- [ ] A loader registry (`sync` dispatches `load_md`, `load_skos` and `load_adoc` by format; a seventh format is the time). The registry for the markdown family
      (`register_format`, `bowerbird.formats`) is done; this one is for formats that are not markdown.
- [ ] `[gollum]`, GitHub wiki repos, as a candidate add-on: the label comes before the pipe (`[[label|Page]]`) and page names turn spaces into dashes. From memory, unchecked: read the Gollum docs first.
      The base keeps label-after-pipe (`[[Note|label]]`) as its default; label-first stays a per-format setting (`alias_first`), not auto-detected.

### Other

- [ ] Search for a generated site: `passages --index export=search-index.json` writes every passage (file, heading, text, `status`, trust `tier`, stale) as JSON,
      and the theme loads it with a client-side library (MiniSearch or lunr), badging each result by tier. Keyword only; the generator maps file and
      heading to a URL. The stock MkDocs `search` plugin is the zero-code alternative, without tiers.
- [ ] Badges: Hugo, Jekyll and Pelican snippets that call `badge -O html` at build (untried: wants a real site), and the MkDocs hook and `serve` drawing theirs from `bowerbird_badge` (two renderers today). Live badge URLs belong to bowerbird-wiki.
