"""Schema checker: the structured data on a page (JSON-LD, Microdata and RDFa), checked against the schema.org
vocabulary in static/schemaorg-vocab.json, which tools/build_schema_vocab.py builds from schema.org's own files.

What it checks, following schema.org's definitions:
- every type and property is a schema.org term, spelled and capitalised the way schema.org has it;
- every property belongs to the type it's used on (domainIncludes, parent types included);
- nested items are of a type the property expects (rangeIncludes), and dates, times, numbers, true or false values
  and enumeration values (like Monday or InStock) are written the way schema.org expects;
- JSON-LD reads as JSON and says it uses schema.org (@context);
- pending terms (proposed, may still change), retired terms and replaced terms are pointed out.
Schema.org accepts plain text where it expects an item (an author written as a name), so that isn't flagged.

Free: the page is read straight from this computer, not through DataForSEO. Structured data added by JavaScript
after the page loads isn't in the page's code, so it isn't seen.
"""

import difflib
import json
import re
import uuid
from datetime import date, datetime
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path

import requests

import core

VOCAB_FILE = Path(__file__).resolve().parent / "static" / "schemaorg-vocab.json"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 "
      "Safari/537.36")
MAX_BYTES = 8 * 1024 * 1024
SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I)
SCHEMA_IRI = re.compile(r"^(?:(?:https?:)?/{2})?(?:www\.)?schema\.org(?:/|$)", re.I)
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
DATE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")
DATETIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?$")
TIME = re.compile(r"^\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?$")
NUMBER = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")
INTEGER = re.compile(r"^[+-]?\d+$")
FORMATS = ["JSON-LD", "Microdata", "RDFa"]
CODE_DIR = core.SAVE_DIR / "page_code"
CODE_LIMIT = 1_500_000  # characters of page code kept for the code panel
TREE_LIMIT = 3000  # rows in one item's tree before a node already shown is listed by its @id only
ERROR, WARNING = "Error", "Warning"


class FetchError(Exception):
    pass


# ---------------------------------------------------------------------------
# The schema.org vocabulary
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def vocab():
    return json.loads(VOCAB_FILE.read_text(encoding="utf-8"))


@lru_cache(maxsize=4096)
def lineage(name):
    """A type and every type above it: Dentist, LocalBusiness, Organization, Place, ..., Thing."""
    out, todo = set(), [name]
    while todo:
        t = todo.pop()
        if t not in out and t in vocab()["types"]:
            out.add(t)
            todo += vocab()["types"][t]["parents"]
    return frozenset(out)


def is_text(name):
    return "Text" in lineage(name)


def is_enum(name):
    return "Enumeration" in lineage(name)


def known_as(name, pool):
    """The schema.org spelling of a misspelt or wrongly capitalised name, or None."""
    lower = {k.lower(): k for k in pool}
    if name.lower() in lower:
        return lower[name.lower()]
    close = difflib.get_close_matches(name, list(pool), n=1, cutoff=0.88)
    return close[0] if close else None


def term(value):
    """A schema.org name from how it's written: LocalBusiness, schema:LocalBusiness or the full schema.org link.
    Returns (name, foreign): foreign is True for another vocabulary's link or prefixed name."""
    text = str(value or "").strip()
    if SCHEMA_IRI.match(text):
        return SCHEMA_IRI.sub("", text).strip("/"), False
    if text.lower().startswith("schema:"):
        return text[7:], False
    return text, (":" in text or "/" in text)


def is_schema(iri):
    return bool(SCHEMA_IRI.match(str(iri or "").strip()))


# ---------------------------------------------------------------------------
# Reading the page
# ---------------------------------------------------------------------------

def decode(content, content_type):
    """Page bytes as text, in the character set the server or the page's meta tag names (UTF-8 otherwise)."""
    found = re.search(r"charset=[\"']?([\w-]+)", content_type or "", re.I)
    name = found.group(1) if found else None
    if not name:
        meta = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", content[:4096], re.I)
        name = meta.group(1).decode("ascii", "replace") if meta else "utf-8"
    try:
        return content.decode(name, errors="replace")
    except LookupError:
        return content.decode("utf-8", errors="replace")


