#!/usr/bin/env python3
"""A guided tour of Bowerbird. Stdlib only. It works in a throwaway folder and deletes it at the end.

    tools/tour.py            uses `uvx bowerbird-mcp`: always the latest release, whatever is installed
    tools/tour.py --path     uses the `bowerbird-mcp` on PATH instead
    tools/tour.py --local    uses this checkout (needs mcp and pyyaml importable)
    tools/tour.py --auto     no pauses, no seal step: a smoke test (also what CI would run)

Each step shows the command, runs it, and says what to look for. Enter continues, s skips the chapter, q quits.
The seal step is yours: Bowerbird asks YOU to review the file, and the tour never signs for you.
"""
import argparse
import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOLD, DIM, CYAN, RESET = ("\033[1m", "\033[2m", "\033[36m", "\033[0m") if sys.stdout.isatty() else ("",) * 4
args = argparse.ArgumentParser(description=__doc__.split("\n")[0])
args.add_argument("--local", action="store_true")
args.add_argument("--path", action="store_true")
args.add_argument("--auto", action="store_true")
OPT = args.parse_args()
AUTO = OPT.auto or not sys.stdin.isatty()
if OPT.local:
    CMD = [sys.executable, str(ROOT / "bowerbird_mcp.py")]
elif OPT.path and shutil.which("bowerbird-mcp"):
    CMD = ["bowerbird-mcp"]
else:
    CMD = ["uvx", "bowerbird-mcp"]  # a new user's way in: the latest release, and an old copy on PATH cannot get in the way
_v = subprocess.run([*CMD, "--version"], check=False, capture_output=True, text=True).stdout.strip()
print(f"Using {_v or ' '.join(CMD)}")
_n = re.search(r"(\d+)\.(\d+)", _v)
if _n and (int(_n[1]), int(_n[2])) < (2, 3):
    sys.exit("error: this tour needs bowerbird-mcp 2.3 or later | fix: run it without --path (it uses uvx), or `uv tool upgrade bowerbird-mcp`")
DIR = Path(tempfile.mkdtemp(prefix="bowerbird-tour-"))


class Skip(Exception):
    pass


def pause(prompt="Enter to go on (s skips this chapter, q quits) "):
    if AUTO:
        return
    a = input(f"{DIM}{prompt}{RESET}").strip().lower()
    if a == "q":
        raise SystemExit(0)
    if a == "s":
        raise Skip


def say(text):
    print(f"\n{text}")


def run(*a, tty=False):
    """Show `bowerbird-mcp a...`, run it in the sandbox, return its exit code."""
    print(f"\n{CYAN}$ bowerbird-mcp {' '.join(a)}{RESET}")
    r = subprocess.run(CMD + list(a), check=False, cwd=DIR, stdin=None if tty else subprocess.DEVNULL, text=True,
                       stdout=None if tty else subprocess.PIPE, stderr=subprocess.STDOUT)
    if not tty:
        print(r.stdout.rstrip())
    print(f"{DIM}(exit {r.returncode}){RESET}")
    return r.returncode


def write(name, text):
    p = DIR / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    print(f"{DIM}wrote {name}{RESET}")


def chapter(title, fn):
    print(f"\n{BOLD}{'=' * 60}\n{title}\n{'=' * 60}{RESET}")
    try:
        fn()
    except Skip:
        print("skipped")


def c_create():
    say("A collection is a folder with a bower.yaml. `create` previews until you say apply=true.")
    run("create", "holds=markdown", "about=tour notes", "mcp=true")
    pause()
    run("create", "holds=markdown", "about=tour notes", "mcp=true", "apply=true")
    (DIR / "BOWERBIRD.md").unlink(missing_ok=True)  # agent rules: noise for a human tour
    say(f"That also wrote .mcp.json: the entry an AI assistant needs to use this collection.\n{(DIR / '.mcp.json').read_text()}")
    pause()


