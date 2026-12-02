"""Fact blocks: a span of a document that says what it rests on, and the state of checking it.

    [fact.url](https://example.com/page) The words copied from that page. [fact.end]

    [fact.mcp](jira INFRA-27707) is open [fact.end]

`parse` finds the blocks (and what is wrong with the markup), `.facts.yaml` beside a document keeps the last check of each block,
and `check_literal` / `page_text` / `call_mcp` do the checking. Self-contained, so the docs build hook can import it with only
PyYAML installed; the MCP client and the network are touched only inside the functions that need them.
"""
import dataclasses
import datetime as dt
import hashlib
import html
import html.parser
import json
import re
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

import yaml

STATE = ".facts.yaml"  # beside the documents: the last check of each of their fact blocks (commit it, like .waxseals.yaml)
TAG = re.compile(r"\[fact\.([a-z]+)\]")  # [fact.<kind>](<source>) opens, [fact.end] closes
SOURCE = re.compile(r"\(([^)\n]*)\)")  # the source, right after an opening tag
CLAIM = re.compile(r"\]\(#fact\.(\d+)\)")  # the claim is a link, [the words](#fact.3); its citation is a record of the same number in a `yaml fact` fence
CLAIM_TARGET = re.compile(r"\]\(#fact\.\d+\)")
FENCE_HEAD = re.compile(r"(?:```|~~~)[ \t]*ya?ml[ \t]+fact[ \t]*\n")  # GitHub highlights it as YAML; `fact` marks it as ours


def has_facts(text: str) -> bool:
    """Might this text hold a fact: an old `[fact.` block, a `(#fact.N)` claim link or a `yaml fact` fence? A cheap test before parse."""
    return "[fact." in text or "(#fact." in text or bool(re.search(r"(?:```|~~~)[ \t]*ya?ml[ \t]+fact\b", text))


@dataclasses.dataclass(frozen=True)
class FactType:
    """A kind of fact, `[fact.<name>](<source>) ... [fact.end]`. valid says what is wrong with a source (None: nothing); sample is an
    example one for messages. plan says what a check would do (shown before anything runs), and check does it: it takes the file, the
    block, the value last recorded and what `facts:` in bower.yaml declares, and returns (status, method, value), or raises when it cannot
    check. Both are attached by the code that has what a check needs (the network, an MCP client, the embedder)."""
    name: str
    sample: str
    valid: Callable[[str], str | None]
    plan: Callable | None = None
    check: Callable | None = None
    local: bool = False  # the check only reads files here (no network, no command)
    person: bool = False  # the check asks a person (manual): only someone at a terminal can answer it, so an agent's run skips it


FACT_TYPES: dict[str, FactType] = {}


def register(name: str, sample: str, valid: Callable[[str], str | None], plan: Callable | None = None, check: Callable | None = None,
             local: bool = False, person: bool = False) -> FactType:
    """Add a kind of fact (or replace one of that name). Everything that reads blocks, lint and the docs build included, then knows it."""
    FACT_TYPES[name] = FactType(name, sample, valid, plan, check, local, person)
    return FACT_TYPES[name]


def attach(name: str, **fns) -> None:
    """Give an already registered kind its plan and check."""
    FACT_TYPES[name] = dataclasses.replace(FACT_TYPES[name], **fns)


register("url", "https://example.com/page", lambda s: None if re.fullmatch(r"https?://\S+", s) else f"needs the page's address in the parentheses, got {s!r}")
register("mcp", "jira INFRA-27707", lambda s: None if len(s.split()) == 2 else "needs a server and a key in the parentheses")
FILE_SOURCE = re.compile(r"(.+?)(?:#L(\d+)(?:-(\d+))?)?")  # path, then optionally #L10 or #L10-20


def valid_file(s: str) -> str | None:
    m = FILE_SOURCE.fullmatch(s)
    if not m or "#" in m.group(1):
        return "needs a path, then optionally #L10 or #L10-20 (the lines the claim rests on)"
    if "://" in m.group(1):
        return "that is an address: use [fact.url]"
    if m.group(3) and int(m.group(2)) > int(m.group(3)) or m.group(2) == "0":
        return "the lines run backwards, or start at 0 (lines count from 1)"
    return None


def valid_internal(s: str) -> str | None:
    path = s.partition("#")[0].strip()
    if not path:
        return "needs a page of this collection, then optionally #Heading"
    return "that is an address: use [fact.url]" if "://" in path else None


register("file", "src/app.py#L10-20", valid_file, local=True)  # read by the tool, no network; the checks are attached by bowerbird_mcp
register("internal", "docs/tools.md#links", valid_internal, local=True)  # a section of another page in this collection
PACK = ("key", "git", "manual", "until", "script")  # the kinds `bowerbird-mcp[fact-pack]` brings
CODE = re.compile(r"```.*?```|~~~.*?~~~|`[^`\n]*`", re.DOTALL)