def fetch(url):
    """(final address, page code), read straight from this computer. Raises FetchError with a plain reason."""
    url = (url or "").strip()
    if not url:
        raise FetchError("Paste the page's address first.")
    if not SCHEME.match(url):
        url = "https:" + "/" * 2 + url
    try:
        resp = requests.get(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml",
                                          "Accept-Language": "en"}, timeout=30, allow_redirects=True)
    except requests.exceptions.Timeout:
        raise FetchError("The page took more than 30 seconds to answer. Try again, or paste the page's code.")
    except requests.exceptions.SSLError:
        raise FetchError("The site's security certificate couldn't be checked, so the page wasn't read.")
    except requests.exceptions.RequestException:
        raise FetchError("Couldn't reach that address. Check the link and your internet connection.")
    if resp.status_code >= 400:
        raise FetchError(f"The site answered with HTTP {resp.status_code}." + (
            " Some sites turn away automated visits; open the page in your browser, view its source, and paste the "
            "code instead." if resp.status_code in (401, 403, 429, 503) else ""))
    kind = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
    if kind and "html" not in kind and "xml" not in kind:
        raise FetchError(f"That address isn't a web page (it's {kind}).")
    return resp.url, decode(resp.content[:MAX_BYTES], resp.headers.get("content-type"))


class Node:
    __slots__ = ("tag", "attrs", "children", "line", "end")

    def __init__(self, tag, attrs, line):
        self.tag, self.attrs, self.children, self.line, self.end = tag, attrs, [], line, line


