"""Client demos: a copy of one client's data in a folder of its own, for a client to try the dashboard.

The copy holds that client's project, its history and the saved reports about its site: audits, crawls, rankings,
competitors, its Business Profile and local grid scans, SERP checks that highlight it, and its Search Console and GA4
numbers (not the Google sign-ins). Keyword searches,
keyword lists, other clients and the spending log are left out. Your own data is only read, never changed.

Its desktop shortcut (desktop_app.py --demo) opens the copy in client demo mode (core.PRESENTER): no balance,
spending or Saved reports, Sandbox only, and nothing that costs credit is sent.
"""

import json
import re
import shutil
from datetime import datetime

import core
import google_data as gd
import rank_tracker as rt

DEMO_DIR = core.DATA_DIR / "demos"
MARK = "demo.json"  # in every demo folder; a folder without it is never replaced
FIRST_PORT, LAST_PORT = 8520, 8599  # each demo runs on its own port, so two can be open beside the main app
HISTORY_FILE = "client_history.json"
BRAND_FILE = "brand_terms.json"


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", str(name or "").lower()).strip("-") or "client"


def folder_for(client):
    return DEMO_DIR / slug(client.get("name") or client.get("domain"))


def info(client):
    """What demo.json says about this client's demo, or None when there isn't one."""
    try:
        return json.loads((folder_for(client) / MARK).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def request_domains(record):
    """The sites a saved record was about, from what was asked (not from what came back, which names other sites)."""
    found = []
    payload = record.get("payload")
    for item in payload if isinstance(payload, list) else [payload]:
        if not isinstance(item, dict):
            continue
        found += [item.get(k) for k in ("target", "target1", "target2")]
        for rule in item.get("filters") or []:
            if isinstance(rule, list) and len(rule) == 3 and rule[0] == "domain":
                found.append(rule[2])
    extra = record.get("extra") if isinstance(record.get("extra"), dict) else {}
    found += [extra.get(k) for k in ("domain", "target", "client", "highlight", "url", "home")]
    for business in (extra.get("business"), record.get("business")):
        if isinstance(business, dict):
            found.append(business.get("domain"))
    return {core.clean_domain(d) for d in found if isinstance(d, str) and d.strip()}


def business_names(record):
    extra = record.get("extra") if isinstance(record.get("extra"), dict) else {}
    return {str(b.get("name") or "").strip().lower() for b in (extra.get("business"), record.get("business"))
            if isinstance(b, dict) and b.get("name")}


def belongs(record, client):
    """True when a saved record is about this client: its project, its site, or its Google business."""
    if record.get("project") == client.get("id"):
        return True
    if record.get("module") == "client_refresh":  # one refresh covers every client, with what it cost
        return False
    if any(core.domain_matches(d, client.get("domain")) for d in request_domains(record)):
        return True
    return str(client.get("name") or "").strip().lower() in business_names(record)


def free_port(folder):
    """The port this demo already has, or the first one no other demo uses."""
    taken = {}
    for mark in DEMO_DIR.glob(f"*/{MARK}"):
        try:
            taken[mark.parent.name] = int(json.loads(mark.read_text(encoding="utf-8")).get("port"))
        except (OSError, ValueError, TypeError):
            continue
    if folder.name in taken:
        return taken[folder.name]
    used = set(taken.values())
    return next(p for p in range(FIRST_PORT, LAST_PORT + 1) if p not in used)


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def make(pid):
    """Copy one client's data into its demo folder. Making it again replaces that demo copy (only a folder holding
    demo.json, inside the demos folder). Returns demo.json's contents."""
    client = rt.load_projects().get(pid)
    if not client:
        raise ValueError("That client no longer exists.")
    folder = folder_for(client)
    if folder.resolve().parent != DEMO_DIR.resolve():
        raise ValueError("The demo folder isn't inside the demos folder, so nothing was copied.")
    port = free_port(folder)
    if folder.exists():
        if not (folder / MARK).is_file():
            raise ValueError(f"{folder} already exists and isn't a client demo, so it was left alone.")
        shutil.rmtree(folder)  # an earlier demo copy of this client, made by this function

    saves = folder / "saved_results"
    saves.mkdir(parents=True)
    copied = 0
    for path in sorted(core.SAVE_DIR.glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(record, dict) or not belongs(record, client):
            continue
        shutil.copy2(path, saves / path.name)
        copied += 1
        code = core.SAVE_DIR / "page_code" / f"{record.get('key')}.txt"
        if code.is_file():
            (saves / "page_code").mkdir(exist_ok=True)
            shutil.copy2(code, saves / "page_code" / code.name)

    write_json(folder / rt.PROJECTS_FILE.name, {pid: {**client, "daily": False}})
    google = gd.path(pid)  # the client's Search Console and GA4 numbers (never the Google sign-ins)
    if google.is_file():
        (folder / gd.DIR.name).mkdir(exist_ok=True)
        shutil.copy2(google, folder / gd.DIR.name / google.name)
    history = read_json(core.DATA_DIR / HISTORY_FILE)
    if history.get(pid):
        write_json(folder / HISTORY_FILE, {pid: history[pid]})
    brands = read_json(core.DATA_DIR / BRAND_FILE)
    own = {k: v for k, v in brands.items() if core.domain_matches(k, client.get("domain"))}
    if own:
        write_json(folder / BRAND_FILE, own)
    if core.LOCATION_DIR.is_dir():  # DataForSEO's place names, the same for everyone
        shutil.copytree(core.LOCATION_DIR, folder / core.LOCATION_DIR.name)
    write_json(folder / core.STATE_FILE.name, {"mode": core.SANDBOX, "fresh": False})
    mark = {"client": client.get("name"), "domain": client.get("domain"), "project": pid, "port": port,
            "made": datetime.now().isoformat(timespec="seconds"), "reports": copied}
    write_json(folder / MARK, mark)
    return {**mark, "folder": str(folder)}