class Block(NamedTuple):
    kind: str
    source: str  # a url, or `server key` for mcp
    claim: str  # the words that are checked
    line: int
    end_line: int
    id: str  # derived from the kind, the source and the words: edit the words and it is a new, unchecked fact
    start: int  # offsets of the whole block (both tags) in the text
    end: int
    meta: dict = {}  # noqa: RUF012 (a NamedTuple default; never changed) the optional `{...}` after the opening tag: who wrote it, when, how sure; free keys are kept. It is not part of the id.
    meta_span: tuple = (-1, -1)  # where that `{...}` is in the text, braces included; (-1, -1) when the block has none
    fp: str = ""  # a fingerprint of the kind, the source and the words: when it differs from the one a check recorded, the fact was edited since
    cite: tuple = (-1, -1)  # a cited fact: where its record is in a `yaml fact` fence (the claim is the span start..end); (-1, -1) for an old block, whose one span holds both


STD_META = ("id", "by", "at", "as_of", "confidence", "note", "tags", "stale_after", "last_checked")  # the keys with a meaning; any other key is kept and shown


def brace_end(text: str, pos: int) -> int:
    """The offset just past the `}` that closes the `{` at pos, counting nested braces and skipping "strings"; -1 when it never closes on the same paragraph."""
    depth, i, quoted = 0, pos, False
    while i < len(text):
        c = text[i]
        if quoted:
            quoted = c != '"' or text[i - 1] == "\\"
        elif c == '"':
            quoted = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        elif c == "\n" and text[i + 1:i + 2] in ("\n", ""):
            return -1
        i += 1
    return -1


def source_text(raw: str) -> str | None:
    """The source as one string: words as written, or a JSON string or array of strings (`["jira", "INFRA-1"]`) joined with spaces, the form an agent writes. None: not valid JSON."""
    raw = raw.strip()
    if raw[:1] in ('"', "["):
        try:
            v = json.loads(raw)
        except ValueError:
            return None
        v = [v] if isinstance(v, str) else v
        return " ".join(v) if isinstance(v, list) and v and all(isinstance(x, str) for x in v) else None
    return " ".join(raw.split())


def meta_problems(m: dict) -> list:
    """What is wrong with the keys that have a meaning: by and note are text, at and as_of a date or datetime, confidence 0 to 1 or low, medium or high, tags a list of text,
    stale_after a number of days or a date."""
    def day(v):
        if isinstance(v, (dt.date, dt.datetime)):
            return True
        try:
            dt.date.fromisoformat(str(v)[:10])
            return len(str(v)) >= 10
        except ValueError:
            return False
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    out = []
    for k, v in m.items():
        if (k == "id" and not (isinstance(v, int) and not isinstance(v, bool) and v >= 1)) or (k in ("by", "note") and not isinstance(v, str)) or (k in ("at", "as_of", "last_checked") and not day(v)) or (k == "tags" and not (isinstance(v, list) and all(isinstance(x, str) for x in v))) \
                or (k == "confidence" and not ((num(v) and 0 <= v <= 1) or v in ("low", "medium", "high"))) or (k == "stale_after" and not ((isinstance(v, int) and not isinstance(v, bool) and v >= 1) or day(v))):
            out.append(k)
    return out


def due(m: dict, st: dict) -> bool:
    """Is a fact due for another check? Only when its `stale_after` says so: a number of days since the last check (unchecked is due), or a date that has come."""
    s = m.get("stale_after")
    if s is None or isinstance(s, bool):
        return False
    if isinstance(s, int):
        try:
            return st["status"] == "unchecked" or not st.get("at") or dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(str(st["at"]).replace("Z", "+00:00")) >= dt.timedelta(days=s)
        except ValueError:
            return True
    try:
        return dt.date.today() >= dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return False


LAST_CHECKED = re.compile(r'(?:^|,)\s*"?(?:last_checked|id)"?\s*:\s*(?:"[^"]*"|[^,}\s]*)')  # the pairs the tools write into a block's metadata: `id` (fix, fact) and `last_checked` (a check)


def strip_checked(text: str) -> str:
    """text as a review sees it: in each fact block's metadata, the `id` and `last_checked` pairs are dropped, and a mapping left empty (or written as `{}`) is dropped with its braces. In a
    cited fact's record, the `last_checked` line is dropped. The tools write those (`fix` and `fact` number a fact, a check stamps the day), so a seal does not break when they do.
    Everything else is the document, byte for byte."""
    if not has_facts(text):
        return text
    for b in sorted(parse(text, strict=False)[0], key=lambda b: -max(b.meta_span[0], b.cite[0])):
        if b.cite[0] >= 0:
            c, e = b.cite
            seg = re.sub(r"\n[ \t]*last_checked:[^\n]*", "", text[c:e])
            text = text[:c] + (seg if seg != text[c:e] else re.sub(r"^last_checked:[^\n]*\n[ \t]*", "", seg)) + text[e:]
            continue
        s, e = b.meta_span
        if s < 0:
            continue
        inner = re.sub(r"^\s*,\s*", "", LAST_CHECKED.sub("", text[s + 1:e - 1])).strip()
        text = text[:s] + ("{" + inner + "}" if inner else "") + text[e:]
    return text


