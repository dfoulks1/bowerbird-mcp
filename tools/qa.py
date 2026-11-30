#!/usr/bin/env python3
"""QA: every check this repository asks for before a release. Run it from anywhere; it needs uv.

    tools/qa.py                      every check, all in parallel
    tools/qa.py -rm                  only ruff and mypy (a flag per check, in short or long form; none given means all)
    tools/qa.py -l                   lint: ruff and mypy
    tools/qa.py -t -P 3.12           the tests on one Python
    tools/qa.py -q                   quick: lint, version, lock and the tests on 3.12 only
    tools/qa.py -dR                  rebuild docs/ (and docs-src/tools.md): the only thing that writes to the tree
    tools/qa.py -rf                  ruff with --fix
    tools/qa.py -s                   also run `seal check=true` (off by default: a person clears it, not a build)
    tools/qa.py -L                   every check and its short flag

Nothing here writes to the working tree without --rebuild (or --fix), except that docs_tools.py records docs-src/tools.md as
derived in .waxseals.yaml the first time.
"""
import argparse
import concurrent.futures as cf
import filecmp
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALL_PYTHONS = ["3.10", "3.11", "3.12", "3.13", "3.14"]
BACKENDS = ["--with", "rdflib", "--with", "sqlite-vec", "--with", "hnswlib"]
CHECKS = {  # name: what it asks
    "version": "pyproject.toml, VERSION, uv.lock and the CHANGELOG agree",
    "lock": "uv.lock matches pyproject.toml",
    "wheel": "the wheel builds and holds the six bundled add-ons",
    "tools-md": "docs-src/tools.md is what the tools' own docstrings produce",
    "docs": "the docs build with no warnings, and docs/ is the committed build of docs-src/",
    "ruff": "ruff check",
    "mypy": "mypy over the modules",
    "tests": "test_bowerbird_mcp.py on each Python, with every optional backend",
}
UV = threading.Lock()  # uv runs racing on its shared cache leave half-installed environments (a missing pydantic, yaml or mypy): one uv at a time
ENVS = ROOT / ".venv-qa"  # one virtualenv per Python, kept between runs; the tests run from it with no uv at all, so they run in parallel
STUBS = ["mypy", "types-PyYAML", "types-Markdown", "types-Pygments"]


def run(cmd, **kw):
    """(returncode, merged output). Never raises on a failing command."""
    p = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False, **kw)
    return p.returncode, p.stdout


SHORT = {"version": "n", "lock": "k", "wheel": "w", "tools-md": "T", "docs": "d", "ruff": "r", "mypy": "m", "tests": "t"}


def uv(cmd, **kw):
    """run() for a command that starts uv: one at a time."""
    with UV:
        return run(cmd, **kw)


def env_python(v: str, extra=(), backends=True) -> str:
    """The interpreter of this repository's QA environment for Python v: the test script's own dependencies (its inline metadata), the optional
    backends (not for mypy: it checks the code as a plain install sees it), and `extra`. Made and updated under the uv lock; fast when nothing changed."""
    path = ENVS / f"py{v}{'' if backends else '-plain'}"
    with UV:
        for cmd in (["uv", "venv", "-q", "--allow-existing", "--python", v, str(path)],
                    ["uv", "pip", "install", "-q", "--python", str(path / "bin" / "python"), "-r", "test_bowerbird_mcp.py", *(["rdflib", "sqlite-vec", "hnswlib"] if backends else []), *extra]):
            rc, out = run(cmd)
            if rc:
                raise RuntimeError(f"could not make the Python {v} environment: {out.strip()[-400:]}")
    return str(path / "bin" / "python")


def project_version() -> str:
    return re.search(r'^version = "(.*)"', (ROOT / "pyproject.toml").read_text(), re.MULTILINE).group(1)


