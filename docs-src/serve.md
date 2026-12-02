# Serve

<!-- seal-banner: Written with Claude Sonnet 5.5. The commands were run against a throwaway collection and the pages were checked in a browser; a person has not reviewed it yet. -->

`serve` is Bowerbird in a browser, for a person. It browses a collection, searches it, edits it and seals it, with no AI
involved: it makes no model calls, and nothing it writes is stamped as machine-written. It runs on your machine, on
`127.0.0.1`, and rereads the files on every request, so a change on disk shows when you refresh.

## Start it

It needs one extra package (`markdown`):

```sh
pip install 'bowerbird-mcp[serve]'
# or, with no install:
uvx --from 'bowerbird-mcp[serve]' bowerbird-mcp serve start
```

Run it from inside a collection (the folder holding `bower.yaml`, or below it):

```sh
bowerbird-mcp serve start       # in the background, at http://127.0.0.1:26937/
bowerbird-mcp serve start -f    # in the foreground; ctrl-c stops it
bowerbird-mcp serve start 8080  # another port
bowerbird-mcp serve             # a bare `serve` prints the help: every verb and option, `--config` included
bowerbird-mcp serve status      # information only (exit 0 if running, 1 if not)
bowerbird-mcp serve stop        # end it; nothing running is not an error
bowerbird-mcp serve restart     # stop what is found, then start
bowerbird-mcp --config ~/notes serve start   # another collection, from anywhere: a bower.yaml or its folder (a relative path, ~ or
                                             # a full path). --config goes BEFORE `serve`; without it, run inside the collection
```

Code highlighting is optional: add the `syntax` extra (`pip install 'bowerbird-mcp[serve,syntax]'`) and `serve` colours
code files by their file name, in a light and a dark set that follow the theme. Without it they show as plain numbered text.

`status` and `stop` take the port if it is not 26937. The port (26937) spells BOWER on a phone keypad.

**A different repository.** Run it from there, or name its config from anywhere:
`bowerbird-mcp --config /path/to/repo/bower.yaml serve start`. With no install, use an absolute path and the `serve` extra:

```sh
uvx --from 'bowerbird-mcp[serve]' bowerbird-mcp --config /path/to/repo/bower.yaml serve start
```

To serve several at once, give each its own port (`serve start 8081`) and use the same port with `status` and `stop`.

**Already running.** One server holds a port. If one is up, `serve start` prints its status and starts nothing, so
`--config` is not read and you keep seeing the old collection. Run `serve stop` first, or `serve restart`, or pick
another port.

**Stopping.** `serve stop`, or the **⏻** button at the right of the top bar. If you lose your shell, the button ends the
server, so you never have to hunt for the process.

**Restarting.** Refresh the page to see changed files. Run `serve restart` after you change
`bower.yaml` or update Bowerbird, because both are read once at start.

## Speed, and the page index

A page view in `serve` is fast on a large collection. On 2,000 pages (40 folders of 50), a page took 9.5 s in 2.3.4 and takes 0.1 s now, about 100 times faster. Two things did that.

**Backlinks are worked out once.** A page lists the pages that link to it. `serve` used to find them on every view, by resolving every link of every page against the filesystem (about 80,000 `resolve()` calls for 2,000 pages). It now builds the whole map once per scan, from plain strings, and a view only looks its page up. The map is rebuilt when a file, a ledger or the settings change, not on each request.

**The page index.** The first start still reads every file: its frontmatter, its seals, its links. The page index, `.bower/pages.json`, keeps that result per file (title, metadata, body, seal state, signers, lock, and the pages it links to), so a start reads only files whose size or modified time changed. Build it apart from the server:

```sh
uvx --from 'bowerbird-mcp[serve]' bowerbird-mcp serve --index      # build or refresh it, then exit
bowerbird-mcp serve --reindex                                       # start over
bowerbird-mcp serve start --index                                   # refresh it, then start
```

On the same 2,000 pages, the first request took 5 s before the index and 0.24 s after `serve --index` (1.9 s with no index, because the backlink map is the same either way).

With `build: auto` (the default) `serve` refreshes the index by itself; with `build: manual` only `--index` does, and `serve` still shows the right pages (it reads what the index lacks). A change to a ledger, a `.facts.yaml`, a `bower.yaml` or the Bowerbird version drops the whole index.