def with_last_checked(text: str, block_id: str, day: str) -> str:
    """text with `last_checked: day` set in the metadata of the block with that id: the value replaced where the key is, the pair added where it is not, `{last_checked: day}` where
    the block has no metadata. The style (JSON, with quotes, or bare YAML) follows what is there. Anything else in the document is left as it is."""
    b = next((x for x in parse(text, strict=False)[0] if x.id == block_id), None)
    if b is None:
        return text
    if b.cite[0] >= 0:  # a record in a yaml fence: the value where the key is, else a new line at its end
        c, e = b.cite
        seg = text[c:e]
        if seg.startswith("{"):
            return text  # shortcut: a record written as one flow mapping is not stamped, rewrite it as a block mapping
        if re.search(r"(?m)^[ \t]*last_checked:", seg):
            return text[:c] + re.sub(r"(?m)^([ \t]*last_checked:[ \t]*)[^\n]*", lambda m: m.group(1) + day, seg, count=1) + text[e:]
        at = c + len(seg.rstrip())
        return text[:at] + "\n" + " " * (c - text.rfind("\n", 0, c) - 1) + "last_checked: " + day + text[at:]
    s, e = b.meta_span
    if s < 0:
        at = b.start + len(f"[fact.{b.kind}]")
        return text[:at] + "{last_checked: " + day + "}" + text[at:]
    inner = text[s + 1:e - 1]
    quoted = inner.lstrip().startswith('"')
    if m := re.search(r'("?last_checked"?\s*:\s*)("[^"]*"|[^,}\s]*)', inner):
        new = inner[:m.start()] + m.group(1) + (f'"{day}"' if m.group(2).startswith('"') else day) + inner[m.end():]
    else:
        pair = f'"last_checked": "{day}"' if quoted else f"last_checked: {day}"
        new = (inner.rstrip() + ", " + pair) if inner.strip() else pair
    return text[:s + 1] + new + text[e - 1:]


def assign_ids(text: str) -> tuple:
    """(text, {old id: new id}): every fact block with no numeric `id` gets the next free number in this document, as the first key of its metadata (`{id: 3}`, or `{id: 3, by: ann}`;
    JSON style where the metadata is JSON). A seal does not see the difference. The mapping is what a block's state is moved by."""
    if not has_facts(text):
        return text, {}
    blocks = parse(text, strict=False)[0]
    nxt = max([int(b.id) for b in blocks if b.id.isdigit() and b.meta.get("id") == int(b.id)] or [0]) + 1
    moved: dict = {}
    for b in sorted(blocks, key=lambda b: -b.start):
        if b.id.isdigit() and b.meta.get("id") == int(b.id):
            continue
        moved[b.id] = None
    todo = [b for b in sorted(blocks, key=lambda b: b.start) if b.id in moved]
    new_ids = {b.start: nxt + i for i, b in enumerate(todo)}
    for b in sorted(todo, key=lambda b: -b.start):
        n = new_ids[b.start]
        moved[b.id] = str(n)
        s, e = b.meta_span
        if s < 0:
            at = b.start + len(f"[fact.{b.kind}]")
            text = text[:at] + "{id: " + str(n) + "}" + text[at:]
            continue
        inner = text[s + 1:e - 1]
        json_style = inner.lstrip().startswith('"')
        pair = f'"id": {n}' if json_style else f"id: {n}"
        new = f"{pair}, {inner.strip()}" if inner.strip() else pair
        text = text[:s + 1] + new + text[e - 1:]
    return text, moved


def to_cited(text: str) -> tuple:
    """(text, {old id: new id}): every old-form block `[fact.KIND]{meta}(source) claim [fact.end]` becomes `[claim](#fact.N)` in the prose and a record in a `yaml fact` fence (the page's first
    one, else a new one under `## Works cited` at the end). N is the block's own `id`, else the next free number. The kind, source, claim and metadata are kept (a fact's check
    state follows it: the fingerprint is the same), so only the shape changes."""
    blocks = [b for b in parse(text, strict=False)[0] if b.cite[0] < 0]
    if not blocks:
        return text, {}
    nxt = max([int(b.id) for b in parse(text, strict=False)[0] if b.id.isdigit() and b.meta.get("id") == int(b.id)] or [0]) + 1
    moved: dict = {}
    recs = []
    for b in blocks:
        if b.id.isdigit() and b.meta.get("id") == int(b.id):
            n = int(b.id)
        else:
            n, nxt = nxt, nxt + 1
            moved[b.id] = str(n)
        recs.append({"id": n, "kind": b.kind, "source": b.source, **{k: v for k, v in b.meta.items() if k != "id"}})
    for b, r in sorted(zip(blocks, recs), key=lambda x: -x[0].start):
        text = text[:b.start] + f"[{b.claim}](#fact.{r['id']})" + text[b.end:]
    rec = yaml.safe_dump(sorted(recs, key=lambda r: r["id"]), default_flow_style=False, sort_keys=False, allow_unicode=True, width=10 ** 6)
    if fences := fact_fences(text):
        _, end, _, body = fences[0]
        at = end - 3 - (0 if body.endswith("\n") or not body else 1)
        return text[:at] + ("\n" if body and not body.endswith("\n") else "") + rec + text[at:], moved
    return text.rstrip("\n") + "\n\n## Works cited\n\n~~~yaml fact\n" + rec + "~~~\n", moved