def check_version(_a):
    v, bad = project_version(), []
    m = re.search(r'^VERSION = "(.*?)"', (ROOT / "bowerbird_mcp.py").read_text(), re.MULTILINE)
    if not m or m.group(1) != v:
        bad.append(f"VERSION in bowerbird_mcp.py is {m and m.group(1)}, pyproject.toml says {v}")
    m = re.search(r'name = "bowerbird-mcp"\nversion = "(.*?)"', (ROOT / "uv.lock").read_text())
    if not m or m.group(1) != v:
        bad.append(f"uv.lock says {m and m.group(1)} | fix: uv lock")
    if not re.search(rf"^## {re.escape(v)}\b", (ROOT / "CHANGELOG.md").read_text(), re.MULTILINE):
        bad.append(f"CHANGELOG.md has no '## {v}' section")
    return (not bad), "\n".join(bad) or v


def check_lock(_a):
    rc, out = uv(["uv", "lock", "--check"])
    return rc == 0, out


def check_wheel(_a):
    with tempfile.TemporaryDirectory() as d:
        rc, out = uv(["uv", "build", "-q", "--out-dir", d])
        if rc:
            return False, "bowerbird-mcp does not build\n" + out
        names = set(zipfile.ZipFile(next(Path(d).glob("*.whl"))).namelist())
    missing = [n for n in (f"bowerbird_{x}.py" for x in ("fact_pack", "seal_extensions", "obsidian", "foam", "dendron", "logseq")) if n not in names]
    return (not missing), f"the wheel lacks: {missing}" if missing else "holds the six add-on modules"


def check_tools_md(a):
    f = ROOT / "docs-src" / "tools.md"
    before = f.read_text()
    rc, out = run([env_python("3.12"), "docs_tools.py"])
    if rc:
        return False, out
    if f.read_text() == before:
        return True, "up to date"
    if a.rebuild:
        return True, "regenerated docs-src/tools.md"
    f.write_text(before)
    return False, "docs-src/tools.md is stale | fix: tools/qa.py --rebuild"


def same_tree(a: Path, b: Path) -> list:
    """What differs between two folders, leaving out the sitemap (it carries a date)."""
    d = filecmp.dircmp(a, b, ignore=[*filecmp.DEFAULT_IGNORES, "sitemap.xml", "sitemap.xml.gz"])
    out = [f"only in built: {x}" for x in d.left_only] + [f"only in docs/: {x}" for x in d.right_only]
    out += [f"differs: {x}" for x in filecmp.cmpfiles(a, b, d.common_files, shallow=False)[1]]
    for sub in d.common_dirs:
        out += [f"{sub}/{x}" for x in same_tree(a / sub, b / sub)]
    return out


def check_docs(a, tools_md):
    if not tools_md.result()[0]:
        return False, "skipped: docs-src/tools.md is not right"
    build = ["uvx", "--with", "pymdown-extensions", "mkdocs", "build", "--strict"]
    if a.rebuild:
        rc, out = uv(build)
        return rc == 0, out if rc else "rebuilt docs/"
    with tempfile.TemporaryDirectory() as d:
        rc, out = uv([*build, "-d", d])
        if rc:
            return False, out
        diff = same_tree(Path(d), ROOT / "docs")
    return (not diff), ("docs/ is stale | fix: tools/qa.py --rebuild\n" + "\n".join(diff[:20])) if diff else "docs/ is the build of docs-src/"


def check_ruff(a):
    rc, out = uv(["uvx", "ruff", "check", ".", *(["--fix"] if a.fix else [])])
    return rc == 0, out


def check_mypy(_a):
    mods = sorted(p.name for p in ROOT.glob("bowerbird_*.py") if p.name != "bowerbird_logo.py") + ["docs_tools.py"]
    rc, out = run([env_python("3.12", STUBS, backends=False), "-m", "mypy", *mods])
    return rc == 0, out


def check_seal(_a):
    rc, out = run([env_python("3.12"), "bowerbird_mcp.py", "seal", "check=true"])
    return rc == 0, out


