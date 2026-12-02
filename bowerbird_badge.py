"""bowerbird-mcp badge: a status badge for a file, drawn now from the ledger and the facts file, never saved.

    bowerbird-mcp badge docs/limits.md                     the review badge, as SVG on stdout
    bowerbird-mcp badge docs/limits.md -O html             the same as text for a page: <span class="seal-badge" data-state="reviewed">...</span>
    bowerbird-mcp badge docs/limits.md --kind facts        also: reviewers
    bowerbird-mcp badge docs/limits.md --style wax         also: flat (default), pill

The ledger (.waxseals.yaml) and the facts file are the record; a badge is a view of them, made when you ask. Nothing is written, so there is nothing to go stale: a site build, a
template or a script asks at build time. The SVG carries the sha256 of the file it describes (`data-sha256`), so anyone can compare it with the ledger. Local files only."""
import html
import json
import sys

KINDS = ("seal", "reviewers", "facts")
STYLES = ("flat", "pill", "wax")
COLORS = {"reviewed": "#2e7d4f", "machine": "#4a6fa5", "partial": "#c77d00", "edited": "#c77d00", "locked": "#9a7b0a", "exempt": "#7b4fb5",
          "unreviewed": "#7d838c", "derived": "#3b6fb5", "drifted": "#c0392b", "checked": "#2e7d4f", "unchecked": "#c77d00", "reviewers": "#2e7d4f"}
GLYPH = {"reviewed": "check", "checked": "check", "reviewers": "check", "machine": "check", "locked": "lock", "edited": "bang", "partial": "bang", "drifted": "bang",
         "unchecked": "dash", "unreviewed": "dash", "exempt": "dash", "derived": "code"}
PATHS = {"check": '<path d="M7 12.5l3.2 3.2L17 8.5" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>',
         "lock": '<rect x="8" y="11" width="8" height="6.5" rx="1.2" fill="#fff"/><path d="M9.6 11V9.2a2.4 2.4 0 0 1 4.8 0V11" fill="none" stroke="#fff" stroke-width="1.8"/>',
         "bang": '<path d="M12 7v6.2M12 16.2v.8" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round"/>',
         "dash": '<path d="M8 12h8" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round"/>',
         "code": '<path d="M9.5 9L6.5 12l3 3M14.5 9l3 3-3 3" fill="none" stroke="#fff" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>'}


def day(at) -> str:
    return str(at or "")[:10]


def seal_text(st: dict) -> tuple | None:
    """(state, label, message) for the review of a page."""
    s = st["seal"]
    when = day(s.get("at"))
    human = str(s.get("by") or "").startswith("human:")
    if s["state"] == "sealed":
        if s.get("locked"):
            return "locked", "review", f"locked {when}".strip()
        if s.get("quorum") and len(s["signers"]) < s["quorum"]:
            return "partial", "review", f"{len(s['signers'])} of {s['quorum']} reviewed"
        return ("reviewed", "review", f"human reviewed {when}".strip()) if human else ("machine", "review", f"machine checked {when}".strip())
    return {"broken-seal": ("edited", "review", "edited since review"), "unsealed": ("unreviewed", "review", "not yet reviewed"),
            "exempt": ("exempt", "review", "unreviewed by choice"), "derived": ("derived", "review", "derived from code")}[s["state"]]


def reviewers_text(st: dict) -> tuple | None:
    names = [x["by"].removeprefix("human:") for x in st["seal"]["signers"]]
    if not names or st["seal"]["state"] != "sealed":
        return None
    return "reviewers", "reviewed by", ", ".join(names) if len(names) <= 3 else f"{len(names)} people"


def facts_text(st: dict) -> tuple | None:
    fs = st["facts"]
    if not fs:
        return None
    n = lambda w: sum(1 for f in fs if f.get("status") == w)
    if n("drifted"):
        return "drifted", "facts", f"{n('drifted')} of {len(fs)} drifted"
    if n("unchecked"):
        return "unchecked", "facts", f"{n('unchecked')} of {len(fs)} unchecked"
    return "checked", "facts", f"{len(fs)} checked"


MAKE = {"seal": seal_text, "reviewers": reviewers_text, "facts": facts_text}


def width(t: str) -> int:
    return int(len(t) * 6.4) + 12  # shortcut: an estimate for 11px Verdana, not a measure; a font that is wider clips a few pixels, so keep messages short