def c_notes():
    say("Now some notes. Plain Markdown, no front matter needed.")
    write("notes/deploy.md", "# Deploy\n\nRun the deploy script, then check the dashboard.\n\n"
          "## Rollback\n\nTo roll back, redeploy the previous tag. See [Oncall](oncall.md).\n")
    write("notes/oncall.md", "# Oncall\n\nPage the primary when the dashboard is red.\n")
    write("notes/settings.conf", "deploy_timeout = 30\n")
    pause()


def c_find():
    say("`passages` returns the best sections, each with a file and line to cite.")
    run("passages", "how do we roll back", "limit=2", "output=text")
    say("Look at `tier: unverified`: no human has reviewed it yet. Bowerbird never calls a hit trusted on its own.")
    pause()
    say("Ask something the notes cannot answer. `gap: true` means 'nothing here', so nobody has to guess.")
    run("passages", "kubernetes autoscaling", "output=text")
    pause()
    run("lint", "output=text")
    run("links", "notes/deploy.md", "output=text")
    run("status", "output=text")
    pause()


def c_seal():
    say("Seal = a human's review, bound to the exact bytes of the file. It is the one thing an AI cannot do for you.")
    run("seal", "check=true", "output=text")
    say("Both notes are 'unsigned'. Exit 1: this is what a pre-commit hook or CI runs.")
    pause()
    if AUTO:
        say("(--auto: not sealing.)")
        return
    say("Your turn. Bowerbird shows you the file and asks for your id. Type it to sign, or ctrl-c to decline.")
    pause("Enter to review notes/deploy.md ")
    run("seal", "notes/deploy.md", "--attest", tty=True)
    run("seal", "check=true", "output=text")
    run("passages", "roll back", "limit=1", "output=text")
    say("The hit's tier moved off 'unverified'. Now edit the sealed file.")
    pause()
    with (DIR / "notes/deploy.md").open("a") as f:
        f.write("\nAlways tell the channel first.\n")
    run("seal", "check=true", "output=text")
    say("`stale_signature`: the seal broke because the text changed. Only a new review makes a new seal.")
    pause()


def c_facts():
    say("A fact is a claim plus what it rests on, so it can be checked again. This one points at a file and a line.")
    run("fact", "kind=file", "file=notes/deploy.md", "source=settings.conf#L1", "claim=deploy_timeout = 30", "output=text")
    run("factcheck", "fetch=true", "output=text")
    pause()
    say("Now the world changes: the timeout in settings.conf becomes 60. The note still says 30.")
    write("notes/settings.conf", "deploy_timeout = 60\n")
    code = run("factcheck", "fetch=true", "output=text")
    say(f"Drift found (exit {code}). Any review made before it stops holding, so a human must look again.")
    run("seal", "check=true", "output=text")
    pause()


def c_serve():
    if importlib.util.find_spec("markdown") is None and not shutil.which("uvx"):
        say("serve needs the `markdown` extra: pip install 'bowerbird-mcp[serve]'. Skipping.")
        return
    say("Prefer a browser? `serve` browses, searches, edits and seals the same collection. No AI involved.")
    if AUTO:
        return
    pause("Enter to start it (or s to skip) ")
    cmd = ["serve", "start"]
    if CMD[0] == "uvx":
        say("(uvx run: use `uvx --from 'bowerbird-mcp[serve]' bowerbird-mcp serve start` yourself.)")
        return
    run(*cmd)
    pause("Open the URL above, look around, then Enter to stop it ")
    run("serve", "stop")


def main():
    try:
        say(f"{BOLD}Bowerbird tour{RESET}: about ten minutes. Sandbox: {DIR}")
        for t, f in [("1. Make a collection", c_create), ("2. Write some notes", c_notes),
                     ("3. Find things, honestly", c_find), ("4. Seal: a human's review", c_seal),
                     ("5. Facts and drift", c_facts), ("6. The browser", c_serve)]:
            chapter(t, f)
        say(f"{BOLD}Done.{RESET} Next: docs at https://bowerbird.voltpop.com/ . Also try: lock (freeze a sealed ADR), "
            "heatmap (needs git), formats (obsidian, adr, skos).")
    finally:
        shutil.rmtree(DIR, ignore_errors=True)


if __name__ == "__main__":
    main()
