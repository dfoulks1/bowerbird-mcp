"""Claude Code PreToolUse hook: refuse an Edit or Write of a file under a locking seal (`seal lock=true`, seal extensions), such as an accepted ADR.

Settings: {"hooks": {"PreToolUse": [{"matcher": "Edit|Write|MultiEdit", "hooks": [{"type": "command", "command": "python3 hooks/lock_guard.py"}]}]}}
Reads only the ledgers, as seal_banner.py does. Exit 2 blocks the call and tells the agent why.
shortcut: does not see a shell `sed -i` or `git checkout`; `seal check` in CI still flags the edit as a stale signature.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from seal_banner import entries


def is_locked(root: Path, path: Path) -> bool:
    """A locking seal holds on this file: a ledger line with `lock` whose sha256 is the file's current hash."""
    if not path.is_file():
        return False
    text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    sys.path.insert(0, str(root))
    try:
        import bowerbird_facts as F
        text = F.strip_checked(text)  # the same hash the seal tool takes
    except ImportError:
        pass
    finally:
        sys.path.pop(0)
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return any(e.get("lock") and e.get("sha256") == sha for e in entries(root, path.resolve().relative_to(root.resolve()).as_posix()))


if __name__ == "__main__":
    call = json.load(sys.stdin)
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or call.get("cwd") or ".")
    f = (call.get("tool_input") or {}).get("file_path")
    try:
        locked = bool(f) and is_locked(root, Path(f) if Path(f).is_absolute() else root / f)
    except ValueError:  # outside the project
        locked = False
    if locked:
        print(f"{f} is locked by a person's seal. Do not edit it: amend or supersede the ADR (makeadr), or ask the owner to lift the lock.", file=sys.stderr)
        sys.exit(2)