def svg(state: str, label: str, message: str, style: str = "flat", sha: str = "") -> str:
    """One badge as a self-contained SVG: no script, no font file, no link. sha goes on the root as a data attribute."""
    c, esc = COLORS[state], html.escape
    root = (f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{esc(label)}: {esc(message)}" data-state="{state}"'
            + (f' data-sha256="{sha}"' if sha else ""))
    text = 'fill="#fff" font-family="Verdana,DejaVu Sans,sans-serif" font-size="11"'
    if style == "wax":  # a round wax seal with its glyph, and the words on a tail
        w = width(message) + 6
        return (f'{root} width="{w + 18}" height="24" viewBox="0 0 {w + 18} 24"><title>{esc(label)}: {esc(message)}</title>'
                f'<rect x="12" y="3" width="{w + 6}" height="18" rx="9" fill="{c}"/><circle cx="12" cy="12" r="12" fill="{c}"/>'
                f'<circle cx="12" cy="12" r="9.2" fill="none" stroke="#fff" stroke-opacity=".45"/>{PATHS[GLYPH[state]]}'
                f'<g {text}><text x="28" y="16">{esc(message)}</text></g></svg>')
    lw, mw = width(label), width(message)
    rx = 10 if style == "pill" else 3
    return (f'{root} width="{lw + mw}" height="20" viewBox="0 0 {lw + mw} 20"><title>{esc(label)}: {esc(message)}</title>'
            f'<clipPath id="r"><rect width="{lw + mw}" height="20" rx="{rx}" fill="#fff"/></clipPath>'
            f'<g clip-path="url(#r)"><rect width="{lw}" height="20" fill="#555"/><rect x="{lw}" width="{mw}" height="20" fill="{c}"/></g>'
            f'<g {text} text-anchor="middle"><text x="{lw / 2}" y="14">{esc(label)}</text><text x="{lw + mw / 2}" y="14">{esc(message)}</text></g></svg>')


def badge(bb, file: str, kind: str = "seal", style: str = "flat", led: dict | None = None):
    """(svg, record) for one file and kind; None when the file has nothing of that kind (no facts, no reviewers)."""
    if kind not in MAKE or style not in STYLES:
        raise ValueError(f"kind is {', '.join(KINDS)}; style is {', '.join(STYLES)} | fix: pick one of them")
    st = bb.page_state(file, led)
    if not (r := MAKE[kind](st)):
        return None
    p = bb.ROOT / st["file"]
    sha = bb.content_hash(bb.read(p), bb.fm_records(p))
    state, label, message = r
    return svg(state, label, message, style, sha), {"kind": kind, "state": state, "message": message, "sha256": sha}


def html_badge(state: str, kind: str, message: str) -> str:
    """The badge as text for a page: the markup the MkDocs hook and `serve` already use (`seal-badge`, `fact-badge`, `data-state`), so a site's own CSS styles it."""
    return f'<span class="{"fact-badge" if kind == "facts" else "seal-badge"}" data-kind="{kind}" data-state="{state}">{html.escape(message)}</span>'


def main(bb, argv: list) -> int:
    """The `badge` command: reads the ledger and the facts file now and prints one badge. It writes nothing."""
    if "-h" in argv or "--help" in argv or not argv:
        print(__doc__.split("\n\n")[0].replace("bowerbird-mcp badge: ", "badge: "))
        return 0
    opt = lambda n, d="": argv[argv.index(n) + 1] if n in argv and argv.index(n) + 1 < len(argv) else d
    kind, style, fmt = opt("--kind", "seal"), opt("--style", "flat"), opt("-O", opt("--output", "svg"))
    names = [a for i, a in enumerate(argv) if not a.startswith("-") and not (i and argv[i - 1] in ("--kind", "--style", "-O", "--output"))]
    if len(names) != 1 or fmt not in ("svg", "html", "json"):
        print("error: badge takes one file | fix: bowerbird-mcp badge FILE [--kind seal|reviewers|facts] [--style flat|pill|wax] [-O svg|html|json]", file=sys.stderr)
        return 2
    try:
        b = badge(bb, names[0], kind, style)
    except (ValueError, OSError, KeyError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if b is None:
        print(f"error: {names[0]} has no {kind} badge (no facts, or no reviewers yet)", file=sys.stderr)
        return 2
    print({"svg": b[0], "html": html_badge(b[1]["state"], kind, b[1]["message"]), "json": json.dumps(b[1])}[fmt])
    return 0