def blank_sources(text: str) -> str:
    """text with the `(source)` of every fact block blanked out, newlines and offsets kept: right after `[fact.KIND]` it looks like the target of a markdown link, and is not one."""
    masked, out = mask(text), CLAIM_TARGET.sub(lambda m: "]" + " " * (len(m.group()) - 1), text)  # `(#fact.3)` is a number, not an anchor
    for t in reversed(list(TAG.finditer(masked))):
        if t.group(1) == "end":
            continue
        pos = t.end()
        if masked[pos:pos + 1] == "{":
            stop = brace_end(masked, pos)
            if stop < 0:
                continue
            pos = stop
        if src := SOURCE.match(masked, pos):
            out = out[:src.start()] + " " * (src.end() - src.start()) + out[src.end():]
    return out


def mask(text: str) -> str:
    """text with code (fenced and inline) blanked out, newlines and offsets kept: an example of the syntax is not a fact."""
    return CODE.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), text)


def norm(text: str) -> str:
    """Content, not shape: code ticks and emphasis marks dropped, whitespace collapsed, case ignored."""
    return " ".join(re.sub(r"[`*]", "", text).split()).casefold()


def fact_id(kind: str, source: str, claim: str) -> str:
    return hashlib.sha256(f"{kind}\0{source}\0{norm(claim)}".encode()).hexdigest()[:12]


def parse(text: str, strict: bool = True) -> tuple:
    """(blocks, problems). problems are (line, kind, message): unclosed_fact, stray_fact_end, unknown_fact_kind, bad_fact.
    A block is `[fact.<kind>]{<metadata>}(<source>) <the claim> [fact.end]`: the optional metadata, a JSON or YAML mapping in braces right after the tag; the
    source in parentheses (it ends at the first `)`, so a `)` in an address is written %29; an agent may write it as a JSON string or array of strings); then
    the words that are checked, up to `[fact.end]`. strict=False also takes a kind nobody registered (the docs
    build shows a block by its recorded state without knowing the kind); `lint` is the strict one."""
    masked = mask(text)
    blocks: list = []
    problems: list = []
    opened: tuple | None = None
    line = lambda pos: text.count("\n", 0, pos) + 1
    for t in TAG.finditer(masked):
        name = t.group(1)
        if name != "end":
            if opened is not None:
                problems.append((line(opened[0].start()), "unclosed_fact", f"[fact.{opened[0].group(1)}] has no [fact.end] before the next fact"))
            ft = FACT_TYPES.get(name)
            if ft is None and strict:
                fix = ("install the fact pack: pip install 'bowerbird-mcp[fact-pack]'" if name in PACK else ", ".join("fact." + k for k in FACT_TYPES))
                problems.append((line(t.start()), "unknown_fact_kind", f"[fact.{name}] is not a kind of fact | fix: {fix}"))
            pos, bad_meta, span = t.end(), None, (-1, -1)
            meta: Any = {}
            if masked[pos:pos + 1] == "{":
                stop = brace_end(masked, pos)
                try:
                    meta = yaml.safe_load(text[pos:stop]) if stop > 0 else None
                except yaml.YAMLError:
                    meta = None
                if not isinstance(meta, dict):
                    bad_meta, meta = "its {metadata} is not a JSON or YAML mapping that closes", {}
                meta = {k: v.isoformat() if isinstance(v, (dt.date, dt.datetime)) else v for k, v in meta.items()}  # YAML reads 2026-11-23 as a date; JSON cannot hold one
                span = (pos, stop) if stop > 0 and not bad_meta else (-1, -1)
                pos = stop if stop > 0 else pos + 1
            src = SOURCE.match(masked, pos) if not bad_meta else None
            if bad_meta and ft:
                problems.append((line(t.start()), "bad_fact", f"[fact.{name}] {bad_meta} | fix: [fact.{name}]{{by: me}}({ft.sample}) the claim [fact.end]"))
            elif src is None and ft:
                problems.append((line(t.start()), "bad_fact", f"[fact.{name}] needs its source in parentheses right after it | fix: [fact.{name}]({ft.sample}) the claim [fact.end]"))
            opened = (t, src, meta, span)
            continue
        if opened is None:
            problems.append((line(t.start()), "stray_fact_end", "[fact.end] closes no fact"))
            continue
        (o, src, meta, span), opened = opened, None
        ft = FACT_TYPES.get(o.group(1))
        if (ft is None and strict) or src is None:
            continue
        kind, source, where = o.group(1), source_text(src.group(1)), line(o.start())
        claim = text[src.end():t.start()].strip()
        if source is None:
            problems.append((where, "bad_fact", f"[fact.{kind}] its source is not a JSON string or array of strings | fix: [fact.{kind}]([\"a\", \"b\"]) the claim [fact.end]"))
            continue
        if ft and (bad := ft.valid(source)):
            problems.append((where, "bad_fact", f"[fact.{kind}] {bad} | fix: [fact.{kind}]({ft.sample}) the claim [fact.end]"))
            continue
        if not claim:
            problems.append((where, "bad_fact", f"[fact.{kind}] has no words to check | fix: put the claim between the source and [fact.end]"))
            continue
        fp = fact_id(kind, source, claim)
        mid = meta.get("id")
        num = mid if isinstance(mid, int) and not isinstance(mid, bool) and mid >= 1 else None
        if num is not None and any(x.id == str(num) for x in blocks):
            problems.append((where, "duplicate_fact_id", f"[fact.{kind}] id {num} is already used by another fact in this document | fix: give it the next number (`fix` does)"))
        blocks.append(Block(kind, source, claim, where, line(t.start()), str(num) if num is not None else fp, o.start(), t.end(), meta, span, fp))
    if opened is not None:
        problems.append((line(opened[0].start()), "unclosed_fact", f"[fact.{opened[0].group(1)}] has no [fact.end] | fix: close it with [fact.end]"))
    if "(#fact." in masked or any(True for _ in fact_fences(text)):
        more, bad = parse_cited(text, masked, strict, blocks)
        blocks, problems = sorted(blocks + more, key=lambda b: b.start), problems + bad
    return blocks, problems