class TreeBuilder(HTMLParser):
    """A plain element tree from the page's code. Lenient, like browsers: unclosed tags close with their parent."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {}, 1)
        self.stack = [self.root]

    def _node(self, tag, attrs):
        node = Node(tag, {k.lower(): (v if v is not None else "") for k, v in attrs}, self.getpos()[0])
        self.stack[-1].children.append(node)
        return node

    def handle_starttag(self, tag, attrs):
        node = self._node(tag, attrs)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self._node(tag, attrs)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                for node in self.stack[i:]:  # unclosed tags inside end where their parent ends
                    node.end = self.getpos()[0]
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def parse_html(code):
    builder = TreeBuilder()
    builder.feed(code)
    builder.close()
    for node in builder.stack[1:]:  # never closed: they run to the end of the page
        node.end = builder.getpos()[0]
    return builder.root


def elements(node):
    return [c for c in node.children if isinstance(c, Node)]


def walk(node):
    todo = [node]
    while todo:
        n = todo.pop()
        yield n
        todo += reversed(elements(n))


def text_of(node):
    parts, todo = [], [node]
    while todo:
        n = todo.pop()
        if isinstance(n, str):
            parts.append(n)
        elif n.tag not in ("script", "style"):
            todo += reversed(n.children)
    return " ".join("".join(parts).split())


# ---------------------------------------------------------------------------
# Finding the items: every format becomes {"types", "props", "id", "line", "vocab"}
# ---------------------------------------------------------------------------

def as_list(value):
    return value if isinstance(value, list) else [] if value is None else [value]


def context_of(ctx):
    """'schema' when a JSON-LD @context points at schema.org, 'other' for another vocabulary, None when missing."""
    if ctx is None:
        return None
    if isinstance(ctx, str):
        return "schema" if is_schema(ctx) else "other"
    if isinstance(ctx, dict):
        return "schema" if any(isinstance(v, str) and is_schema(v) for v in ctx.values()) else "other"
    if isinstance(ctx, list):
        found = [context_of(c) for c in ctx]
        return "schema" if "schema" in found else "other" if found else None
    return "other"


def from_jsonld(obj, vocab_kind, line):
    item = {"types": [str(t) for t in as_list(obj.get("@type"))], "props": {}, "id": obj.get("@id"), "line": line,
            "vocab": vocab_kind}
    for key, value in obj.items():
        if key.startswith("@"):
            continue
        for v in as_list(value):
            item["props"].setdefault(key, []).extend(jsonld_values(v, vocab_kind, line))
    return item


def jsonld_values(v, vocab_kind, line):
    if isinstance(v, list):
        return [x for part in v for x in jsonld_values(part, vocab_kind, line)]
    if isinstance(v, dict):
        if "@value" in v:
            return [v["@value"]]
        if "@list" in v or "@set" in v:
            return jsonld_values(v.get("@list", v.get("@set")), vocab_kind, line)
        if set(v) <= {"@id"}:
            return [{"ref": v.get("@id")}]
        return [from_jsonld(v, context_of(v["@context"]) if "@context" in v else vocab_kind, line)]
    return [v]


def jsonld_items(root, problems):
    items = []
    for node in walk(root):
        if node.tag != "script" or node.attrs.get("type", "").split(";")[0].strip().lower() != "application/ld+json":
            continue
        full = "".join(c for c in node.children if isinstance(c, str))
        start = node.line + full[:len(full) - len(full.lstrip())].count("\n")  # the line the JSON starts on
        raw = re.sub(r"^<!--|-->$", "", full.strip()).strip()
        if not raw:
            problems.append({"Severity": WARNING, "Where": f"JSON-LD block on line {node.line}",
                             "Message": "The JSON-LD block is empty."})
            continue
        try:
            data = json.loads(raw, strict=False)
        except json.JSONDecodeError as err:
            problems.append({"Severity": ERROR, "Where": f"JSON-LD block on line {node.line}",
                             "Message": f"The block isn't valid JSON, so none of it can be read: {err.msg} at line "
                                        f"{start + err.lineno - 1}, character {err.colno}."})
            continue
        for top in as_list(data):
            if not isinstance(top, dict):
                continue
            kind = context_of(top.get("@context"))
            nodes = as_list(top.get("@graph")) if "@graph" in top else [top]
            for obj in nodes:
                if isinstance(obj, dict):
                    item = from_jsonld(obj, context_of(obj["@context"]) if "@context" in obj else kind, node.line)
                    item["end"] = node.end
                    items.append(item)
    return items


def microdata_value(node):
    tag, a = node.tag, node.attrs
    if tag == "meta":
        return a.get("content", "")
    if tag in ("audio", "embed", "iframe", "img", "source", "track", "video"):
        return a.get("src", "")
    if tag in ("a", "area", "link"):
        return a.get("href", "")
    if tag == "object":
        return a.get("data", "")
    if tag in ("data", "meter"):
        return a.get("value", "")
    if tag == "time" and "datetime" in a:
        return a["datetime"]
    return text_of(node)


def microdata_props(node, include_self):
    """The elements carrying itemprop that belong to an item, without looking inside the items nested in it."""
    found = []
    if include_self:
        if "itemprop" in node.attrs:
            found.append(node)
        if "itemscope" in node.attrs:
            return found
    for child in elements(node):
        found += microdata_props(child, True)
    return found


def microdata_item(node, by_id):
    types = node.attrs.get("itemtype", "").split()
    kind = None if not types else "schema" if all(SCHEMA_IRI.match(t) for t in types) else "other"
    item = {"types": types, "props": {}, "id": node.attrs.get("itemid"), "line": node.line, "end": node.end,
            "vocab": kind}
    owners = [(node, False)] + [(by_id[r], True) for r in node.attrs.get("itemref", "").split() if r in by_id]
    for owner, include_self in owners:
        for el in microdata_props(owner, include_self):
            value = microdata_item(el, by_id) if "itemscope" in el.attrs else microdata_value(el)
            for name in el.attrs["itemprop"].split():
                item["props"].setdefault(name, []).append(value)
    return item


def microdata_items(root, problems):
    by_id = {n.attrs["id"]: n for n in walk(root) if n.attrs.get("id")}
    referenced = {r for n in walk(root) for r in n.attrs.get("itemref", "").split()}
    items, todo = [], [(root, False)]
    while todo:
        node, inside = todo.pop()
        covered = inside or node.attrs.get("id") in referenced  # inside an item, or pulled into one by itemref
        if "itemprop" in node.attrs and not covered:
            problems.append({"Severity": ERROR, "Where": f"Microdata on line {node.line}",
                             "Message": f"itemprop \"{node.attrs['itemprop']}\" isn't inside an itemscope, so it "
                                        "belongs to no item and is ignored."})
        if "itemscope" in node.attrs and "itemprop" not in node.attrs:
            items.append(microdata_item(node, by_id))
        todo += [(c, covered or "itemscope" in node.attrs) for c in reversed(elements(node))]
    return items


def rdfa_items(root):
    items = []

    def visit(node, vocab_iri, current):
        a = node.attrs
        vocab_iri = a.get("vocab", vocab_iri)
        prop = a.get("property")
        if "typeof" in a:
            raw = a["typeof"].split()
            types = [t if ":" in t or not vocab_iri else vocab_iri.rstrip("/") + "/" + t for t in raw]
            kind = "schema" if types and all(SCHEMA_IRI.match(t) or t.lower().startswith("schema:") for t in types) \
                else "other" if types else None
            item = {"types": types, "props": {}, "id": a.get("resource") or a.get("about"), "line": node.line,
                    "end": node.end, "vocab": kind}
            if prop and current is not None:
                for name in prop.split():
                    current["props"].setdefault(name, []).append(item)
            else:
                items.append(item)
            for child in elements(node):
                visit(child, vocab_iri, item)
            return
        if prop and current is not None:
            value = a.get("content")
            if value is None:
                value = (a.get("resource") or a.get("href") or a.get("src") or a.get("datetime")
                         if node.tag in ("a", "link", "img", "area", "time", "audio", "video", "source") else None)
            if value is None:
                value = text_of(node)
            for name in prop.split():
                current["props"].setdefault(name, []).append(value)
        for child in elements(node):
            visit(child, vocab_iri, current)

    visit(root, None, None)
    return items


# ---------------------------------------------------------------------------
# One graph: JSON-LD nodes linked by @id, read the way JSON-LD and schema.org's validator read them
# ---------------------------------------------------------------------------

def is_item(value):
    return isinstance(value, dict) and "props" in value


def node_id(item):
    nid = item.get("id") if isinstance(item, dict) else None
    return nid.strip() if isinstance(nid, str) and nid.strip() else None


def same_value(a, b):
    return json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)


def merge(into, other):
    """Two JSON-LD nodes with the same @id describe one thing: their types and properties are combined."""
    for t in other["types"]:
        if t not in into["types"]:
            into["types"].append(t)
    for name, values in other["props"].items():
        kept = into["props"].setdefault(name, [])
        for v in values:
            if not any(same_value(v, k) for k in kept):
                kept.append(v)
    if into.get("vocab") != "schema" and other.get("vocab") == "schema":
        into["vocab"] = "schema"


def link_nodes(items):
    """Every JSON-LD node with an @id, nested ones included, by its @id. Nodes sharing an @id are merged into the
    first one found."""
    index = {}

    def visit(item):
        nid = node_id(item)
        if nid and nid in index:
            if index[nid] is not item:
                merge(index[nid], item)
        elif nid:
            index[nid] = item
        for values in list(item["props"].values()):
            for v in values:
                if is_item(v):
                    visit(v)

    for item in items:
        visit(item)
    return index


def resolve(value, index):
    """What a value stands for: a link to another node by @id becomes that node, and a node seen more than once is
    the merged one. A link to a node the page doesn't describe stays a link."""
    if isinstance(value, dict) and "ref" in value and not is_item(value):
        return index.get(str(value.get("ref") or "").strip(), value)
    if is_item(value) and node_id(value):
        return index.get(node_id(value), value)
    return value


