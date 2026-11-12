"""Rank tracker: where a client's site ranks in Google for chosen keywords, check after check.

A project is a client domain, its keywords and fixed search settings (country, optional city, device, how many
results to look through). Projects live in rank_projects.json in the data folder and are free to create and edit.
A check is one Google search per keyword. On Live they go to DataForSEO's queue (Standard is cheapest) in batches of
up to 100 and are collected for free as they finish; every Live check is saved. Sandbox checks run at once on
sample data and are kept only until the dashboard closes.
"""

import json
import math
import statistics
import uuid
from datetime import date, datetime

import streamlit as st

import core

PATH_POST = "/v3/serp/google/organic/task_post"
PATH_READY = "/v3/serp/google/organic/tasks_ready"
PATH_GET = "/v3/serp/google/organic/task_get/advanced/{id}"
PATH_LIVE = "/v3/serp/google/organic/live/advanced"
PROJECTS_FILE = core.DATA_DIR / "rank_projects.json"

QUEUES = {
    "Standard": {"price": 0.0006, "priority": 1,
                 "help": "Cheapest. Results usually arrive within minutes, sometimes up to 45."},
    "Priority": {"price": 0.0012, "priority": 2, "help": "Twice the price. Results usually arrive within about a minute."},
}
DEPTHS = [10, 20, 50, 100]
MAX_KEYWORDS = 100
DUE_DAYS = 7
PENDING_CODES = (40601, 40602)


def estimate(n_keywords, depth, queue):
    """Google charges per page of 10 results, for every keyword."""
    return n_keywords * math.ceil(depth / 10) * QUEUES[queue]["price"]


def clean_keywords(text_or_list):
    raw = text_or_list.replace(",", "\n").splitlines() if isinstance(text_or_list, str) else text_or_list
    out = []
    for line in raw:
        kw = " ".join(str(line).split()).lower()
        if kw and kw not in out:
            out.append(kw)
    return out


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------