def fact_fences(text: str) -> list:
    """[(start, end, body start, body)] for each `yaml fact` fence outside any other code: the places citations live. Found by the same tokens `mask` uses, so a fence shown as an example inside a bigger one is not one."""
    out = []
    for m in CODE.finditer(text):
        g = m.group()
        if g[:3] in ("```", "~~~") and (h := FENCE_HEAD.match(g)):
            out.append((m.start(), m.end(), m.start() + h.end(), g[h.end():-3]))
    return out


def records_of(text: str, strict: bool) -> tuple:
    """({number: (kind, source, meta, (start, end), line)}, problems) from the `yaml fact` fences: each holds a list of records, `- id: 3` then `kind`, `source` and the metadata keys
    (by, at, confidence, ...). The span is the record's own text, so a check can stamp its `last_checked` without rewriting the rest."""
    recs: dict = {}
    problems: list = []
    for _, _, base, body in fact_fences(text):
        line = lambda i, base=base: text.count("\n", 0, base + i) + 1
        try:
            node, data = yaml.compose(body), yaml.safe_load(body)
        except yaml.YAMLError as e:
            problems.append((line(0), "bad_fact", f"a yaml fact fence is not valid YAML ({str(e).splitlines()[0][:80]}) | fix: a list of records: `- id: 3`, `kind: file`, `source: a.sh#L1`"))
            continue
        if data is None or node is None:
            continue
        if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
            problems.append((line(0), "bad_fact", "a yaml fact fence holds a list of records | fix: `- id: 3` then `kind:` and `source:` on the lines below it"))
            continue
        for r, nd in zip(data, node.value):
            where, n = line(nd.start_mark.index), r.get("id")
            kind, src = r.get("kind"), r.get("source")
            if not (isinstance(n, int) and not isinstance(n, bool) and n >= 1 and isinstance(kind, str) and src is not None):
                problems.append((where, "bad_fact", "a record needs id (a whole number), kind and source | fix: - id: 3, kind: file, source: a.sh#L1"))
                continue
            ft = FACT_TYPES.get(kind)
            source = " ".join(src) if isinstance(src, list) and src and all(isinstance(x, str) for x in src) else " ".join(str(src).split())
            if ft is None and strict:
                fix = "install the fact pack: pip install 'bowerbird-mcp[fact-pack]'" if kind in PACK else ", ".join(FACT_TYPES)
                problems.append((where, "unknown_fact_kind", f"record {n}: {kind!r} is not a kind of fact | fix: {fix}"))
            elif ft and (why := ft.valid(source)):
                problems.append((where, "bad_fact", f"record {n}: {why} | fix: source like {ft.sample}"))
            elif n in recs:
                problems.append((where, "duplicate_fact_id", f"record {n} is written twice on this page | fix: one record for each number"))
            else:
                meta = {k: v.isoformat() if isinstance(v, (dt.date, dt.datetime)) else v for k, v in r.items() if k not in ("kind", "source")}
                recs[n] = (kind, source, meta, (base + nd.start_mark.index, base + nd.end_mark.index), where)
    return recs, problems