**Reload refreshes it.** There is no re-index button, because there is nothing to press: every request compares a cheap fingerprint of the tree (file count, newest time, and the sum of every file's time and size) and rebuilds the pages when it moved. An edit, a seal, a new or removed file, or a file swapped for an older copy (an `rsync -t`, a restore) shows on the next reload. A rebuild reads only the files that changed.

**It is local, and never committed.** Like `.bower/index.db` (the search index, built by `passages --index`), the page index is a per-checkout cache: it lives in `.bower/`, which ignores itself in git, and it is safe to delete and rebuild at any time. Nothing in it is shared or authoritative; the files and the ledgers are. A central service (a wiki that serves many people) keeps its own indexes and does not read yours.

## What you see

- **Left:** the folder tree of the whole collection, with a dot on each page for its seal state (green sealed, amber
  unsealed, red broken by an edit, blue derived from the code and so never sealed). Every folder ends in **+ New file**. Under the root are **Lint all** and **Tags**.
- **Middle:** the page, with a badge saying who sealed it and when, or that it is unsealed or edited since review. With the seal extensions, it also says who
  holds this exact version and how many the policy wants (`signed 2 of 3: ann (checked the steps), bo`). A [fact block](formats/okf.md#facts-what-a-claim-rests-on-and-drift)
  shows as its claim and a badge (not yet checked, checked on a date, or drifted) that jumps to its entry on the Facts tab.
- **Right:** a pencil (edit) and a gear (Move, Delete, Seal), then two tabs. **Page** is the outline, the pages that link to it and the pages it links to. **Facts** (only
  on a page that has fact blocks) is the page's bibliography: for each fact its kind, source, state, line and claim, with a **Check** button (the gear menu has "Check facts" for the page). A fact that reads files here is checked at once; a `url`, `mcp` or `script` fact shows what it will fetch, call or run first.
- **Top:** back and forward, a path, the search box with its type menu, a link to the repository (when `origin` has a web address), a theme button (system, light, dark) and **⏻**.

**Seal-only collections.** A file that `seal.exempt` does not leave out (code, YAML, config) is a page here: read-only, as numbered
text, with a badge and the same Seal button. It has no editor, no tags and no outline. A file that is not UTF-8 text, or is
over 512 KB, is not listed or shown; the command line still seals it. With no root `index.md`, `/` shows the empty shell
(tree and search) rather than a directory listing.

Keys: `/` search, `n` and `p` next and previous unsealed page, `j` and `k` next and previous page, `t` theme, `[` and `]`
history.

## Search

The menu beside the search box chooses what kind of search to run, and remembers your choice.

| Type | What it searches | Notes |
| --- | --- | --- |
| Passages | Ranked sections of pages, by keyword | The same `passages` an agent gets. Each hit shows its file and line, its trust tier and whether it is stale. |
| Concepts | Whole pages | The same as the `search` tool: a title match counts for more than a body match. |
| Meaning | Passages, matched by meaning as well as keyword | Offered only when `bower.yaml` sets `semantic: true` (it needs the `semantic` extra, `bowerbird-mcp[semantic]`). |
| Tags | Pages with a tag containing your text | Click a tag on the Tags page to jump here. |

Press **Enter** for a full results page, with the other types a click away.

## Change things

Every change goes through the same tools the command line runs. Where a tool can preview, you see its diff first and
nothing is written until you confirm.

- **Edit** (the pencil). The page's own text in a box, with **Save**, **Lint** and **Cancel**. Lint checks the text as you
  have typed it, without saving. Save refuses to overwrite a page that changed on disk while you were editing, so you
  never silently lose someone's work. Only `.md` files inside the collection can be edited here.
- **New file** (the link at the foot of each folder). The folder is fixed; type a name in the heading (`.md` is added),
  write the page, and Save. A name ending in `/` makes a folder instead. Git keeps a folder once it holds a file.
- **Move** (the gear). Moves or renames a page and rewrites every link to it, with a diff to confirm.
- **Delete** (the gear). Removes the file and its seal entry, and refuses while another page links to it. Git is your
  undo. For a reversible removal, use `archive` (the refusal page links to it).
- **Tags.** A tag is a word in a page's frontmatter: `tags: [deploy, runbook]`. Any page with frontmatter has a tags
  field under it (comma separated). The **Tags** page lists every tag in use, and renames, merges or removes one across
  all pages, with a diff first. A tag renamed to an existing tag merges them.
- **Lint all** lists every finding in the collection, with what to do about each, and previews `fix` for the ones it can
  clear.

## Data for other tools

`GET /_api/status?f=<file>` returns the review and the facts of one file as JSON, for a tool that draws its own badges (the Obsidian plugin, a site generator). It is read-only and takes the same
host check as every page; a hidden file or one outside the collection is a 400 with `{"error": ...}`.

```json
{"file": "notes/deploy.md",
 "seal": {"state": "sealed", "by": "human:ann", "at": "2026-11-23T10:00:00Z", "decision": null, "locked": false,
          "signers": [{"by": "human:ann", "at": "2026-11-23T10:00:00Z", "comment": "read it"}], "quorum": null, "count": null},
 "facts": [{"n": 1, "id": "1", "kind": "file", "source": "deploy.sh#L10-14", "claim": "...", "line": 12, "status": "checked", "at": "...", "method": "same words", "meta": {"id": 1}, "due": false, "label": "checked ..."}]}
```

`state` is `sealed`, `broken-seal` (edited since), `unsealed`, `derived`, or `exempt` (unsealed and left out of review by `seal.exempt`: intentionally unreviewed, shown violet). `locked` is true while a [locking seal](sealing.md#locking-a-file-an-accepted-adr-say) holds. `quorum` is set only where the [seal extensions](sealing.md#several-signers-and-a-quorum-the-seal-extensions-add-on) are on, and `count` only with `count: true` as well. The same
data is `page_state(file)` in `bowerbird_mcp.py`, and `bowerbird_facts.render` gives the facts' side without the server.

## Seal from the browser

**Seal** (the gear) opens a dialog that shows what the MCP prompt shows: the file, its title, word count and
full sha256, under the heading "Confirm seal: <file>", and, with the seal extensions, who has already sealed this version (`signed: 1 of 2 (ann)`). You tick that you reviewed it, type your id, optionally leave a one-line comment (kept with the seal), and Bowerbird records `human:<your id>` for
exactly that text. What else it asks depends on the file: a decision record (ADR, MADR, ADR+) must be marked accepted or rejected; an OKF
concept gets a status (keep, draft, stable or deprecated); a script, a plain note or any other file has nothing to rule on, so it gets no decision. Any file but an OKF concept also gets a
**lock** pill (a lock icon). Press it and the seal also [locks the file](sealing.md#locking-a-file-an-accepted-adr-say); a file that is already locked shows the pill pressed, and sealing with it
unpressed lifts the lock. If the page changed while the dialog was open, nothing is written and you review it again. A locked page's badge carries the lock icon.

The server never seals by itself. Editing a sealed page afterwards breaks its seal, and the badge says so until you
review it again. See [Sealing](sealing.md) for what a seal means.

## Safety

`serve` listens on `127.0.0.1` only, and refuses requests whose `Host` is not that address (a web page on another site
cannot reach it through your browser). Every change needs a token that is made fresh each time the server starts and
carries only in pages `serve` sends you. Paths are held inside the collection. Any path with a part that starts with a dot (`.env`, `.git/`,
`.waxseals.yaml`, `sub/.hidden`) is a 404, and so is any path through a symbolic link; listings leave both out.
Hidden files stay sealable from the command line.

It trusts the person at the machine, as the command line's `--attest` does: a program running as you could submit the
seal form too. A hardware key (FIDO2) is the planned way to close that. Do not put `serve` behind a public proxy: it has
no logins.

## If something goes wrong

- **`serve needs the markdown package`.** Install the extra: `pip install 'bowerbird-mcp[serve]'`.
- **`port 26937: Address already in use`.** It is already running (`serve status`), or something else has the port. Use
  `serve stop`, or pick a port: `serve start 8080`.
- **Meaning is not in the search menu.** `semantic` is off in `bower.yaml`. Turn it on, then restart `serve`.
- **A page you edited is not what you expected.** Check `git diff`. Edits are plain file writes, and Git has the history.
- **Not in the tools here.** `provenance`, `create` and the rest of the tools are the command line's:
  `bowerbird-mcp help`.