def check_tests(_a, v):
    rc, out = run([env_python(v), "test_bowerbird_mcp.py"])
    return rc == 0, out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Every check this repository asks for before a release.", epilog=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name, what in CHECKS.items():
        ap.add_argument(f"-{SHORT[name]}", f"--{name}", dest="picked", action="append_const", const=name, help=what)
    ap.add_argument("-l", "--lint", dest="picked", action="append_const", const="lint", help="ruff and mypy")
    ap.add_argument("-s", "--seal", action="store_true", help="also run `seal check=true` (not in the default set)")
    ap.add_argument("-q", "--quick", action="store_true", help="lint, version, lock, and the tests on Python 3.12 only")
    ap.add_argument("-R", "--rebuild", action="store_true", help="regenerate docs-src/tools.md and rebuild docs/ (writes to the tree)")
    ap.add_argument("-f", "--fix", action="store_true", help="ruff --fix (writes to the tree)")
    ap.add_argument("-P", "--pythons", nargs="+", metavar="X.Y", help=f"Pythons for the tests (default {' '.join(ALL_PYTHONS)}; the PYTHONS variable works too)")
    ap.add_argument("-j", "--jobs", type=int, default=os.cpu_count() or 4, help="checks at once (default: the number of CPUs)")
    ap.add_argument("-v", "--verbose", action="store_true", help="show every check's output, not only a failure's")
    ap.add_argument("-L", "--list", action="store_true", help="list the checks and stop")
    a = ap.parse_args(argv)
    if a.list:
        print("\n".join(f"  -{SHORT[n]} --{n:<9} {w}" for n, w in CHECKS.items()) + "\n  -s --seal      seal check=true (opt in)")
        return 0
    pythons = a.pythons or os.environ.get("PYTHONS", "").split() or (["3.12"] if a.quick else ALL_PYTHONS)
    picked = {x for p in (a.picked or []) for x in (("ruff", "mypy") if p == "lint" else (p,))}
    if a.quick and not picked:
        picked = {"ruff", "mypy", "version", "lock", "tests"}
    picked = picked or set(CHECKS)
    if a.rebuild:
        picked |= {"tools-md", "docs"}
    if "docs" in picked:
        picked.add("tools-md")  # the site is built from it

    t0, done = time.time(), []  # [(name, ok, seconds, output)]
    with cf.ThreadPoolExecutor(max_workers=max(a.jobs, 1)) as pool:
        futs: dict = {}

        def submit(name, fn, *args):
            def timed():
                t = time.time()
                try:
                    ok, out = fn(*args)
                except Exception as e:  # noqa: BLE001 a crash in a check is a failure of that check, not of the run
                    ok, out = False, f"{type(e).__name__}: {e}"
                done.append((name, ok, time.time() - t, out))
                tag = "ok  " if ok else "FAIL"
                print(f"{tag} {name:<14} {time.time() - t:5.1f}s" + (f"  {out.strip().splitlines()[-1][:90]}" if ok and out.strip() else ""), flush=True)
                return ok, out
            futs[name] = pool.submit(timed)
            return futs[name]

        print(f"QA {project_version()}: {', '.join(sorted(picked))}" + (f" (tests on {' '.join(pythons)})" if "tests" in picked else ""), flush=True)
        try:
            for n, fn in (("version", check_version), ("lock", check_lock), ("wheel", check_wheel), ("ruff", check_ruff), ("mypy", check_mypy)):
                if n in picked:
                    submit(n, fn, a)
            if a.seal:
                submit("seal", check_seal, a)
            if "tools-md" in picked:
                tm = submit("tools-md", check_tools_md, a)
                if "docs" in picked:
                    # one worker waits on tools-md; with -j 1 the order is already right, so it never blocks the pool
                    submit("docs", lambda x, t=tm: check_docs(x, t), a)
            if "tests" in picked:
                for v in pythons:
                    submit(f"tests py{v}", check_tests, a, v)
            cf.wait(futs.values())
        except KeyboardInterrupt:
            pool.shutdown(wait=False, cancel_futures=True)
            print("\ninterrupted", file=sys.stderr)
            return 130
    bad = [r for r in done if not r[1]]
    for name, ok, _t, out in sorted(done):
        if (not ok or a.verbose) and out.strip():
            print(f"\n== {name}{'' if ok else ' FAILED'}\n{out.rstrip() if a.verbose else chr(10).join(out.rstrip().splitlines()[-40:])}")
    if bad:
        print(f"\nQA FAILED ({len(bad)} of {len(done)}): {', '.join(r[0] for r in sorted(bad))}  [{time.time() - t0:.0f}s]", file=sys.stderr)
        return 1
    print(f"\nQA ok ({project_version()}, {len(done)} checks, {time.time() - t0:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
