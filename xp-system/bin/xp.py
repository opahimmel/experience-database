#!/usr/bin/env python3
"""xp.py: write path, checks and search for .xp/db.jsonl and .xp/todo.jsonl (standard library only).

Write:   xp '<json>'|-   todo '<json>'|-
         status <id> <status> [--text T] [--by ID] [--date YYYY-MM-DD]
         delete <id> [--into TARGET] [--xp|--todo]
Read:    search <words> [--full] [--xp|--todo]   map [domain] [--all]   open [--all]
Check:   check [--changed]   hook   --selftest

German aliases still work: loesch such karte offen pruefe, --voll --nach --alle --geaendert --durch --datum --selbsttest.
"""
import collections
import contextlib
import datetime
import difflib
import fcntl
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unicodedata

MAX_NOTE, MAX_NOTE_HUB, HUB_LINKS = 600, 900, 5
MAX_TODO_OPEN, MAX_TODO_PLAN, MAX_TODO_CLOSED = 450, 900, 350
MAX_KW_XP, MAX_KW_TODO = 8, 5
MAX_FIRST_SENTENCE, APPEND_FROM, GREP_MAX, IN_PROGRESS_MAX = 160, 200, 8000, 2
FRESH_SEC = 20  # how long after a change the hook checks
MAX_CLAUDE_LINES = 40  # limit from /update-claude-file
MAX_CLAUDE_DATES = 5  # ponytail: estimate; more dates = states/decisions that belong in XP or a log

FILE = {"xp": "db.jsonl", "todo": "todo.jsonl"}
TEXT = {"xp": "note", "todo": "task"}
# Data field and status names stay German so existing databases keep working.
FIELDS = {
    "xp": ["id", "keywords", "note", "files", "updated", "alt"],
    "todo": ["id", "status", "task", "keywords", "schicht", "xp_ref", "created", "done", "ersetzt_durch"],
}
FIELD_NAMES = {k for fields in FIELDS.values() for k in fields}
RANK = {"in_progress": 0, "pending": 1, "nach-bedarf": 3, "done": 4, "ersetzt": 5}  # project-specific status: 2
CLOSED = ("done", "ersetzt")
PLAN_KW = ("fertig-kriterium", "done-criterion")

ALIASES = {"loesch": "delete", "such": "search", "karte": "map", "offen": "open", "pruefe": "check", "--selbsttest": "--selftest"}
FLAG_ALIASES = {"--voll": "--full", "--nach": "--into", "--alle": "--all", "--geaendert": "--changed", "--durch": "--by", "--datum": "--date"}

KW_OK = re.compile(r"[a-z0-9][a-z0-9 ._+:/-]*")
PLAN_TAG = re.compile(r"(.+-plan|fertig-kriterium|done-criterion|etappe|stage|q\d+)")
LINK = re.compile(r"\[\[([^\]]+)\]\]")
STAMP = re.compile(
    r"20\d\d-"
    r"|(GEMESSEN|STAND|KORRIGIERT|UPDATE|BEHOBEN|MEASURED|STATUS|CORRECTED|FIXED)\b"
    r"|(?i:gemessen|stand|korrigiert|update|behoben|measured|status|corrected|fixed)\s*(?::|\(|20\d\d)"
)
SENTENCE_END = re.compile(r"[.!?](?=\s|$)")
TRANSLIT = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
REASONS = [
    (r"(note|task) \d+ chars", "text limit"),
    (r"old text", "appending"),
    (r"first sentence", "first sentence"),
    (r"text starts", "sentence start"),
    (r"keywords", "keywords"),
    (r"link", "links"),
    (r"xp_ref", "xp_ref"),
    (r"ersetzt_durch", "ersetzt_durch"),
    (r"status", "status"),
]


class XpError(Exception):
    pass


def today():
    return datetime.date.today().isoformat()


def norm(s):
    return unicodedata.normalize("NFC", str(s)).lower().translate(TRANSLIT)


def as_list(d, field):
    return d.get(field) if isinstance(d.get(field), list) else []


def text_of(d, kind):
    return str(d.get(TEXT[kind]) or "")


def domain_of(i):
    return i.split(":")[0] if ":" in i else "(none)"


def normkw(kw):
    return list(dict.fromkeys(norm(k).strip() for k in kw))


def sort_key(kind, d):
    return (0, d["id"]) if kind == "xp" else (RANK.get(d.get("status"), 2), d["id"])


def first_sentence(t):
    """First sentence for the rule: colon and semicolon end it too."""
    t = t.strip()
    m = re.search(r"[.:;!?](?=\s|$)", t)
    return t[: m.end()] if m else t


def preview(t, n=110):
    """Display: up to the first sentence end after 30 characters."""
    t = LINK.sub("", t).strip()
    m = SENTENCE_END.search(t, 30)
    t = " ".join((t[: m.end()] if m else t).split())
    return t if len(t) <= n else t[: n - 1] + "…"


def reason(message):
    """Rejection reason as a category (for replay scripts)."""
    rest = re.sub(r"^rejected \S+: ", "", message)
    return next((r for pattern, r in REASONS if re.match(pattern, rest)), "required field/type")


def find_root(path):
    """Nearest folder with .xp/ upwards, but never past its own git root."""
    p = os.path.abspath(path)
    while True:
        if os.path.isdir(p + "/.xp"):
            return p
        if os.path.exists(p + "/.git") or p == "/":
            return None
        p = os.path.dirname(p)


def parse(raw, name):
    """Raw lines to (valid objects, problems)."""
    objs, probs, ids = [], [], {}
    for n, z in enumerate(raw, 1):
        try:
            d = json.loads(z)
            assert isinstance(d, dict) and isinstance(d.get("id"), str)
        except Exception:
            probs.append(f"{name} line {n}: not valid JSON with an id. Repair the line.")
            continue
        if d["id"] in ids:
            probs.append(f"{name} line {n}: duplicate ID {d['id']} (also line {ids[d['id']]}). Remove one.")
        ids[d["id"]] = n
        objs.append(d)
    return objs, probs


def load_file(path):
    """(raw lines, objects, problems); a missing file is empty."""
    try:
        with open(path, encoding="utf-8", newline="") as fh:
            raw = fh.read().split("\n")
    except FileNotFoundError:
        return [], [], []
    raw = raw[:-1] if raw[-1] == "" else raw
    return (raw, *parse(raw, os.path.basename(path)))


def load(root):
    return {kind: load_file(os.path.join(root, ".xp", FILE[kind])) for kind in FILE}