def links_from(node, index):
    """The @ids of the nodes this node links to, directly or through the items nested in it."""
    out, todo = set(), [node]
    while todo:
        cur = todo.pop()
        for values in cur["props"].values():
            for v in values:
                target = resolve(v, index)
                if not is_item(target):
                    continue
                tid = node_id(target)
                if tid and tid in index:
                    out.add(tid)
                elif target is not node:
                    todo.append(target)
    return out - {node_id(node)}


def jsonld_roots(items, index):
    """The JSON-LD items to list: nodes no other node links to, in page order. A node another one links to is shown
    inside it, as schema.org's validator does. Nodes that only link to each other in a loop start from the first."""
    tops = []
    for item in items:
        node = resolve(item, index)
        if not any(node is t for t in tops):
            tops.append(node)
    nodes = tops + [n for n in index.values() if not any(n is t for t in tops)]
    linked = set().union(*(links_from(n, index) for n in nodes)) if nodes else set()
    roots = [t for t in tops if not node_id(t) or node_id(t) not in linked]
    reached = set()

    def reach(node):
        todo = [node]
        while todo:
            for tid in links_from(todo.pop(), index):
                if tid not in reached:
                    reached.add(tid)
                    todo.append(index[tid])

    for r in roots:
        reach(r)
    for t in tops:
        if node_id(t) not in reached and not any(t is r for r in roots):
            roots.append(t)
            reached.add(node_id(t))
            reach(t)
    return roots


# ---------------------------------------------------------------------------
# Checking against schema.org
# ---------------------------------------------------------------------------