def parse_cited(text: str, masked: str, strict: bool, taken: list) -> tuple:
    """(blocks, problems) for the cited form: the claim in the prose, a link `[the words](#fact.3)`, and its citation, a record with `id: 3` in a `yaml fact` fence (usually under Works cited).
    The number pairs them. The record holds no words: the claim is the link text. `taken` are the blocks of the old form already found (a number may not be used twice)."""
    line = lambda pos: text.count("\n", 0, pos) + 1
    recs, problems = records_of(text, strict)
    claims: dict = {}
    for m in CLAIM.finditer(masked):
        n, i, depth = int(m.group(1)), m.start() - 1, 1
        while i >= 0:  # back to the `[` that opens the link text, counting nested brackets, within the paragraph
            c = masked[i]
            if masked[i - 1:i] != "\\":
                depth += (c == "]") - (c == "[")
            if depth == 0:
                break
            if c == "\n" and masked[i - 1:i] == "\n":
                i = -1
                break
            i -= 1
        if i < 0 or depth or masked[i - 1:i] == "!":
            problems.append((line(m.start()), "bad_fact", f"(#fact.{n}) is not the end of a link | fix: write [the words](#fact.{n}) in one paragraph"))
            continue
        if n in claims:
            problems.append((line(i), "duplicate_fact_id", f"claim {n} is written twice on this page | fix: one claim for each number"))
        else:
            claims[n] = (text[i + 1:m.start()].strip(), i, m.end(), line(i), line(m.start()))
    blocks: list = []
    for n in sorted(set(claims) | set(recs)):
        if n not in recs:
            problems.append((claims[n][3], "bad_fact", f"[..](#fact.{n}) has no record | fix: add `- id: {n}`, `kind:` and `source:` to a `yaml fact` fence"))
        elif n not in claims:
            problems.append((recs[n][4], "bad_fact", f"record {n} has no claim in the prose | fix: write [the words](#fact.{n}) where the page says it"))
        elif any(x.id == str(n) for x in taken):
            problems.append((recs[n][4], "duplicate_fact_id", f"id {n} is already used by another fact in this document | fix: give it the next number"))
        elif not claims[n][0]:
            problems.append((claims[n][3], "bad_fact", f"[](#fact.{n}) has no words to check | fix: put the claim in the link text"))
        else:
            kind, source, meta, span, _ = recs[n]
            claim, cs, ce, l1, l2 = claims[n]
            blocks.append(Block(kind, source, claim, l1, l2, str(n), cs, ce, {**meta, "id": n}, (-1, -1), fact_id(kind, source, claim), span))
    return blocks, problems


# ------------------------------------------------------------------ state: .facts.yaml beside the document


_STATE: dict = {}  # path -> ((size, mtime_ns), parsed state)


def read_state(d: Path) -> dict:
    """{(file, id): entry} from the .facts.yaml in folder d; {} when there is none."""
    f = Path(d) / STATE
    try:
        sig = (f.stat().st_size, f.stat().st_mtime_ns)
    except OSError:
        return {}
    if (hit := _STATE.get(f)) and hit[0] == sig:  # a seal check asks once per file; parsing the same yaml each time cost 13 s of 16
        return dict(hit[1])
    try:
        es = yaml.load(f.read_text(encoding="utf-8"), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader)) or []
        assert isinstance(es, list) and all(isinstance(e, dict) and e.get("file") and e.get("id") for e in es)
    except (yaml.YAMLError, AssertionError, OSError):
        raise ValueError(f"{f} is malformed | fix: it is a list of lines like `- {{file: a.md, id: ..., status: checked, at: ...}}`")
    _STATE[f] = sig, {(str(e["file"]), str(e["id"])): e for e in es}
    return dict(_STATE[f][1])


def write_state(d: Path, state: dict) -> None:
    keys = ("file", "id", "kind", "source", "status", "method", "at", "value", "drifted_at", "fp")
    lines = ["- " + yaml.safe_dump({k: str(e[k]) if k in ("at", "drifted_at") else e[k] for k in keys if e.get(k) is not None},
                                   default_flow_style=True, sort_keys=False, allow_unicode=True, width=10 ** 6).strip()
             for _, e in sorted(state.items())]
    (Path(d) / STATE).write_text("# .facts.yaml: the last check of each fact block in these documents (`factcheck`). Commit it.\n"
                                 + "\n".join(lines) + "\n", encoding="utf-8")


def record(d: Path, file: str, fid: str, kind: str, source: str, status: str, method: str, at: str, value=None, fp: str | None = None) -> dict:
    """Note a check of the fact `fid` (a block's id, or the id of a `sources` entry) of `file`. A drift is remembered (drifted_at)
    even after a later check passes: only a review made after it holds again. The state lives here, never in the document: a check
    that found nothing wrong must not change the bytes a human's review is bound to."""
    st = read_state(d)
    old = st.get((file, fid), {})
    e = {"file": file, "id": fid, "kind": kind, "source": source, "status": status, "method": method, "at": at}
    if value is not None:
        e["value"] = value
    if fp:
        e["fp"] = fp
    if status == "drifted":
        e["drifted_at"] = at
    elif old.get("drifted_at"):
        e["drifted_at"] = old["drifted_at"]
    st[(file, fid)] = e
    write_state(d, st)
    return e


