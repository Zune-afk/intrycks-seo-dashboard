"""Build static/schemaorg-vocab.json, the schema.org vocabulary the Schema checker validates against.

It keeps only what validation needs: every type with its parent types, every property with the types it belongs to
(domainIncludes) and the values it expects (rangeIncludes), the members of each enumeration (like Monday or InStock),
and which terms are pending, retired or replaced. Descriptions and links are left out.

Run it when schema.org publishes a new release (schema.org/docs/releases.html):
    py -I tools/build_schema_vocab.py
It downloads the release's "all" vocabulary file. Or pass a file already downloaded:
    py -I tools/build_schema_vocab.py path\\to\\schemaorg-all-https.jsonld 30.1

The schema.org vocabulary is published by schema.org under the Creative Commons Attribution-ShareAlike licence
(CC BY-SA 3.0); the file this writes carries that notice.
"""

import json
import re
import sys
import urllib.request
from pathlib import Path

SITE = "https:" + "/" * 2 + "schema.org"
SOURCE = SITE + "/version/latest/schemaorg-all-https.jsonld"
OUT = Path(__file__).resolve().parent.parent / "static" / "schemaorg-vocab.json"
FLAGGED = {"pending", "attic"}  # pending: proposed, may change; attic: retired


def ids(value):
    """The schema.org names in a node's link field, which holds one {"@id"} or a list of them."""
    items = value if isinstance(value, list) else [value] if value else []
    return [i["@id"][7:] for i in items if isinstance(i, dict) and str(i.get("@id", "")).startswith("schema:")]


def section(node):
    part = (node.get("schema:isPartOf") or {}).get("@id", "")
    name = part.split("/")[-1].split(".")[0]
    return name if name in FLAGGED else None


def build(graph, version):
    types, props, members = {}, {}, {}
    class_ids = {n["@id"] for n in graph if "rdfs:Class" in (n["@type"] if isinstance(n["@type"], list) else [n["@type"]])}
    for n in graph:
        if not str(n.get("@id", "")).startswith("schema:"):
            continue
        name = n["@id"][7:]
        kinds = n["@type"] if isinstance(n["@type"], list) else [n["@type"]]
        entry = {}
        if section(n):
            entry["part"] = section(n)
        if ids(n.get("schema:supersededBy")):
            entry["superseded"] = ids(n.get("schema:supersededBy"))
        if "rdfs:Class" in kinds:
            types[name] = {"parents": ids(n.get("rdfs:subClassOf")), **entry}
            if "schema:DataType" in kinds:
                types[name]["datatype"] = True
        elif "rdf:Property" in kinds:
            props[name] = {"domains": ids(n.get("schema:domainIncludes")), "ranges": ids(n.get("schema:rangeIncludes")),
                           **entry}
        else:
            # An enumeration member, like Monday (a DayOfWeek) or InStock (an ItemAvailability)
            of = [k[7:] for k in kinds if k in class_ids]
            if of:
                members[name] = {"of": of, **entry}
    return {"version": version, "licence": "schema.org vocabulary, CC BY-SA 3.0, built by tools/build_schema_vocab.py",
            "types": dict(sorted(types.items())), "properties": dict(sorted(props.items())),
            "members": dict(sorted(members.items()))}


def latest_version():
    with urllib.request.urlopen(SITE + "/version/latest/", timeout=60) as resp:
        found = re.search(r"Version (\d+\.\d+)", resp.read().decode("utf-8", "replace"))
    return found.group(1) if found else "latest"


def main():
    if len(sys.argv) > 1:
        raw = Path(sys.argv[1]).read_text(encoding="utf-8")
        version = sys.argv[2] if len(sys.argv) > 2 else "unknown"
    else:
        with urllib.request.urlopen(SOURCE, timeout=120) as resp:
            raw = resp.read().decode("utf-8")
        version = latest_version()
    vocab = build(json.loads(raw)["@graph"], version)
    text = json.dumps(vocab, separators=(",", ":"), ensure_ascii=False)
    assert "/" * 2 not in text, "a link slipped into the vocabulary file"
    OUT.write_text(text, encoding="utf-8")
    print(f"schema.org {version}: {len(vocab['types'])} types, {len(vocab['properties'])} properties, "
          f"{len(vocab['members'])} enumeration values, written to {OUT}")


if __name__ == "__main__":
    main()