def say(names):
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " or " + names[-1]


def literal_problem(value, ranges):
    """Why a plain value doesn't fit what schema.org expects for a property, or None when it fits."""
    if any(is_text(r) for r in ranges):
        return None
    datatypes = [r for r in ranges if vocab()["types"].get(r, {}).get("datatype") or "Number" in lineage(r)]
    enums = [r for r in ranges if is_enum(r)]
    if len(datatypes) + len(enums) < len(ranges):
        return None  # an item is expected, and schema.org accepts a plain value in its place
    text = str(value).strip()
    member, foreign = term(text)
    members = vocab()["members"]
    if isinstance(value, bool):
        return None if "Boolean" in ranges else f"true or false where schema.org expects {say(ranges)}"
    if isinstance(value, (int, float)):
        if any("Number" in lineage(r) for r in ranges):
            if "Integer" in ranges and not any(r in ("Number", "Float") for r in ranges) and value != int(value):
                return f"{value} isn't a whole number, which schema.org expects (Integer)"
            return None
        return f"a number where schema.org expects {say(ranges)}"
    if "Boolean" in ranges and (text.lower() in ("true", "false") or member in ("True", "False")):
        return None
    if any("Number" in lineage(r) for r in ranges):
        integer_only = "Integer" in ranges and not any(r in ("Number", "Float") for r in ranges)
        if (INTEGER if integer_only else NUMBER).match(text):
            return None
    if "Date" in ranges and valid_date(text):
        return None
    if "DateTime" in ranges and valid_datetime(text):
        return None
    if "Time" in ranges and TIME.match(text):
        return None
    if enums and member in members and not foreign:
        if any(e in lineage(of) for of in members[member]["of"] for e in enums):
            return None
        return f"{member} is one of schema.org's {say(members[member]['of'])} values, not a {say(enums)} value"
    if enums:
        examples = [m for m, spec in members.items() if any(e in lineage(o) for o in spec["of"] for e in enums)][:3]
        return (f"\"{text[:60]}\" isn't one of schema.org's {say(enums)} values"
                + (f" (like {', '.join(examples)})" if examples else ""))
    if datatypes:
        shapes = {"Date": "a date like 2026-10-13", "DateTime": "a date and time like 2026-10-13T09:30",
                  "Time": "a time like 09:30", "Boolean": "true or false", "Number": "a number",
                  "Integer": "a whole number", "Float": "a number"}
        return f"\"{text[:60]}\" isn't " + " or ".join(dict.fromkeys(shapes.get(r, r) for r in ranges))
    return None


def valid_date(text):
    if not DATE.match(text):
        return False
    try:
        return len(text) < 10 or bool(date.fromisoformat(text))
    except ValueError:
        return False


def valid_datetime(text):
    if not DATETIME.match(text):
        return False
    try:
        return bool(datetime.fromisoformat(text.replace("Z", "+00:00")))
    except ValueError:
        return False