def drift_time(d: Path, file: str):
    """The latest time a block of `file` drifted (an ISO string), or None."""
    ts = [str(e["drifted_at"]) for (f, _), e in read_state(d).items() if f == file and e.get("drifted_at")]
    return max(ts, default=None)


def status_of(d: Path, file: str, b: Block) -> dict:
    """The block's last check: {status: unchecked|checked|drifted, at, method}."""
    e = read_state(d).get((file, b.id))
    if e and e.get("fp") and b.fp and e["fp"] != b.fp:  # the words or the source changed since this fact was checked: it is unchecked again
        e = None
    return {"status": e["status"], "at": e.get("at"), "method": e.get("method")} if e else {"status": "unchecked", "at": None, "method": None}


def rename_state(d: Path, file: str, moved: dict) -> None:
    """Move the checks of `file` from the old ids to the new ones ({old: new}), the fingerprint kept: a fact that was numbered keeps its history."""
    st = read_state(d)
    out = {k: v for k, v in st.items() if not (k[0] == file and k[1] in moved)}
    for (f, i), e in st.items():
        if f == file and i in moved:
            out[(f, moved[i])] = {**e, "id": moved[i], "fp": e.get("fp") or i}
    if out != st:
        write_state(d, out)


# ------------------------------------------------------------------ showing: a badge in the text, a bibliography of the page's facts


def state_label(st: dict) -> str:
    when = f" {str(st['at'])[:10]}" if st["at"] else ""
    label = {"unchecked": "not yet checked", "checked": f"checked{when}", "drifted": f"drifted{when}"}[st["status"]]
    return label + (f" ({st['method']})" if st["method"] and st["status"] != "unchecked" else "")


def render(markdown: str, folder: Path, name: str) -> tuple:
    """(the markdown with each fact block shown as a quotation, or as its claim inline, with a badge of its last check that links to its entry in the
    bibliography, and the entries): [{n, kind, source, claim, line, status, at, method, label}]. The state is read from the .facts.yaml in folder;
    nothing is written. The one place the docs hook and `serve` both ask, so the two show the same."""
    blocks, _ = parse(markdown, strict=False)
    entries: list = []
    edits: list = []  # (start, end, what it becomes): a block's one span, or a cited fact's claim (shown) and its citation (gone)
    for n, b in enumerate(blocks, 1):
        st = status_of(folder, name, b)
        label = state_label(st)
        entries.append({"n": n, "id": b.id, "kind": b.kind, "source": b.source, "claim": b.claim, "line": b.line, "meta": b.meta, "due": due(b.meta, st), **st, "label": label})
        badge = f'<a class="fact-badge" data-state="{st["status"]}" href="#fact-{n}" id="fact-ref-{n}">{html.escape(label)}</a>'
        if b.line == b.end_line:  # an inline fact: the claim, then its state (an address links the claim; a server and key read before it)
            shown = f"[{b.claim}]({b.source}) {badge}" if b.kind == "url" else f"{b.source} {b.claim} {badge}"
            if b.cite[0] >= 0:  # a cited fact: the source is in the list below, so the prose keeps its own words
                shown = f"{b.claim} {badge}"
        else:
            quote = "\n".join("> " + ln if ln.strip() else ">" for ln in b.claim.splitlines())
            link = f'<a href="{html.escape(b.source)}">source</a>' if b.kind == "url" else html.escape(b.source)
            shown = f"{quote}\n>\n> {badge} {link}"
        edits.append((b.start, b.end, shown))
    edits += [(a, z + (markdown[z:z + 1] == "\n"), "") for a, z, _, _ in fact_fences(markdown)]  # the citations are the Facts list below the page
    out, pos = [], 0
    for s, e, what in sorted(edits):
        out += [markdown[pos:s], what]
        pos = e
    return "".join(out) + markdown[pos:], entries


def meta_html(m: dict) -> str:
    """A fact's metadata as one small line: who and when, how sure, a note, the tags, then any other key as `key: value`."""
    if not m:
        return ""
    bits = [f"by {m['by']}"] if m.get("by") else []
    bits += [f"as of {str(m['as_of'])[:10]}"] if m.get("as_of") else []
    bits += [f"written {str(m['at'])[:10]}"] if m.get("at") else []
    bits += [f"last checked {str(m['last_checked'])[:10]}"] if m.get("last_checked") else []
    bits += [f"confidence {m['confidence']}"] if m.get("confidence") is not None else []
    bits += [", ".join(f"#{x}" for x in m["tags"])] if isinstance(m.get("tags"), list) and m["tags"] else []
    bits += [f"{k}: {v}" for k, v in m.items() if k not in STD_META]
    note = f"<br><small>{html.escape(str(m['note']))}</small>" if m.get("note") else ""
    return f'<small class="fact-meta">{html.escape(" · ".join(map(str, bits)))}</small>{note}<br>' if bits or note else ""