@contextlib.contextmanager
def lock(root):
    fd = os.open(os.path.join(root, ".xp"), os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def write_atomic(path, raw):
    # ponytail: no fsync, os.replace is enough against half-written files; git covers power loss
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
        fh.write("".join(z + "\n" for z in raw))
    os.chmod(tmp, os.stat(path).st_mode & 0o777 if os.path.exists(path) else 0o644)
    os.replace(tmp, path)


def upsert_line(kind, raw, objs, d):
    """Upsert. Same sort key: the line stays in place; otherwise before the first line with a larger key."""
    z = json.dumps(d, ensure_ascii=False)
    i = next((i for i, o in enumerate(objs) if o["id"] == d["id"]), None)
    if i is not None:
        if sort_key(kind, objs[i]) == sort_key(kind, d):
            raw[i], objs[i] = z, d
            return
        del raw[i], objs[i]
    key = sort_key(kind, d)
    j = next((j for j, o in enumerate(objs) if sort_key(kind, o) > key), len(objs))
    raw.insert(j, z)
    objs.insert(j, d)


def context_of(xo, to):
    """What the checks need to know about the existing entries."""
    alt_to_id = {a: d["id"] for d in xo for a in as_list(d, "alt")}
    links = {}
    for d in xo:  # once per source note, self-links do not count
        for target in {alt_to_id.get(t, t) for t in LINK.findall(text_of(d, "xp"))} - {d["id"]}:
            links[target] = links.get(target, 0) + 1
    xp_ids, todo_ids = {d["id"] for d in xo}, {d["id"] for d in to}
    keywords = {k for d in xo for k in as_list(d, "keywords")}
    return {
        "xp": xp_ids,
        "todo": todo_ids,
        "links": links,
        "targets": xp_ids | set(alt_to_id) | todo_ids,
        "refs": xp_ids | set(alt_to_id) | keywords,
        "status": collections.Counter(d.get("status") for d in to),
    }


def dead_refs(xo, to):
    """Dead references in both files."""
    u = context_of(xo, to)
    f = []
    for kind, ds in (("xp", xo), ("todo", to)):
        for d in ds:
            for x in dict.fromkeys(LINK.findall(text_of(d, kind))):
                if x not in u["targets"]:
                    f.append(f"{FILE[kind]} {d['id']}: dead link [[{x}]]")
    for d in to:
        if d.get("xp_ref") is not None and norm(d["xp_ref"]) not in u["refs"] and str(d["xp_ref"]) not in u["refs"]:
            f.append(f"todo.jsonl {d['id']}: dead xp_ref {d['xp_ref']}")
        if d.get("ersetzt_durch") is not None and d["ersetzt_durch"] not in u["todo"]:
            f.append(f"todo.jsonl {d['id']}: dead ersetzt_durch {d['ersetzt_durch']}")
    return f


def limit_for(kind, d, u):
    if kind == "xp":
        return MAX_NOTE_HUB if u["links"].get(d["id"], 0) >= HUB_LINKS else MAX_NOTE
    if d.get("status") in CLOSED:
        return MAX_TODO_CLOSED
    return MAX_TODO_PLAN if set(PLAN_KW) & set(normkw(as_list(d, "keywords"))) else MAX_TODO_OPEN


def check_text(kind, new, old, u, closing):
    i, field = new["id"], TEXT[kind]
    t, a = new.get(field), (old or {}).get(field)
    if not isinstance(t, str) or not t.strip():
        return [f"rejected {i}: {field} missing or empty. Give a text."]
    if t == a and not closing:
        return []
    # Legacy text may be corrected as long as it does not grow; closing stays strict.
    legacy = isinstance(a, str) and not closing
    closed = kind == "todo" and new.get("status") in CLOSED
    f = []
    allowed = limit_for(kind, new, u)
    if len(t) > allowed and not (legacy and len(t) <= len(a)):
        hint = "Set a short closing text with --text." if closed else "Rewrite, or split into two entries."
        f.append(f"{field} {len(t)} chars, allowed {allowed}. {hint}")
    old_bare, new_bare = LINK.sub("", a if isinstance(a, str) else ""), LINK.sub("", t)
    if len(old_bare) >= APPEND_FROM and old_bare in new_bare and len(new_bare) > len(old_bare):
        f.append("old text was only extended. Rewrite the state instead of appending.")
    s = first_sentence(t)
    if len(s) > MAX_FIRST_SENTENCE and not (legacy and len(s) <= len(first_sentence(a))):
        f.append(f"first sentence {len(s)} chars, allowed {MAX_FIRST_SENTENCE}. Put the core statement in a short first sentence.")
    if STAMP.match(t.lstrip()) and not closed and not (legacy and STAMP.match(a.lstrip())):
        f.append("text starts with a date or stamp word (MEASURED, STATUS ...). Statement first, the date belongs in the field.")
    for x in dict.fromkeys(LINK.findall(t)):
        if x not in u["targets"] | {i}:
            f.append(f"link [[{x}]] unknown. Use an XP ID, alt value or to-do ID.")
    return [f"rejected {i}: {m}" for m in f]


def check_keywords(kind, new, old):
    i, k = new["id"], new.get("keywords")
    if old is not None and k == old.get("keywords"):
        return []
    if not isinstance(k, list) or not all(isinstance(x, str) for x in k):
        return [f"rejected {i}: keywords must be a list of strings."]
    k = normkw(k)
    f = []
    if kind == "xp" and not 3 <= len(k) <= MAX_KW_XP:
        f.append(f"keywords {len(k)}, allowed 3 to {MAX_KW_XP}. Choose fitting keywords.")
    if kind == "todo":
        own = [x for x in k if not PLAN_TAG.fullmatch(x)]
        if len(k) < 2 or len(own) > MAX_KW_TODO:
            f.append(f"keywords {len(own)}, allowed 2 to {MAX_KW_TODO} plus plan tags. Choose fitting keywords.")
    for x in k:
        if not KW_OK.fullmatch(x):
            f.append(f'keywords: "{x}" invalid, allowed a-z 0-9 and . _ + : / - (spaces inside too). Rephrase.')
        if x in FIELD_NAMES:
            f.append(f'keywords: "{x}" is a field name, its grep would hit every line. Choose another word.')
    return [f"rejected {i}: {m}" for m in f]


def check_xp(new, old, u):
    return check_keywords("xp", new, old) + check_text("xp", new, old, u, False)


def check_todo(new, old, u):
    i, s, a = new["id"], new.get("status"), old or {}
    closing = s in CLOSED and a.get("status") not in CLOSED
    f = check_keywords("todo", new, old) + check_text("todo", new, old, u, closing)
    if not isinstance(s, str) or not s:
        f.append(f"rejected {i}: status missing. Give a status.")
    elif s != a.get("status") and s not in RANK and u["status"][s] < 2:  # the line itself counts
        known = ", ".join(sorted(set(RANK) | {x for x in u["status"] if x and x != s}))
        f.append(f'rejected {i}: status "{s}" unknown. Allowed: {known}. Permanent new status: add it to RANK in xp.py.')
    r, by = new.get("xp_ref"), new.get("ersetzt_durch")
    if r is not None and r != a.get("xp_ref") and str(r) not in u["refs"] and norm(r) not in u["refs"]:
        f.append(f'rejected {i}: xp_ref "{r}" is neither an XP ID nor an alt value nor an XP keyword. Pick an existing one or null.')
    if s == "ersetzt" and (s != a.get("status") or by != a.get("ersetzt_durch")) and by not in u["todo"]:
        f.append(f"rejected {i}: ersetzt_durch missing or not a to-do ID. Give it with --by <id>.")
    return f


CHECKS = {"xp": check_xp, "todo": check_todo}


def build(kind, old, g):
    """Overlay the existing line with the input fields; keywords normalized, fields in fixed order."""
    old_d = old or {}
    d = {**old_d, **g}
    if isinstance(g.get("keywords"), list):
        d["keywords"] = normkw(g["keywords"])
    d.pop("file_hash", None)
    if kind == "xp":
        if old is None:
            d.setdefault("files", [])
        if old is None or d.get("note") != old.get("note"):
            d["updated"] = today()
    else:
        if old is None:
            d = {"status": "pending", "created": today(), "done": None, "xp_ref": None, **d}
        was_closed, is_closed = old_d.get("status") in CLOSED, d.get("status") in CLOSED
        if is_closed and not was_closed and "done" not in g:
            d["done"] = today()
        if was_closed and not is_closed and "done" not in g:  # reopened
            d["done"] = None
        if old_d.get("status") == "ersetzt" and d.get("status") != "ersetzt" and "ersetzt_durch" not in g:
            d.pop("ersetzt_durch", None)
    return {**{k: d[k] for k in FIELDS[kind] if k in d}, **{k: v for k, v in d.items() if k not in FIELDS[kind]}}


def write_entries(root, kind, inputs, existing_only=False):
    with lock(root):
        D = load(root)
        problems = D["xp"][2] + D["todo"][2]
        if problems:
            raise XpError("\n".join(f"rejected: {p} Nothing written." for p in problems))
        raw, objs = D[kind][0][:], D[kind][1][:]
        old = {o["id"]: o for o in objs}
        merged = {}
        for g in inputs:
            if existing_only and g["id"] not in old:
                raise XpError(f"rejected {g['id']}: to-do does not exist. Create it with xp.py todo.")
            merged[g["id"]] = {**merged.get(g["id"], {}), **g}
        new = {i: build(kind, old.get(i), g) for i, g in merged.items()}
        no_hash = lambda d: {k: v for k, v in (d or {}).items() if k != "file_hash"}
        changed_ = {i: d for i, d in new.items() if d != no_hash(old.get(i))}
        for d in changed_.values():
            upsert_line(kind, raw, objs, d)
        u = context_of(objs if kind == "xp" else D["xp"][1], objs if kind == "todo" else D["todo"][1])
        errors = [m for i, d in changed_.items() for m in CHECKS[kind](d, old.get(i), u)]
        if errors:
            raise XpError("\n".join(errors + ["Nothing written."]))
        if kind == "xp":
            for i, d in changed_.items():
                if d.get("files") != (old.get(i) or {}).get("files"):
                    for path in as_list(d, "files"):
                        if not os.path.exists(os.path.join(root, str(path))):
                            print(f"Warning {i}: file {path} not found.", file=sys.stderr)
        if changed_:
            write_atomic(os.path.join(root, ".xp", FILE[kind]), raw)
    for i in new:
        word = "written" if i in changed_ else "unchanged"
        print(f"{word} {i}" + (" (new)" if i in changed_ and i not in old else ""))
    return 0


def cmd_write(root, kind, a):
    if len(a) != 1:
        raise XpError(f"xp.py {kind} '<json>'  or  xp.py {kind} -  (JSON lines from stdin)")
    inputs = []
    for n, z in enumerate(sys.stdin.read().split("\n") if a[0] == "-" else [a[0]], 1):
        if not z.strip():
            continue
        try:
            g = json.loads(z)
            assert isinstance(g, dict) and isinstance(g.get("id"), str) and g["id"].strip() and " " not in g["id"]
        except Exception:
            raise XpError(f"rejected: input line {n} is not a JSON object with a valid id. Nothing written.")
        inputs.append(g)
    return write_entries(root, kind, inputs)


def opt(a, name):
    if name not in a:
        return None
    i = a.index(name)
    if i + 1 >= len(a):
        raise XpError(f"{name} needs a value.")
    value = a[i + 1]
    del a[i : i + 2]
    return value


def cmd_status(root, a):
    a = list(a)
    text, by, date = opt(a, "--text"), opt(a, "--by"), opt(a, "--date")
    # ponytail: only the date format is checked, not the calendar day
    if len(a) != 2 or (date and not re.fullmatch(r"\d{4}-\d\d-\d\d", date)):
        raise XpError("xp.py status <id> <status> [--text '<new task>'] [--by <id>] [--date YYYY-MM-DD]")
    g = {"id": a[0], "status": a[1]}
    if text is not None:
        g["task"] = text
    if by is not None:
        g["ersetzt_durch"] = by
    if date is not None and a[1] in CLOSED:
        g["done"] = date
    return write_entries(root, "todo", [g], True)


def cmd_delete(root, a):
    a = list(a)
    into = opt(a, "--into")
    only = "xp" if "--xp" in a else "todo" if "--todo" in a else None
    a = [x for x in a if x not in ("--xp", "--todo")]
    if len(a) != 1:
        raise XpError("xp.py delete <id> [--into <target-id>] [--xp|--todo]")
    i = a[0]
    with lock(root):
        D = load(root)
        problems = D["xp"][2] + D["todo"][2]
        if problems:
            raise XpError("\n".join(f"rejected: {p} Nothing written." for p in problems))
        kinds = [kind for kind in FILE if only in (None, kind) and any(o["id"] == i for o in D[kind][1])]
        if not kinds:
            raise XpError(f"rejected {i}: entry does not exist.")
        if len(kinds) > 1:
            raise XpError(f"rejected {i}: exists in XP and to-dos. Choose with --xp or --todo.")
        kind = kinds[0]
        if into and kind != "xp":
            raise XpError(f"rejected {i}: to-dos are superseded, not merged: xp.py status {i} ersetzt --by {into}")
        raw, objs = D[kind][0][:], D[kind][1][:]
        pos = next(n for n, o in enumerate(objs) if o["id"] == i)
        gone = objs[pos]
        del raw[pos], objs[pos]
        if into:
            target = next((o for o in objs if o["id"] == into), None)
            if target is None:
                raise XpError(f"rejected {i}: target {into} does not exist.")
            values = as_list(target, "alt") + [i] + as_list(gone, "alt")
            upsert_line("xp", raw, objs, build("xp", target, {"alt": list(dict.fromkeys(values))}))
        xo = objs if kind == "xp" else D["xp"][1]
        to = objs if kind == "todo" else D["todo"][1]
        new_dead = sorted(set(dead_refs(xo, to)) - set(dead_refs(D["xp"][1], D["todo"][1])))
        if new_dead:
            raise XpError(
                "\n".join(f"rejected {i}: otherwise {m}" for m in new_dead)
                + "\nRepoint the references first, or merge with --into <target>. Nothing written."
            )
        write_atomic(os.path.join(root, ".xp", FILE[kind]), raw)
    print(f"deleted {i}" + (f", findable via {into}" if into else ""))
    return 0


def full_entry(kind, d):
    fields = ("updated", "files") if kind == "xp" else ("status", "created", "done", "xp_ref")
    meta = [d.get(k) for k in fields]
    head = "  ".join(", ".join(map(str, m)) if isinstance(m, list) else str(m) for m in meta if m)
    return f"== {d['id']}  {head}\n{text_of(d, kind)}\nkeywords: {', '.join(map(str, as_list(d, 'keywords')))}"


def word_rank(x, i, alt, kw, t):
    if x == i or x in alt:
        return 0
    if x in i:
        return 1
    if x in kw:
        return 2
    if any(x in k for k in kw):
        return 3
    return 4 if x in t else None


def cmd_search(root, a):
    only = "xp" if "--xp" in a else "todo" if "--todo" in a else None
    words = norm(" ".join(x for x in a if not x.startswith("--"))).split()
    if not words:
        raise XpError("xp.py search <words> [--full] [--xp|--todo]  (closed to-dos only with --todo)")
    D, hits = load(root), []
    for kind in FILE:
        for d in D[kind][1] if only in (None, kind) else []:
            # No OR mode: search loops are batch lookups of known IDs, not a workaround for the AND search
            # (measured: only 2 of 192 loops followed an empty multi-word search)
            if only is None and d.get("status") in CLOSED:
                continue  # closed to-dos only with --todo: that is where the duplicate check runs
            i, t = norm(d["id"]), norm(text_of(d, kind))
            alt, kw = [norm(x) for x in as_list(d, "alt")], [norm(x) for x in as_list(d, "keywords")]
            ranks = [word_rank(x, i, alt, kw, t) for x in words]
            if None not in ranks:  # ponytail: rank is the sum of word ranks, no BM25
                hits.append((sum(ranks), d.get("status") in CLOSED, kind == "todo", d["id"], kind, d, 0 in ranks))
    for *_, kind, d, exact in sorted(hits, key=lambda h: h[:4])[:15]:
        if "--full" in a or exact:
            print(full_entry(kind, d))
        else:
            head = "XP" if kind == "xp" else f"TODO[{d.get('status')}]"
            print(f"{head} {d['id']} — {preview(text_of(d, kind))}")
    if len(hits) > 15:
        print(f"+{len(hits) - 15} more")
    if not hits:
        pool = sorted({norm(p) for kind in FILE for d in D[kind][1] for p in [d["id"]] + as_list(d, "keywords")})
        similar = list(dict.fromkeys(m for x in words for m in difflib.get_close_matches(x, pool, 5)))[:5]
        print("no match" + (f"; similar: {', '.join(similar)}" if similar else ""))
    return 0


def cmd_map(root, a):
    xo, doms = load(root)["xp"][1], {}
    for d in xo:
        doms.setdefault(domain_of(d["id"]), []).append(d)

    def lines(ds):
        return "\n".join(f"{d['id']} — {preview(text_of(d, 'xp'))}" for d in ds)

    name = [x for x in a if x != "--all"]
    if name:
        ds = next((v for k, v in doms.items() if norm(k) == norm(name[0])), None)
        print(lines(ds) if ds else f"no domain {name[0]}. Existing: {', '.join(sorted(doms))}")
    elif a:
        print("\n".join(f"[{k}]\n" + lines(ds) for k, ds in sorted(doms.items())))
    else:
        links = context_of(xo, [])["links"]
        for d in xo:
            if d["id"] in ("xp:map", "xp:karte"):  # optional project overview entry
                print(text_of(d, "xp"))
        for k, ds in sorted(doms.items()):
            top = sorted((d for d in ds if links.get(d["id"])), key=lambda d: (-links[d["id"]], d["id"]))[:2]
            print(f"{len(ds):4} {k}  " + ", ".join(d["id"] for d in top))
    return 0


def cmd_open(root, a):
    hidden = CLOSED + (() if "--all" in a else ("nach-bedarf",))
    rows = [d for d in load(root)["todo"][1] if d.get("status") not in hidden]
    for d in sorted(rows, key=lambda d: sort_key("todo", d)[0]):
        print(f"[{d.get('status')}] {d['id']} — {preview(text_of(d, 'todo'))}")
    return 0


SKIP_DIR = {".git", "node_modules", ".xp", "dist", "build", "target", "__pycache__", ".claude", ".venv"}
EXTENSIONS = (".py", ".ts", ".tsx", ".js", ".rs", ".go", ".json", ".md", ".sh")
CODE_EXTENSIONS = tuple(e for e in EXTENSIONS if e not in (".json", ".md"))  # docs show example markers
MARKER = re.compile(r"@xp:([A-Za-z0-9][\w.:-]*)")


def corpus(root, extensions=EXTENSIONS):
    # ponytail: naive text search over all code files; substring instead of word boundary, comments count as present
    parts = []
    for folder, ds, fs in os.walk(root):
        ds[:] = [d for d in ds if d not in SKIP_DIR]
        for f in fs:
            p = os.path.join(folder, f)
            try:
                if f.endswith(extensions) and os.path.getsize(p) <= 3_000_000:
                    with open(p, encoding="utf-8", errors="ignore") as fh:
                        parts.append(fh.read())
            except OSError:
                pass
    return "\n".join(parts)


def symbol_missing(tok, root, kp):
    tok = tok.strip().split("(")[0]
    if not tok or " " in tok:
        return False
    if "/" in tok or re.search(r"\.(py|ts|tsx|js|rs|go|json|jsonl|md|sh)$", tok):
        return not (os.path.exists(os.path.join(root, tok)) or tok in kp)
    return tok.split(".")[-1] not in kp


def cmd_check(root, a):
    if "--changed" in a:
        f = changed(root)
        if f:
            print("\n".join(f), file=sys.stderr)
        return 2 if f else 0
    D = load(root)
    (xr, xo, p1), (tr, to, p2) = D["xp"], D["todo"]
    u = context_of(xo, to)
    hard = p1 + p2 + dead_refs(xo, to)
    h = []
    over = sorted(
        ((len(text_of(d, kind)), d["id"]) for kind, ds in (("xp", xo), ("todo", to)) for d in ds if len(text_of(d, kind)) > limit_for(kind, d, u)),
        reverse=True,
    )
    if over:
        h.append(f"{len(over)} entries over the limit, longest: " + ", ".join(f"{i} ({n})" for n, i in over[:10]))
    kp = corpus(root)
    dead = [
        f"{d['id']}: `{t}`"
        for d in xo
        for t in re.findall(r"`([^`\n]+)`", text_of(d, "xp"))
        if t not in u["targets"] and symbol_missing(t, root, kp)
    ]
    if dead:
        h.append(f"{len(dead)} backtick symbols in XP notes not in code, e.g. " + "; ".join(dead[:10]))
    # ponytail: markers against IDs and alt names, without checking that the file is listed in files
    orphans = sorted({m.rstrip(".:-") for m in MARKER.findall(corpus(root, CODE_EXTENSIONS))} - (u["targets"] - u["todo"]))
    if orphans:
        h.append(f"{len(orphans)} @xp markers in code without an XP entry, e.g. " + ", ".join(orphans[:10]))
    h += check_claude_md(root, kp)
    for kind, raw, ds in (("xp", xr, xo), ("todo", tr, to)):
        size = [(len(z.encode()) + 1, z.lower()) for z in raw]
        words = {k for d in ds for k in as_list(d, "keywords")} - FIELD_NAMES
        cost = sorted(((sum(n for n, z in size if f'"{k}"' in z), k) for k in words), reverse=True)
        expensive = [f"{k} ({n} B)" for n, k in cost[:5] if n > GREP_MAX]
        if expensive:
            h.append(f"expensive grep in {FILE[kind]}: " + ", ".join(expensive))
    active = [d["id"] for d in to if d.get("status") == "in_progress"]
    if len(active) > IN_PROGRESS_MAX:
        h.append(f"{len(active)} to-dos in_progress, allowed {IN_PROGRESS_MAX}: {', '.join(active)}")
    # ponytail: keyword match, no comparison with XP content; with xp_ref the knowledge counts as transferred
    knowledge = [
        d["id"]
        for d in to
        if d.get("status") in CLOSED and not d.get("xp_ref") and re.search(r"entscheid|falle|widerlegt|decision|trap|refuted", text_of(d, "todo"), re.I)
    ]
    if knowledge:
        h.append(f"{len(knowledge)} closed to-dos with decision/trap without xp_ref, move to XP before deleting: " + ", ".join(knowledge[:10]))
    count = collections.Counter(domain_of(d["id"]) for d in xo)
    single = sum(n == 1 for n in count.values())
    if single:
        h.append(f"{single} domains with only one entry")
    print(f"== Hard ({len(hard)})\n" + "\n".join(hard) + f"\n== Hints ({len(h)})\n" + "\n".join(h))
    return 1 if hard else 0


def check_claude_md(root, kp):
    """The project's CLAUDE.md: hints only, never hard, not in the hook."""
    try:
        with open(os.path.join(root, "CLAUDE.md"), encoding="utf-8") as fh:
            md = fh.read()
    except OSError:
        return []
    kp, h, n = kp.replace(md, ""), [], len(md.splitlines())  # otherwise every symbol is found in CLAUDE.md itself
    if n > MAX_CLAUDE_LINES:
        h.append(f"CLAUDE.md has {n} lines, allowed {MAX_CLAUDE_LINES} (/update-claude-file)")
    # XP/to-do IDs (a:b), slash commands and HTML tags are not code symbols
    dead = sorted({t for t in re.findall(r"`([^`\n]+)`", md) if ":" not in t and t[0] not in "/<" and symbol_missing(t, root, kp)})
    if dead:
        h.append(f"{len(dead)} backtick symbols in CLAUDE.md not in code, e.g. " + "; ".join(f"`{t}`" for t in dead[:10]))
    dates = len(re.findall(r"\b20\d\d-\d\d-\d\d\b", md))
    if dates > MAX_CLAUDE_DATES:
        h.append(f"CLAUDE.md names {dates} dates: states and decisions belong in XP or a log")
    return h


def baseline(root, name):
    """File content before the current work: HEAD, or the commit before it if one was just made."""
    log = subprocess.run(
        ["git", "-C", root, "log", "-1", "--format=%H %ct", "--", f".xp/{name}"], capture_output=True, encoding="utf-8"
    )
    refs = ["HEAD"]  # the very first commit has no parent either
    parts = log.stdout.split()
    if log.returncode == 0 and len(parts) == 2 and time.time() - int(parts[1]) <= FRESH_SEC:
        refs.insert(0, f"{parts[0]}~1")
    for ref in refs:
        r = subprocess.run(["git", "-C", root, "show", f"{ref}:./.xp/{name}"], capture_output=True, encoding="utf-8")
        if r.returncode == 0:
            return r.stdout
    return None


def changed(root):
    """Check lines that are new or different from the baseline, plus newly created dead references."""
    D = load(root)
    u = context_of(D["xp"][1], D["todo"][1])
    f, base = [], {}
    for kind in FILE:
        state = baseline(root, FILE[kind])
        if state is None:
            continue  # not in git or new: nothing to compare
        base[kind] = parse([z for z in state.split("\n") if z], FILE[kind])[0]
        old_raw = {}
        for z in state.split("\n"):
            try:
                o = json.loads(z)
                old_raw[o["id"]] = (z, o)
            except Exception:
                pass
        f += [f"rejected: {p}" for p in D[kind][2]]
        for z, o in ((z, json.loads(z)) for z in D[kind][0] if is_entry(z)):
            if kind == "xp" and "quelle" in o:
                continue  # entries with a "quelle" field come from a separate story format with its own rules
            if o["id"] not in old_raw or old_raw[o["id"]][0] != z:
                f += CHECKS[kind](o, old_raw[o["id"]][1] if o["id"] in old_raw else None, u)
    if len(base) == len(FILE):
        before = set(dead_refs(base["xp"], base["todo"]))
        f += [f"rejected: {m}" for m in dead_refs(D["xp"][1], D["todo"][1]) if m not in before]
    return f


def is_entry(z):
    try:
        o = json.loads(z)
    except ValueError:
        return False
    return isinstance(o, dict) and "id" in o


def fresh(root):
    times = [os.path.getmtime(p) for p in (os.path.join(root, ".xp", n) for n in FILE.values()) if os.path.exists(p)]
    return bool(times) and time.time() - max(times) <= FRESH_SEC


def cmd_hook():
    """After every tool call: was .xp/ just changed, by whatever means? A failing hook must never get in the way."""
    try:
        raw = sys.stdin.read()
        places = [json.loads(raw).get("cwd") or os.getcwd()] + re.findall(r"(/[^\s\"';|&]*?)/\.xp/", raw)
        messages = []
        for root in {find_root(p) for p in places} - {None}:
            if fresh(root):
                messages += changed(root)
        if messages:
            hint = "The write path for .xp/ is ~/.claude/tools/xp.py (xp, todo, status, delete), not hand edits to the files."
            print("\n".join(messages + [hint]), file=sys.stderr)
            return 2
    except Exception:
        pass
    return 0


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    argv = [ALIASES.get(argv[0], argv[0])] + [FLAG_ALIASES.get(x, x) for x in argv[1:]]
    if argv[0] == "--selftest":
        selftest()
        return 0
    if argv[0] == "hook":
        return cmd_hook()
    try:
        root, command, a = find_root(os.getcwd()), argv[0], argv[1:]
        if not root:
            raise XpError("no .xp/ folder found (from here upwards to the git root). Run it in the project folder.")
        if command in FILE:
            return cmd_write(root, command, a)
        fn = {"status": cmd_status, "delete": cmd_delete, "search": cmd_search, "map": cmd_map, "open": cmd_open, "check": cmd_check}.get(command)
        if not fn:
            raise XpError(f"unknown command {command}. Commands: xp todo status delete search map open check hook --selftest")
        return fn(root, a)
    except XpError as e:
        print(e, file=sys.stderr)
        return 1


def selftest():
    from unittest import mock  # only needed here: the hook should start fast

    def run(*a, inp=""):
        o, e = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e), mock.patch("sys.stdin", io.StringIO(inp)):
            c = main(list(a))
        return c, o.getvalue(), e.getvalue()

    def read(n):
        with open(f".xp/{n}.jsonl", encoding="utf-8") as fh:
            return fh.read().split("\n")[:-1]

    def put(n, lines):
        with open(f".xp/{n}.jsonl", "w", encoding="utf-8") as fh:
            fh.write("".join(z + "\n" for z in lines))

    def ids(n):
        return [json.loads(z)["id"] for z in read(n)]

    def get(n, i):
        return next(json.loads(z) for z in read(n) if json.loads(z)["id"] == i)

    def ok(*a, inp=""):
        c, o, e = run(*a, inp=inp)
        assert c == 0, (a, e)
        return o

    def no(msg, *a, inp=""):
        """Rejected, message contains msg, nothing written."""
        before = (read("db"), read("todo"))
        c, o, e = run(*a, inp=inp)
        assert c == 1 and msg in e and (read("db"), read("todo")) == before, (a, c, e)

    def X(i, note, kw=("k1", "k2", "k3"), **f):
        return json.dumps({"id": i, "keywords": list(kw), "note": note, **f}, ensure_ascii=False)

    def T(i, task, kw=("k1", "k2"), **f):
        return json.dumps({"id": i, "task": task, "keywords": list(kw), **f}, ensure_ascii=False)

    def g(*a):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *a], check=True, capture_output=True)

    old_cwd, tmp = os.getcwd(), os.path.realpath(tempfile.mkdtemp())
    try:
        os.chdir(tmp)
        os.mkdir(".xp")
        xp0 = [
            '{"id": "a:one", "keywords": ["alpha", "beta", "gamma"], "note": "One. [[c:three]].", "files": [], "updated": "2026-01-01", "file_hash": "h"}',
            '{"id":"c:three","keywords":["alpha","delta","eps"],"note":"Three. ' + "z" * 700 + '","files":[],"updated":"2026-01-03","alt":["c:alt"]}',
            '{"id":"z:sentence","keywords":["alpha","delta","eps"],"note":"' + "s" * 200 + ' Rest.","files":[],"updated":"2026-01-03"}',
            '{"id":"z:stamp","keywords":["alpha","delta","eps"],"note":"MEASURED today a lot.","files":[],"updated":"2026-01-03"}',
        ]
        td0 = [
            '{"id":"t:a","status":"pending","task":"A.","keywords":["alpha","beta"],"xp_ref":null,"created":"2026-01-01","done":null}',
            '{"id":"t:long","status":"pending","task":"Long. ' + "q" * 500 + '","keywords":["alpha","beta"],"xp_ref":null,"created":"2026-01-01","done":null}',
            '{"id":"t:q","status":"tested","task":"Q.","keywords":["alpha","beta"],"xp_ref":null,"created":"2026-01-01","done":null}',
            '{"id": "t:z", "status": "done", "task": "Z.", "keywords": ["alpha", "beta"], "created": "2026-01-01", "done": "2026-01-02", "extra": 1}',
        ]
        put("db", xp0)
        put("todo", td0)

        # XP: creation with normalization and position, other lines byte-identical
        c, o, e = run("xp", X("b:two", "Two. [[c:alt]].", ["Rückfrage", "rückfrage", "beta", "Gamma"], files=["missing.py"]))
        db, n = read("db"), get("db", "b:two")
        assert c == 0 and "missing.py" in e and "(new)" in o and db[0] == xp0[0] and db[2] == xp0[1]
        assert list(n) == FIELDS["xp"][:5] and n["keywords"] == ["rueckfrage", "beta", "gamma"] and n["updated"] == today()

        # partial upsert, file_hash is dropped, no write without a change
        ok("xp", '{"id":"a:one","note":"One new. [[b:two]]."}')
        db, n = read("db"), get("db", "a:one")
        assert "file_hash" not in n and n["keywords"] == ["alpha", "beta", "gamma"] and n["updated"] == today()
        assert ids("db")[:3] == ["a:one", "b:two", "c:three"] and db[2] == xp0[1]
        ok("xp", '{"id":"c:three","keywords":["alpha","delta","eps","zeta"]}')  # legacy note stays unchecked
        db = read("db")
        assert "unchanged" in ok("xp", '{"id":"a:one"}') and read("db") == db

        # legacy: not longer is allowed, longer is not; same for first sentence and stamp
        no("note 708 chars, allowed 600", "xp", '{"id":"c:three","note":"Three. ' + "z" * 701 + '"}')
        ok("xp", '{"id":"c:three","note":"Three. ' + "y" * 650 + '"}')
        no("note 658 chars, allowed 600", "xp", '{"id":"c:three","note":"Three. ' + "y" * 651 + '"}')
        ok("xp", '{"id":"z:sentence","note":"' + "t" * 200 + ' Rest."}')
        no("first sentence 207", "xp", '{"id":"z:sentence","note":"' + "t" * 201 + ' Rest."}')
        ok("xp", '{"id":"z:stamp","note":"MEASURED yesterday a lot."}')

        # hub: from 5 foreign links 900 applies; self-link and duplicates from one note do not count
        ok("xp", "-", inp="\n".join([X("h:hub", "Hub. [[h:hub]]")] + [X(f"h:l{i}", "To [[h:hub]] [[h:hub]].") for i in range(4)]))
        no("note 700 chars, allowed 600", "xp", X("h:hub", "Hub. [[h:hub]]" + "x" * 686))
        ok("xp", X("h:l4", "To [[h:hub]]."))
        ok("xp", X("h:hub", "Hub. [[h:hub]]" + "x" * 686))

        # counter cases to the rejections below
        for j in (
            X("n:l", "Long. " + "x" * 594), X("n:old", "Basis. " + "y" * 250), X("n:s", "a" * 159 + ". Rest."), X("n:s", "Standort."),
            X("n:k", "K. abc"), X("n:k", "K. abc more."), X("n:s", "Ok.", list("abcdefgh")), X("n:g", "Gemessen wird am Startsatz."),
            X("n:u", "Update path runs through the file."), X("n:b", "Fixed means here: test green."), X("n:st", "Statusbar shows it."),
        ):
            ok("xp", j)
        for msg, j in (
            ("note 601 chars", X("n:r", "L. " + "x" * 598)),
            ("only extended", X("n:old", "Basis. " + "y" * 250 + " More.")),
            ("first sentence 162", X("n:r", "a" * 161 + ".")),
            ("starts with", X("n:r", "2026-01-01 T.")),
            ("starts with", X("n:r", "Stand: x.")),
            ("starts with", X("n:r", "Status: x.")),
            ("starts with", X("n:r", "MEASURED today.")),
            ("starts with", X("n:r", "Gemessen 2026: x.")),
            ("link [[nix:da]]", X("n:r", "See [[nix:da]].")),
            ("keywords 2, allowed 3 to 8", X("n:r", "Ok.", ["a", "b"])),
            ("keywords 9, allowed", X("n:r", "Ok.", list("abcdefghi"))),
            ("invalid", X("n:r", "Ok.", ["a", "b", "Invalid!"])),
            ("invalid", X("n:r", "Ok.", ["a", "b", "-c"])),
            ("field name", X("n:f", "F.", ["note", "a", "b"])),
        ):
            no(msg, "xp", j)

        # to-do: defaults and position
        ok("todo", T("t:new", "New."))
        n = get("todo", "t:new")
        assert list(n) == ["id", "status", "task", "keywords", "xp_ref", "created", "done"]
        assert (n["status"], n["done"], n["created"]) == ("pending", None, today())
        assert ids("todo") == ["t:a", "t:long", "t:new", "t:q", "t:z"]

        # xp_ref and ersetzt
        no('xp_ref "nowhere"', "todo", T("t:x", "X.", xp_ref="nowhere"))
        for r in ("delta", "c:three", "c:alt"):
            ok("todo", T("t:x", "X.", xp_ref=r))
        no("ersetzt_durch", "status", "t:x", "ersetzt")
        no("ersetzt_durch", "status", "t:x", "ersetzt", "--by", "t:nix")
        ok("status", "t:x", "ersetzt", "--by", "t:a")
        n = get("todo", "t:x")
        assert ids("todo")[-1] == "t:x" and (n["ersetzt_durch"], n["done"]) == ("t:a", today())
        ok("status", "t:x", "pending")
        n = get("todo", "t:x")
        assert "ersetzt_durch" not in n and n["done"] is None
        ok("status", "t:x", "ersetzt", "--durch", "t:a")  # German flag alias

        # status: typo rejected, one known in the project allowed, resorting
        no('status "dnoe" unknown', "status", "t:a", "dnoe")
        ok("status", "t:a", "tested")
        ok("status", "t:a", "pending")
        ok("status", "t:z", "in_progress")
        assert ids("todo")[0] == "t:z"

        # closing: legacy must get shorter, limit 350 even below the open limit, date, reopening
        ok("status", "t:long", "in_progress")
        no("--text", "status", "t:long", "done")
        ok("status", "t:long", "done", "--text", "Finished.", "--date", "2026-02-03")
        n = get("todo", "t:long")
        assert (n["done"], n["task"]) == ("2026-02-03", "Finished.")
        ok("todo", T("t:m", "Medium. " + "m" * 393))
        no("task 401 chars, allowed 350", "status", "t:m", "done")
        ok("status", "t:long", "pending")
        assert get("todo", "t:long")["done"] is None
        ok("status", "t:long", "done", "--text", "Fixed by probe.")  # stamp word allowed when closing

        # to-do: limits and keywords, plan tags do not count
        for msg, j in (
            ("task 460 chars, allowed 450", T("t:p", "P. " + "x" * 457)),
            ("task 901 chars, allowed 900", T("t:p", "P. " + "x" * 898, ["fertig-kriterium", "k"])),
            ("keywords 6, allowed 2 to 5", T("t:p", "P.", list("abcdef"))),
            ("allowed 2 to 5", T("t:p", "P.", ["a"])),
            ("field name", T("t:f", "F.", ["status", "k"])),
        ):
            no(msg, "todo", j)
        ok("todo", T("t:p", "P. " + "x" * 897, ["done-criterion", "k"]))
        ok("todo", T("t:tags", "P.", ["a", "b", "c", "d", "e", "etappe", "q1", "x-plan"]))
        no("does not exist", "status", "t:nix", "done")

        # display, symbol check and marker check
        ok("xp", X("v:v", "Layer ocr: the text continues after the colon and shows the thing. Rest."))
        assert "shows the thing." in ok("map", "v") and "Rest" not in ok("map", "v")
        ok("xp", X("v:b", "See `t:a` and `doesnotexist_xyz`."))
        o = ok("check")
        assert "doesnotexist_xyz" in o and "`t:a`" not in o
        with open("m.py", "w", encoding="utf-8") as fh:
            fh.write("# @xp:v:b — here\n# @xp:gone:marker.\n")
        with open("m.md", "w", encoding="utf-8") as fh:
            fh.write("Example `@xp:domain:slug`\n")
        o = ok("check")
        assert "1 @xp markers in code without an XP entry, e.g. gone:marker\n" in o, o
        os.remove("m.py"), os.remove("m.md")

        # stdin: all or nothing
        no("keywords 2", "xp", "-", inp=X("s:ok", "Ok.") + "\n" + X("s:bad", "Ok.", ["a", "b"]))
        no("line 2", "todo", "-", inp=T("t:ok", "Ok.") + "\n{broken")
        ok("xp", "-", inp=X("s:ok1", "Ok.") + "\n\n" + X("s:ok2", "Ok."))
        assert {"s:ok1", "s:ok2"} <= set(ids("db"))

        # search: rank, transliteration, NFD, alt hit in full, similar words, cap; German aliases
        for j in (X("r:id-zork", "Text."), X("r:text", "The word zork is here."), X("r:kw", "Text.", ["zork-x", "k1", "k2"])):
            ok("xp", j)
        o = ok("search", "zork")
        assert o.index("r:id-zork") < o.index("r:kw") < o.index("r:text") and ok("search", "--full", "zork").count("== ") == 3
        assert ok("such", "--voll", "zork") == ok("search", "--full", "zork") and ok("karte") == ok("map")
        for w in ("rückfrage", "Rueckfrage", "RÜCKFRAGE", "rückfrage"):
            assert "b:two" in ok("search", w), w
        o = ok("search", "c:alt")
        assert o.startswith("== c:three") and "keywords:" in o
        o = ok("search", "--todo", "alpha")
        assert o.startswith("TODO[") and "XP " not in o
        ok("todo", T("t:dzork", "Zork done."))
        ok("status", "t:dzork", "done", "--text", "Zork done.")
        assert "t:dzork" not in ok("search", "zork") and "t:dzork" in ok("search", "--todo", "zork")
        o = ok("search", "alpah")
        assert "no match" in o and "alpha" in o
        assert ok("search", "notthere").strip() == "no match"
        ok("xp", "-", inp="\n".join(X(f"m:{i}", "Lots of qwertz.") for i in range(17)))
        o = ok("search", "qwertz").splitlines()
        assert len(o) == 16 and o[-1] == "+2 more"
        assert " h  h:hub" in ok("map") and "r:id-zork —" in ok("map", "r") and "[a]" in ok("map", "--all")
        o = ok("open")
        assert o.startswith("[in_progress] t:z") and "t:x" not in o and "t:long" not in o and ok("offen") == o

        # delete: dead reference prevented; merging turns the old ID into an alt value
        no("otherwise", "delete", "b:two")  # a:one links b:two
        no("does not exist", "delete", "k:nix")
        no("target k:nix", "delete", "b:two", "--into", "k:nix")
        no("superseded", "delete", "t:new", "--into", "t:a")
        ok("todo", T("v:v", "Same ID as XP."))
        no("--xp or --todo", "delete", "v:v")
        ok("loesch", "v:v", "--todo")
        assert "v:v" in ids("db") and "v:v" not in ids("todo")
        ok("todo", T("t:ref", "Ref [[s:ok1]].", xp_ref="s:ok1"))
        no("dead xp_ref", "delete", "s:ok1")
        ok("xp", '{"id":"s:ok1","alt":["s:earlier"]}')
        ok("delete", "s:ok1", "--into", "s:ok2")
        assert "s:ok1" not in ids("db") and get("db", "s:ok2")["alt"] == ["s:ok1", "s:earlier"]
        assert ok("search", "s:earlier").startswith("== s:ok2") and ok("check").startswith("== Hard (0)")
        ok("delete", "s:ok2", "--nach", "n:s")  # second round: all old names move along
        assert get("db", "n:s")["alt"] == ["s:ok2", "s:ok1", "s:earlier"]
        ok("todo", T("t:r", "Successor."))
        ok("todo", T("t:r2", "Superseded.", status="ersetzt", ersetzt_durch="t:r"))
        no("dead ersetzt_durch", "delete", "t:r")

        # broken line, duplicate ID: abort with line number, check reports hard
        before_db, before_todo = read("db"), read("todo")
        assert ok("check").startswith("== Hard (0)")
        for z, m in (("{broken", f"line {len(before_db) + 1}"), (before_db[0], "duplicate ID")):
            put("db", before_db + [z])
            no(m, "xp", X("z:z", "Z."))
            assert run("check")[0] == 1
        put("db", before_db)

        # check: dead references hard, expensive greps and too many active as hints
        put("db", before_db + [json.dumps({"id": "k:costly", "keywords": ["costly"], "note": "x" * 9000})])
        active = [json.dumps({"id": f"t:ip{i}", "status": "in_progress", "task": "Ip.", "keywords": ["a", "b"]}) for i in range(3)]
        dead = json.dumps({"id": "t:dead", "status": "ersetzt", "task": "[[gone:link]]", "keywords": ["a", "b"], "xp_ref": "gone", "ersetzt_durch": "gone"})
        closed = [json.dumps({"id": f"t:c{i}", "status": "done", "task": "Decision: stays.", "keywords": ["a", "b"], **f}) for i, f in enumerate([{}, {"xp_ref": "k:costly"}])]
        put("todo", before_todo + active + [dead] + closed)
        c, o, e = run("check")
        assert c == 1
        assert "without xp_ref, move to XP before deleting: t:c0\n" in o, o
        for m in ("dead xp_ref gone", "dead ersetzt_durch gone", "dead link [[gone:link]]", "expensive grep in db.jsonl: costly", "to-dos in_progress"):
            assert m in o, m
        put("db", before_db)
        put("todo", before_todo)

        # check: CLAUDE.md too long, dead symbols, many dates; no hint without CLAUDE.md
        assert "CLAUDE.md" not in ok("check")
        with open("CLAUDE.md", "w", encoding="utf-8") as fh:
            fh.write("`doesnotexist_xyz` `/xp-update` `a:b` 2026-01-01\n" * 41)
        o = ok("check")
        for m in ("CLAUDE.md has 41 lines", "1 backtick symbols in CLAUDE.md not in code, e.g. `doesnotexist_xyz`", "CLAUDE.md names 41 dates"):
            assert m in o, (m, o)
        os.remove("CLAUDE.md")

        # file permissions survive, the lock holds parallel writers back
        os.chmod(".xp/db.jsonl", 0o640)
        ok("xp", X("p:perms", "Ok."))
        assert os.stat(".xp/db.jsonl").st_mode & 0o777 == 0o640
        os.chmod(".xp/db.jsonl", 0o644)
        with lock(tmp):
            try:
                subprocess.run([sys.executable, os.path.abspath(__file__), "xp", X("p:lock", "Ok.")], timeout=0.7, capture_output=True)
                raise AssertionError("lock does not hold")
            except subprocess.TimeoutExpired:
                pass

        # git: --changed checks only changes; before git there is nothing to compare
        assert run("check", "--changed") == (0, "", "")
        g("init", "-q")
        g("add", "-A")
        g("commit", "-qm", "x")
        time_old = time.time() - 100
        ok("xp", X("g:new", "New in git."))
        ok("xp", X("n:k", "K. abc more. Changed."))
        hand = [z.replace("New in git.", "x" * 700) for z in read("db")]
        put("db", hand)
        c, o, e = run("check", "--changed")
        assert c == 2 and "g:new: note 700 chars" in e and "n:k" not in e and o == "", e

        # hook: own script without .xp/ in the command is detected; broken input never disturbs
        def h(cmd, cwd=tmp):
            return json.dumps({"cwd": cwd, "tool_input": {"command": cmd}})

        c, o, e = run("hook", inp=h("python3 script.py"))
        assert c == 2 and "xp.py" in e and "g:new" in e, e
        assert run("hook", inp="no json .xp/")[0] == 0

        # hook: a commit in the same command is detected, an old change is not
        g("add", "-A")
        g("commit", "-qm", "y")
        assert run("hook", inp=h("x && git commit"))[0] == 2
        for n in FILE.values():
            os.utime(f".xp/{n}", (time_old, time_old))
        assert run("hook", inp=h("cat .xp/db.jsonl"))[0] == 0

        # hook: a fresh change without violation stays quiet
        ok("xp", X("g:new", "Short again."))
        g("add", "-A")
        g("commit", "-qm", "z")
        assert run("hook", inp=h("x"))[0] == 0

        # hook: a deleted line still referenced and a broken line are detected
        good = read("db")
        put("db", [z for z in good if '"b:two"' not in z])
        c, o, e = run("hook", inp=h("x"))
        assert c == 2 and "dead link [[b:two]]" in e, e
        put("db", good + ["{broken"])
        c, o, e = run("hook", inp=h("x"))
        assert c == 2 and "not valid JSON" in e, e
        put("db", good)
        assert run("hook", inp=h("x"))[0] == 0

        # hook: story line (field quelle) has its own rules
        put("db", good + [json.dumps({"id": "figure:x", "keywords": ["a"], "note": "w" * 900, "quelle": ["a.md"]})])
        assert run("hook", inp=h("x"))[0] == 0
        put("db", good)

        # hook: another repo via absolute path; an old dead reference does not disturb
        other = os.path.join(tmp, "other")
        os.makedirs(other + "/.xp")
        os.chdir(other)
        put("db", [X("a:a", "Old [[gone:already]].")])
        put("todo", [])
        g("init", "-q")
        g("add", "-A")
        g("commit", "-qm", "x")
        put("db", [X("a:a", "Old [[gone:already]]."), X("b:b", "New.")])
        assert run("hook", inp=h("x", other))[0] == 0
        put("db", [X("a:a", "y" * 700)])
        os.chdir(tmp)
        assert run("hook", inp=h(f"sed -i x {other}/.xp/db.jsonl"))[0] == 2
        shutil.rmtree(other)

        # root: upwards, but not past the git boundary; clear message without .xp/
        os.mkdir("sub")
        os.chdir("sub")
        assert ok("open").startswith("[in_progress]")
        os.mkdir("repo")
        os.chdir("repo")
        g("init", "-q")
        c, o, e = run("open")
        assert c == 1 and ".xp/" in e
    finally:
        os.chdir(old_cwd)
        shutil.rmtree(tmp, ignore_errors=True)
    print("ok")


if __name__ == "__main__":
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    sys.exit(main(sys.argv[1:]))