def check_item(item, where, issues, top=False, index=None, seen=None):
    """Check one item and everything nested in it, following links to other nodes. Adds issues as
    {Severity, Path, Message}; Path is the property path inside the item ("" for the item itself). A node linked
    from more than one place is checked once, where it first appears, so its mistakes aren't counted twice."""
    def flag(level, path, message):
        issues.append({"Severity": level, "Path": path, "Message": message})

    if item["vocab"] != "schema":
        return
    index = index or {}
    seen = set() if seen is None else seen
    if node_id(item):
        seen.add(node_id(item))
    v = vocab()
    known = []
    if not item["types"] and top:
        flag(WARNING, where, "No type is given, so schema.org can't say what this item is.")
    for raw in item["types"]:
        name, foreign = term(raw)
        if foreign:
            continue
        if name in v["types"]:
            known.append(name)
            spec = v["types"][name]
            if spec.get("part") == "pending":
                flag(WARNING, where, f"{name} is a pending schema.org type: proposed, and may still change.")
            if spec.get("part") == "attic":
                flag(WARNING, where, f"{name} is a retired schema.org type.")
            if spec.get("superseded"):
                flag(WARNING, where, f"{name} has been replaced in schema.org by {say(spec['superseded'])}.")
        elif name in v["members"]:
            flag(ERROR, where, f"{name} is a value of {say(v['members'][name]['of'])} in schema.org, not a type.")
        else:
            near = known_as(name, v["types"])
            flag(ERROR, where, f"{name} isn't a schema.org type." + (f" Schema.org has {near}." if near else ""))
    allowed = set().union(*(lineage(t) for t in known)) if known else None
    for raw, values in item["props"].items():
        name, foreign = term(raw)
        path = f"{where} › {name}" if where else name
        # Actions may annotate a property as name-input or name-output (schema.org/docs/actions.html), as in a
        # SearchAction's query-input; the annotation follows the property's own rules for where it's used.
        base = re.sub(r"-(input|output)$", "", name)
        annotation = base != name and base in v["properties"]
        spec = None if foreign else v["properties"].get(base if annotation else name)
        if not foreign and spec is None:
            near = known_as(name, v["properties"])
            flag(ERROR, path, f"{name} isn't a schema.org property." + (f" Schema.org has {near}." if near else ""))
        if spec:
            if spec.get("part") == "pending":
                flag(WARNING, path, f"{name} is a pending schema.org property: proposed, and may still change.")
            if spec.get("part") == "attic":
                flag(WARNING, path, f"{name} is a retired schema.org property.")
            if spec.get("superseded"):
                flag(WARNING, path, f"{name} has been replaced in schema.org by {say(spec['superseded'])}.")
            if allowed is not None and spec["domains"] and not allowed & set(spec["domains"]):
                flag(ERROR, path, f"{name} isn't a property of {say(known)} in schema.org. It belongs to "
                                  f"{say(spec['domains'][:4])}" + (" and others." if len(spec["domains"]) > 4 else "."))
        for i, value in enumerate(values):
            spot = f"{path} ({i + 1})" if len(values) > 1 else path
            value = resolve(value, index)
            if is_item(value):
                expects = ["PropertyValueSpecification"] if annotation else spec["ranges"] if spec else []
                if expects:
                    kinds = [term(t)[0] for t in value["types"] if not term(t)[1] and term(t)[0] in v["types"]]
                    if kinds and not any(r in lineage(k) for k in kinds for r in expects):
                        flag(WARNING, spot, f"{name} holds a {say(kinds)}, but schema.org expects {say(expects)}.")
                if not node_id(value) or node_id(value) not in seen:
                    check_item(value, spot, issues, index=index, seen=seen)
            elif isinstance(value, dict):
                continue  # a reference to another item by its @id
            elif value is None or (isinstance(value, str) and not value.strip()):
                flag(WARNING, spot, f"{name} is empty.")
            elif spec and spec["ranges"] and not annotation:
                problem = literal_problem(value, spec["ranges"])
                if problem:
                    flag(WARNING, spot, problem[0].upper() + problem[1:] + ".")


def type_names(item):
    return [term(t)[0] if not term(t)[1] else t for t in item["types"]] or ["No type"]


def tree(item, index, path="", depth=0, stack=(), rows=None, shown=None):
    """The item as schema.org's validator lays it out: @type and @id, then each property, with the items nested in
    a property indented under it, linked nodes included. A row's path matches the Path of the issues found there.
    A node linked from several places is shown in full each time, unless the tree has grown past TREE_LIMIT rows."""
    nid = node_id(item)
    rows = [] if rows is None else rows
    shown = set() if shown is None else shown
    if nid:
        shown.add(nid)
    if item["types"] or depth == 0:
        rows.append({"depth": depth, "name": "@type", "value": ", ".join(type_names(item)) if item["types"] else "(not given)",
                     "path": path if depth == 0 else None})
    if nid:
        rows.append({"depth": depth, "name": "@id", "value": nid, "path": None})
    stack = stack + ((nid,) if nid else ())
    for raw, values in item["props"].items():
        name = term(raw)[0]
        for i, value in enumerate(values):
            spot = (f"{path} › {name}" if path else name) + (f" ({i + 1})" if len(values) > 1 else "")
            value = resolve(value, index)
            if is_item(value):
                rows.append({"depth": depth, "name": name, "value": "", "path": spot})
                vid = node_id(value)
                # A node it sits in (a loop), or one already shown once the tree is long: listed by its @id
                if vid and (vid in stack or (vid in shown and len(rows) > TREE_LIMIT)):
                    rows.append({"depth": depth + 1, "name": "@id", "value": vid, "path": None})
                else:
                    tree(value, index, spot, depth + 1, stack, rows, shown)
            elif isinstance(value, dict):  # a link to something the page doesn't describe
                rows.append({"depth": depth, "name": name, "value": "", "path": spot})
                rows.append({"depth": depth + 1, "name": "@id", "value": str(value.get("ref") or ""), "path": None})
            else:
                text = "" if value is None else ("true" if value is True else "false" if value is False else str(value))
                rows.append({"depth": depth, "name": name, "value": text[:1000], "path": spot})
    return rows