def bibliography(entries: list, extra=None) -> str:
    """The page's facts as an HTML list, one entry per block, each with the id its badge links to: kind, source, state, the line, the claim.
    extra(entry) is HTML for the card's foot (serve puts its Check button there)."""
    if not entries:
        return ""
    items = []
    for e in entries:
        src = f'<a href="{html.escape(e["source"])}">{html.escape(e["source"])}</a>' if e["kind"] == "url" else f"<code>{html.escape(e['source'])}</code>"
        claim = html.escape(" ".join(e["claim"].split())[:220])
        items.append(f'<li id="fact-{e["n"]}" class="fact-card" data-n="{e["n"]}" tabindex="0"><span class="fact-kind">{html.escape(e["kind"])}</span>{" #" + e["id"] if str(e["id"]).isdigit() else ""} {src}<br>'
                     f'<span class="fact-badge" data-state="{e["status"]}">{html.escape(e["label"])}</span> <small>line {e["line"]}{" · due for a check" if e.get("due") else ""} · <a class="fact-back" href="#fact-ref-{e["n"]}">↩ jump to it in the text</a></small><br>'
                     f'{meta_html(e.get("meta") or {})}<q>{claim}</q>{extra(e) if extra else ""}</li>')
    return f'<section class="fact-bib" id="facts"><h2>Facts</h2><ol>{"".join(items)}</ol></section>'


# ------------------------------------------------------------------ checking


class _Text(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        self.skip += tag in ("script", "style")
        self.out.append(" ")

    def handle_endtag(self, tag):
        self.skip -= tag in ("script", "style") and self.skip > 0
        self.out.append(" ")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def page_fetch(url: str, timeout: int = 20, limit: int = 2_000_000) -> tuple:
    """(the text of the page at url, the address it was finally served from): scripts, styles and markup dropped. http and https only; at most `limit` bytes. The final address
    differs from url when the page redirected, which a caller may refuse (a login, a block).
    shortcut: a page built by script in the browser has no text here, and one behind a login is not fetched; the caller says so when a page has almost no words."""
    if not re.match(r"https?://", url):
        raise ValueError(f"{url} is not an http or https address")
    req = urllib.request.Request(url, headers={"User-Agent": "bowerbird-mcp factcheck", "Accept": "text/html,text/plain,*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw, kind, final = r.read(limit), r.headers.get("Content-Type", ""), r.geturl()
    text = raw.decode("utf-8", errors="replace")
    if "html" not in kind and not text.lstrip().startswith("<"):
        return text, final
    p = _Text()
    p.feed(text)
    return html.unescape(" ".join(p.out)), final


def page_text(url: str, timeout: int = 20, limit: int = 2_000_000) -> str:
    """The text of the page at url: `page_fetch` without the address."""
    return page_fetch(url, timeout, limit)[0]


def paragraphs(claim: str) -> list:
    return [p for p in re.split(r"\n\s*\n", claim) if p.strip()]


def check_literal(claim: str, text: str) -> tuple:
    """(found, total): how many paragraphs of the claim still appear in text, ignoring shape (whitespace, case, code ticks)."""
    hay, ps = norm(text), paragraphs(claim)
    return sum(norm(p) in hay for p in ps), len(ps)


def dotted(obj, path: str):
    """obj[a][b][0] for "a.b.0"; the whole obj when path is empty."""
    for part in filter(None, path.split(".")):
        obj = obj[int(part)] if isinstance(obj, list) else obj[part]
    return obj


async def call_mcp(spec: dict, tool: str, args: dict, timeout: int = 60) -> str:
    """The text a tool of the MCP server `spec` (a .mcp.json entry) returns for args: bowerbird as an MCP client over stdio."""
    import asyncio

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=spec["command"], args=list(spec.get("args", [])), env=spec.get("env") or None)

    async def run():
        async with stdio_client(params) as (rd, wr), ClientSession(rd, wr) as session:
            await session.initialize()
            res = await session.call_tool(tool, args)
            text = "\n".join(c.text for c in res.content if getattr(c, "text", None) is not None)
            if res.isError:
                raise ValueError(f"{tool} failed: {text[:200]}")
            return text
    return await asyncio.wait_for(run(), timeout)


def watched(text: str, path: str) -> str:
    """The value at `path` of a tool's JSON result (the whole text when it is not JSON or no path is given), as a string."""
    try:
        value = dotted(json.loads(text), path) if path else text
    except (ValueError, KeyError, IndexError, TypeError):
        raise ValueError(f"the result has nothing at {path!r} | fix: set `watch` in bower.yaml to a path in the tool's result")
    return value if isinstance(value, str) else json.dumps(value, sort_keys=True, ensure_ascii=False)
