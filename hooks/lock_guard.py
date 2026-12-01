"""Claude Code PreToolUse hook: refuse an Edit, Write or Bash command that would change a file under a locking seal (`seal lock=true`, seal extensions), such as an accepted ADR.

Settings: {"hooks": {"PreToolUse": [{"matcher": "Edit|Write|MultiEdit|Bash", "hooks": [{"type": "command", "command": "python3 hooks/lock_guard.py"}]}]}}
Reads only the ledgers, as seal_banner.py does. Exit 2 blocks the call and tells the agent why.
Bash: a command is refused when it names a locked file (by path, or by its bare file name) and looks like a write: `sed -i`, a `>` redirect, `tee`, `mv`, `cp`, `rm`,
an editor, `patch`, a `git` command that rewrites the working tree, or an interpreter run with `-c`/`-e`. Reading (`cat`, `grep`, `less`, `git diff`) passes.
shortcut: best effort. It reads the command text; a script that edits the file, a variable or glob that expands to its name, and a `git checkout .` that names no file are not seen.
`seal check` in pre-commit and CI is the check that holds (it reports `locked_file_changed`); a real wall is a read-only mount.
"""
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import yaml
from seal_banner import entries


def is_locked(root: Path, path: Path) -> bool:
    """The newest ledger line for this file has `lock`: it holds even after the file changed."""
    if not path.is_file():
        return False
    es = entries(root, path.resolve().relative_to(root.resolve()).as_posix())
    return bool(es and es[-1].get("lock"))  # fail closed: stays locked after a change, until a person seals again without lock


SKIP = {".git", ".venv", "node_modules", "__pycache__"}
WRITE = re.compile(
    r"(?:^|[\s;&|(`])(?:sed\s+(?:-\S*i|--in-place)|perl\s+-\S*i|(?:python3?|node|ruby|perl)\s+-[ce]|tee|mv|cp|rm|truncate|dd|install|ed|ex|vi|vim|nano|emacs|patch|shred|rsync"
    r"|git\s+(?:checkout|restore|reset|stash|apply|am|merge|rebase|revert|cherry-pick|clean|rm|mv|pull))(?=\s|$)")


def locked_files(root: Path) -> set:
    """Every file whose newest ledger line carries `lock`, as a resolved path: all the `.waxseals.yaml` ledgers under root are read."""
    out = set()
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP]
        if ".waxseals.yaml" not in files:
            continue
        try:
            led = yaml.safe_load((Path(d) / ".waxseals.yaml").read_text()) or []
        except (yaml.YAMLError, OSError):
            continue
        newest = {}
        for e in led:
            if isinstance(e, dict) and isinstance(e.get("file"), str):
                for x in (e["seals"] if isinstance(e.get("seals"), list) else [e]):
                    if isinstance(x, dict):
                        newest[e["file"]] = bool(x.get("lock"))  # the last one in the file is the newest
        out |= {(Path(d) / f).resolve() for f, on in newest.items() if on and not f.endswith("/")}
    return out


def bash_hits(root: Path, command: str, cwd: Path | None = None) -> list:
    """The locked files a command would change: it names one (a path from the project root or the working folder, or the bare file name) and looks like a write."""
    plain = re.sub(r"\d*>&\d+|\d*>>?\s*/dev/null", " ", command)  # 2>&1 and >/dev/null write nothing
    if not (WRITE.search(plain) or ">" in plain):
        return []
    locked = locked_files(root)
    names = {p.name: p for p in locked}
    hits = set()
    for tok in filter(None, re.split(r"[\s;&|<>()\"'`=,]+", command)):
        for base in {root, cwd or root}:
            q = (base / tok).resolve() if not Path(tok).is_absolute() else Path(tok).resolve()
            if q in locked:
                hits.add(q)
        if Path(tok).name in names:
            hits.add(names[Path(tok).name])
    return sorted(p.relative_to(root.resolve()).as_posix() if p.is_relative_to(root.resolve()) else str(p) for p in hits)


if __name__ == "__main__":
    call = json.load(sys.stdin)
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or call.get("cwd") or ".")
    ti = call.get("tool_input") or {}
    if call.get("tool_name") == "Bash":
        hits = bash_hits(root, str(ti.get("command") or ""), Path(call["cwd"]) if call.get("cwd") else None)
        if hits:
            print(f"{', '.join(hits)} is locked by a person's seal, and this command looks like it changes it. Do not change it: write a new record "
                  "(an amendment, or a superseding ADR), or ask the owner to lift the lock. To read it, use cat, grep or git diff.", file=sys.stderr)
            sys.exit(2)
        sys.exit(0)
    f = ti.get("file_path")
    try:
        locked = bool(f) and is_locked(root, Path(f) if Path(f).is_absolute() else root / f)
    except ValueError:  # outside the project
        locked = False
    if locked:
        print(f"{f} is locked by a person's seal. Do not edit it: amend or supersede the ADR (makeadr), or ask the owner to lift the lock.", file=sys.stderr)
        sys.exit(2)
