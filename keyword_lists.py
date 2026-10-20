"""Keyword lists: keywords picked from any report and kept by name, such as one list per client.

Free: a list only keeps numbers already loaded. Lists live in keyword_lists.json in the data folder.
"""

import json
from datetime import date, datetime

import core

LISTS_FILE = core.DATA_DIR / "keyword_lists.json"
FIELDS = ["Keyword", "Intent", "Volume", "Google volume", "KD", "CPC", "Competition", "Words", "YoY %"]


def load():
    try:
        return json.loads(LISTS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(lists):
    LISTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    LISTS_FILE.write_text(json.dumps(lists, indent=1), encoding="utf-8")


def names():
    return sorted(load(), key=str.lower)


def clean_name(name):
    return " ".join((name or "").split())


def plain(value):
    """Table values as plain JSON: numpy numbers become Python numbers, blanks become None."""
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if value is None or (isinstance(value, float) and value != value):
        return None
    if hasattr(value, "item"):
        value = value.item()
        return None if isinstance(value, float) and value != value else value
    return value


def same_keyword(a, b):
    return (str(a.get("Keyword") or "").strip().lower() == str(b.get("Keyword") or "").strip().lower()
            and a.get("Country") == b.get("Country"))


def add(name, rows, country, language, data, source):
    """Add keyword rows to a list, starting the list if it's new. A keyword already in the list for the same
    country gets the newer numbers. Returns (added, updated)."""
    name = clean_name(name)
    if not name:
        raise ValueError("Give the new list a name first.")
    lists = load()
    entry = lists.setdefault(name, {"created": datetime.now().isoformat(timespec="seconds"), "keywords": []})
    added = updated = 0
    for row in rows:
        item = {field: plain(row.get(field)) for field in FIELDS}
        if not item["Keyword"]:
            continue
        item.update({"Country": country, "Language": language, "Data": data, "Source": source,
                     "Added": date.today().isoformat()})
        match = next((i for i, kept in enumerate(entry["keywords"]) if same_keyword(kept, item)), None)
        if match is None:
            entry["keywords"].append(item)
            added += 1
        else:
            entry["keywords"][match] = {**item, "Added": entry["keywords"][match].get("Added") or item["Added"]}
            updated += 1
    entry["updated"] = datetime.now().isoformat(timespec="seconds")
    save(lists)
    return added, updated


def remove(name, keywords):
    """Take keywords out of a list. keywords: rows with Keyword and Country. Returns how many were removed."""
    lists = load()
    entry = lists.get(name)
    if not entry:
        return 0
    before = len(entry["keywords"])
    entry["keywords"] = [k for k in entry["keywords"] if not any(same_keyword(k, r) for r in keywords)]
    entry["updated"] = datetime.now().isoformat(timespec="seconds")
    save(lists)
    return before - len(entry["keywords"])


def rename(old, new):
    new = clean_name(new)
    lists = load()
    if not new:
        raise ValueError("Type the new name first.")
    if new != old and new in lists:
        raise ValueError(f'There is already a list called "{new}".')
    lists[new] = lists.pop(old)
    save(lists)
    return new


def delete(name):
    lists = load()
    lists.pop(name, None)
    save(lists)