def load_projects():
    try:
        return json.loads(PROJECTS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_projects(projects):
    PROJECTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROJECTS_FILE.write_text(json.dumps(projects, indent=1), encoding="utf-8")


def create_project(name, domain, keywords, country, language, location, device, depth, queue, keywords_required=True):
    """Returns the new project's id. location: {"name", "code"} for a city or region, or None for the whole country.
    A client added on the Projects page can start without keywords and get them later."""
    name, domain, keywords = " ".join((name or "").split()), core.clean_domain(domain), clean_keywords(keywords)
    if not name:
        raise ValueError("Give the project a name, like the client's name.")
    if not domain:
        raise ValueError("Type the client's domain, like clientdental.com.")
    if not core.valid_domain(domain):
        raise ValueError(core.DOMAIN_HINT)  # the same check as before a paid request
    if not keywords and keywords_required:
        raise ValueError("Add at least one keyword.")
    if len(keywords) > MAX_KEYWORDS:
        raise ValueError(f"A project can track up to {MAX_KEYWORDS} keywords. This list has {len(keywords)}.")
    projects = load_projects()
    pid = uuid.uuid4().hex[:10]
    now = datetime.now().isoformat(timespec="seconds")
    projects[pid] = {"id": pid, "name": name, "domain": domain, "keywords": keywords, "country": country,
                     "language": language, "location": location, "device": device, "depth": int(depth), "queue": queue,
                     "created": now, "updated": now}
    save_projects(projects)
    return pid


def set_keywords(pid, keywords, required=True):
    keywords = clean_keywords(keywords)
    if not keywords and required:
        raise ValueError("A project needs at least one keyword.")
    if len(keywords) > MAX_KEYWORDS:
        raise ValueError(f"A project can track up to {MAX_KEYWORDS} keywords. This list has {len(keywords)}.")
    projects = load_projects()
    projects[pid]["keywords"] = keywords
    projects[pid]["updated"] = datetime.now().isoformat(timespec="seconds")
    save_projects(projects)
    return keywords


def delete_project(pid):
    """Removes the project. Its saved checks stay in Saved reports."""
    projects = load_projects()
    projects.pop(pid, None)
    save_projects(projects)


def where(project):
    return (project.get("location") or {}).get("name") or project["country"]


def request_location(project):
    loc = project.get("location") or {}
    return {"location_code": loc.get("code") or core.COUNTRIES[project["country"]]["code"],
            "language_code": core.LANGUAGES[project["language"]]}


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

def parse_serp(result, domain):
    """Where the domain sits in one Google results page. Positions count the web listings the way Google does
    (core.web_listings): a featured snippet is position 1, so a site holding it ranks 1, and the results after it
    move down one. The map pack is reported separately, with its businesses (name and website) for local
    competitors."""
    res = result[0] if result and result[0] else {}
    items = core.fix_listings(res.get("items"))  # the real site of each result, not Google's redirect
    listings = core.web_listings(items)
    mine = [(pos, i) for pos, i in listings if core.domain_matches(i.get("domain"), domain)]
    local = [i for i in items if i.get("type") == "local_pack"]
    best = mine[0] if mine else (None, {})
    return {"position": best[0],
            "url": best[1].get("url"),
            "snippet": best[1].get("type") == "featured_snippet",
            "pages_ranking": len(mine),
            "features": [t for t in res.get("item_types") or [] if t != "organic"],
            "in_local_pack": any(core.domain_matches(i.get("domain"), domain) for i in local),
            "pack": [{"title": i.get("title"), "domain": core.clean_domain(i.get("domain"))} for i in local],
            "top": [{"domain": core.clean_domain(i.get("domain")), "position": pos} for pos, i in listings if pos <= 10]}


def start_check(project, module="rank_check", label=None, extra=None):
    """Send one search per keyword. Live: queued, collected later. Sandbox: answered at once. Returns the record.
    module, label and extra: a local competitor search uses the same searches, saved under its own name."""
    live = core.is_live()
    keywords = list(project["keywords"])
    if not keywords:
        raise core.DataForSEOError("This project has no keywords yet. Add some first.")
    settings = {k: project.get(k) for k in ("country", "language", "location", "device", "depth", "queue")}
    check_id = uuid.uuid4().hex[:12]
    record = {
        "key": f"{'rank' if module == 'rank_check' else 'comp-local'}-{check_id}", "module": module, "project": project.get("id"),
        "label": label or f"Rank check: {project['name']} ({len(keywords)} keyword{'s' if len(keywords) != 1 else ''})",
        "mode": "live" if live else "sandbox", "host": core.LIVE_HOST if live else core.SANDBOX_HOST,
        # To the microsecond, so two checks in the same second still sort in the order they ran
        "created": datetime.now().isoformat(timespec="microseconds"), "cost": 0.0, "status": "running",
        "extra": {"domain": project["domain"], "keywords": keywords, "settings": settings,
                  "estimate": estimate(len(keywords), project["depth"], project["queue"]), **(extra or {})},
        "tasks": {}, "results": {}, "errors": [], "polls": 0,
    }
    base = {**request_location(project), "device": project["device"], "depth": int(project["depth"])}
    if live:
        core.require_funds(record["extra"]["estimate"])
        tasks = [{**base, "keyword": kw, "priority": QUEUES[project["queue"]]["priority"], "tag": f"{check_id}|{n}"}
                 for n, kw in enumerate(keywords)]
        for i in range(0, len(tasks), 100):
            out = core.call_api_batch(PATH_POST, tasks[i:i + 100], host=core.LIVE_HOST)
            record["cost"] += out["cost"]
            for t in out["tasks"]:
                kw = (t.get("data") or {}).get("keyword")
                if t.get("status_code") == 20100 and t.get("id") and kw:
                    record["tasks"][t["id"]] = kw
                else:
                    record["errors"].append(f"{kw or 'A keyword'}: {t.get('status_message')}")
        if record["cost"]:
            st.session_state.spent = st.session_state.get("spent", 0.0) + record["cost"]
            st.session_state.pop("balance", None)
        if not record["tasks"]:
            record["status"] = "failed"
        core.save_record(record)
        return record
    bar = st.progress(0.0, text="Running the sandbox check...")
    for n, kw in enumerate(keywords):
        try:
            out = core.call_api(PATH_LIVE, [{**base, "keyword": kw}], host=core.SANDBOX_HOST)
            record["results"][kw] = parse_serp(out["result"], project["domain"])
        except core.DataForSEOError as err:
            record["results"][kw] = {"position": None, "error": str(err)}
        bar.progress((n + 1) / len(keywords), text=f"Sandbox check: {n + 1} of {len(keywords)} keywords")
    bar.empty()
    record["status"] = "finished"
    record["finished"] = datetime.now().isoformat(timespec="seconds")
    if module == "rank_check":
        st.session_state.setdefault("rank_sandbox_checks", []).append(record)
    return record


def poll(record, max_fetch=60):
    """Collect finished searches. Free: DataForSEO only charges for sending them."""
    pending = {tid: kw for tid, kw in (record.get("tasks") or {}).items() if kw not in record["results"]}
    if not pending:
        record["status"] = "finished"
        return record
    record["polls"] = record.get("polls", 0) + 1
    ready = []
    try:
        out = core.call_api_batch(PATH_READY, host=record.get("host") or core.LIVE_HOST, method="GET")
        ready = [r["id"] for t in out["tasks"] for r in t.get("result") or [] if r and r.get("id") in pending]
    except core.DataForSEOError:
        pass
    if not ready and record["polls"] % 6 == 0:
        ready = list(pending)[:10]
    for tid in ready[:max_fetch]:
        try:
            out = core.call_api_batch(PATH_GET.format(id=tid), host=record.get("host") or core.LIVE_HOST, method="GET")
        except core.DataForSEOError:
            continue
        task = out["tasks"][0] if out["tasks"] else {}
        code = task.get("status_code")
        if code == 20000:
            record["results"][pending[tid]] = parse_serp(task.get("result"), record["extra"]["domain"])
        elif code == 40102:
            record["results"][pending[tid]] = parse_serp([], record["extra"]["domain"])
        elif code not in PENDING_CODES:
            record["results"][pending[tid]] = {"position": None, "error": task.get("status_message")}
    if len(record["results"]) >= len(record["tasks"]):
        record["status"] = "finished"
        record["finished"] = datetime.now().isoformat(timespec="seconds")
    if record.get("mode") == "live":
        core.save_record(record)
    return record


def saved_checks(pid):
    """This project's saved Live checks, oldest first. Free to read in either mode."""
    found = [r for r in core.list_saved() if r.get("module") == "rank_check" and r.get("project") == pid]
    return sorted(found, key=lambda r: r.get("created") or "")


def checks_for(pid):
    """This project's checks, oldest first: saved Live checks on Live, this session's checks in Sandbox."""
    if core.is_live():
        return saved_checks(pid)
    found = [r for r in st.session_state.get("rank_sandbox_checks") or [] if r.get("project") == pid]
    return sorted(found, key=lambda r: r.get("created") or "")


def checked_today(checks):
    return any((c.get("created") or "")[:10] == date.today().isoformat() and c.get("status") != "failed" for c in checks)


def days_since(check):
    try:
        return (date.today() - datetime.fromisoformat(check.get("finished") or check.get("created")).date()).days
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Reading the results
# ---------------------------------------------------------------------------

def position(check, keyword):
    res = (check.get("results") or {}).get(keyword)
    return None if not res or res.get("error") else res.get("position")


def movement(before, now):
    """(label, places gained). Positions are None when the site isn't in the results checked."""
    if now is not None and before is not None:
        diff = before - now
        return ("Up" if diff > 0 else "Down" if diff < 0 else "Same"), diff
    if now is not None:
        return "New", None
    if before is not None:
        return "Lost", None
    return "", None


def keyword_rows(project, checks):
    """One row per tracked keyword, from the latest finished check, compared with the one before it."""
    done = [c for c in checks if c.get("status") == "finished"]
    if not done:
        return []
    latest, previous = done[-1], (done[-2] if len(done) > 1 else None)
    depth = int(latest["extra"]["settings"]["depth"])
    rows = []
    for kw in project["keywords"]:
        if kw not in (latest.get("results") or {}):
            rows.append({"Keyword": kw, "Position": None, "Status": "Not checked yet", "Change": None})
            continue
        res = latest["results"][kw]
        now = position(latest, kw)
        before = position(previous, kw) if previous and kw in (previous.get("results") or {}) else None
        status, diff = movement(before, now) if previous and kw in (previous.get("results") or {}) else ("", None)
        history = [position(c, kw) for c in done if kw in (c.get("results") or {})]
        found = [p for p in history if p]
        rows.append({"Keyword": kw, "Position": now, "Status": status, "Change": diff,
                     "Best": min(found) if found else None, "URL": res.get("url"),
                     "Trend": [(depth + 1 - p) if p else 0 for p in history],
                     "Snippet": "Yes" if res.get("snippet") else "",
                     "Local pack": "Yes" if res.get("in_local_pack") else "",
                     "Features": [core.SERP_FEATURE_NAMES.get(f, f.replace("_", " ").capitalize()) for f in res.get("features") or []],
                     "Error": res.get("error")})
    return rows


def checked_ok(check, keyword):
    """True when the check looked this keyword up without an error (found or not)."""
    res = (check.get("results") or {}).get(keyword)
    return bool(res) and not res.get("error")


def common_keywords(latest, previous):
    """The keywords both checks looked up, so a change compares like with like: keywords added or removed in
    between don't count as gains or losses."""
    return [kw for kw in latest["extra"]["keywords"] if checked_ok(latest, kw) and checked_ok(previous, kw)]


def check_summary(check, keywords=None):
    """A check's numbers over its keywords, or over `keywords` only (to compare two checks like with like).
    Keywords that couldn't be checked are left out. Average position counts a keyword that isn't in the results as
    one past the last position checked (21 for the top 20), as Advanced Web Ranking does (Semrush counts it as 100),
    so a keyword dropping out makes the average worse, never better. average_found is the average where the site
    shows up, the way Ahrefs reports it."""
    depth = int(check["extra"]["settings"]["depth"])
    keywords = check["extra"]["keywords"] if keywords is None else keywords
    positions = [position(check, kw) for kw in keywords if checked_ok(check, kw)]
    found = [p for p in positions if p]
    counted = [p or depth + 1 for p in positions]
    return {"checked": len(positions), "found": len(found), "top3": len([p for p in found if p <= 3]),
            "top10": len([p for p in found if p <= 10]),
            "average": sum(counted) / len(counted) if counted else None,
            "average_found": sum(found) / len(found) if found else None}


def movement_counts(rows):
    return {label: len([r for r in rows if r.get("Status") == label]) for label in ("Up", "Down", "New", "Lost", "Same")}


def competitors(check, domain, top=10):
    """Domains in the top 10 across the check's keywords, besides the client: how many keywords, average position."""
    seen = {}
    for res in (check.get("results") or {}).values():
        for item in res.get("top") or []:
            if item["domain"] and not core.domain_matches(item["domain"], domain):
                seen.setdefault(item["domain"], []).append(item["position"])
    rows = [{"Domain": d, "Keywords in top 10": len(p), "Average position": round(statistics.mean(p), 1),
             "Best position": min(p)} for d, p in seen.items()]
    return sorted(rows, key=lambda r: (-r["Keywords in top 10"], r["Average position"], r["Domain"]))[:top]