def nested_types(rows):
    return [t for r in rows if r["name"] == "@type" and r["depth"] > 0 for t in r["value"].split(", ")]


def check_code(code, url=None, requested=None, source="page"):
    """Find and check every item in a page's code (or pasted JSON-LD). Returns the record to show and save."""
    problems = []
    text = (code or "").strip()
    if text[:1] in ("{", "["):
        text = f'<script type="application/ld+json">{text}</script>'
    root = parse_html(text)
    jsonld = jsonld_items(root, problems)
    index = link_nodes(jsonld)
    # RDFa is also used for other vocabularies (Wikipedia tags its own markup this way), so only schema.org RDFa is
    # listed; the rest is counted.
    rdfa = rdfa_items(root)
    found = ([("JSON-LD", i) for i in jsonld_roots(jsonld, index)] + [("Microdata", i) for i in microdata_items(root, problems)]
             + [("RDFa", i) for i in rdfa if i["vocab"] == "schema"])
    found.sort(key=lambda x: x[1]["line"])
    items = []
    for n, (fmt, item) in enumerate(found, 1):
        issues = []
        label = f"{', '.join(type_names(item))} on line {item['line']}"
        if item["vocab"] is None and fmt == "JSON-LD":
            issues.append({"Severity": ERROR, "Path": "", "Message": "No @context, so the types and properties can't "
                                                                      "be read as schema.org."})
        else:
            check_item(item, "", issues, top=True, index=index)
        for issue in issues:
            issue["Where"] = label + (f" › {issue['Path']}" if issue["Path"] else "")
        rows = tree(item, index)
        items.append({"n": n, "format": fmt, "types": type_names(item), "id": node_id(item), "nested": nested_types(rows),
                      "line": item["line"], "end": item.get("end") or item["line"], "vocab": item["vocab"],
                      "tree": rows, "issues": issues})
    return {"key": f"schema-{uuid.uuid4().hex[:12]}", "module": "schema", "mode": "free", "status": "finished",
            "label": f"Schema check: {url or 'pasted code'}",
            # To the microsecond, so two checks in the same second still list in the order they ran
            "created": datetime.now().isoformat(timespec="microseconds"), "cost": 0.0,
            "extra": {"url": url, "requested": requested, "source": source, "vocab": vocab()["version"],
                      "other_rdfa": len([i for i in rdfa if i["vocab"] != "schema"])},
            "items": items, "page_issues": problems,
            "code": (code or "")[:CODE_LIMIT]}  # moved to its own file by save(), so the library stays quick to open


def check_page(url):
    final, code = fetch(url)
    return check_code(code, url=final, requested=url.strip())


def summary(record):
    items = record.get("items") or []
    issues = [i for it in items for i in it["issues"]] + (record.get("page_issues") or [])
    schema_items = [it for it in items if it["vocab"] == "schema"]
    return {"items": len(items), "schema_items": len(schema_items),
            "types": sorted({t for it in schema_items for t in it["types"]}),
            "all_types": sorted({t for it in schema_items for t in it["types"] + it["nested"]}),
            "errors": len([i for i in issues if i["Severity"] == ERROR]),
            "warnings": len([i for i in issues if i["Severity"] == WARNING]),
            "formats": {f: len([it for it in items if it["format"] == f]) for f in FORMATS}}


def save(record):
    """Save the check to the library. The page's code goes in a file of its own next to it."""
    code = record.pop("code", None)
    if code:
        CODE_DIR.mkdir(parents=True, exist_ok=True)
        (CODE_DIR / f"{record['key']}.txt").write_text(code, encoding="utf-8")
    core.save_record(record)
    return record


def page_code(record):
    """The checked page's code, for the code panel, or None for checks saved before it was kept."""
    if record.get("code"):
        return record["code"]
    try:
        return (CODE_DIR / f"{record['key']}.txt").read_text(encoding="utf-8")
    except OSError:
        return None
