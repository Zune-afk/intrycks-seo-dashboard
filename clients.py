"""Client projects: one card per client, like Ahrefs' Projects dashboard.

A client is a Rank tracker project (its name, domain, keywords and search settings, in rank_projects.json) with a
few more settings: a folder, a star, competitors, and whether the daily update includes it. A card shows
  - Health score: from the client's latest Technical audit (the share of crawled pages with no Critical or High
    finding), with its crawled, redirected, broken and blocked pages
  - Domain rank and referring domains (DataForSEO Backlinks), organic traffic, its value and organic keywords
    (DataForSEO Labs): snapshots kept in client_history.json, one per day at most, so changes and trend lines build
    up from the first refresh
  - Tracked keywords: the Rank tracker's checks, in Ahrefs' position groups (#1-3, #4-10, #11-20, #21+)
Changes compare today with the start of the chosen period (7 days, 30 days or 3 months), or with the earliest data
when there isn't that much yet.
"""

import json
from datetime import date, datetime, timedelta

import streamlit as st

import core
import rank_tracker as rt
import tech_audit as ta

HISTORY_FILE = core.DATA_DIR / "client_history.json"
PERIODS = {"Last 7 days": 7, "Last 30 days": 30, "Last 3 months": 91}
BUCKETS = [("#1-3", 1, 3), ("#4-10", 4, 10), ("#11-20", 11, 20), ("#21+", 21, None)]
MAX_COMPETITORS = 5
SETTINGS = {"folder": None, "starred": False, "competitors": [], "daily": True, "crawl_pages": 100,
            "crawl_mode": "Standard", "crawl_every": 7}
CRAWL_SCHEDULES = {"Every week": 7, "Every 2 weeks": 14, "Every month": 30, "Off": 0}  # days between crawls


# ---------------------------------------------------------------------------
# Clients
# ---------------------------------------------------------------------------

def load():
    """Every client (Rank tracker project), with the client settings filled in."""
    return {pid: {**SETTINGS, **p} for pid, p in rt.load_projects().items()}


def update(pid, **fields):
    """Change a client's settings (folder, star, competitors, daily update, scheduled crawl)."""
    projects = rt.load_projects()
    if pid not in projects:
        raise ValueError("That client no longer exists.")
    if "folder" in fields:
        fields["folder"] = " ".join((fields["folder"] or "").split()) or None
    if "competitors" in fields:
        fields["competitors"] = clean_competitors(fields["competitors"], projects[pid]["domain"])
    projects[pid].update(fields)
    projects[pid]["updated"] = datetime.now().isoformat(timespec="seconds")
    rt.save_projects(projects)
    return {**SETTINGS, **projects[pid]}


def clean_competitors(raw, own):
    text = raw if isinstance(raw, str) else "\n".join(raw or [])
    out = []
    for part in text.replace(",", "\n").splitlines():
        domain = core.clean_domain(part)
        if domain and "." in domain and domain != core.clean_domain(own) and domain not in out:
            out.append(domain)
    if len(out) > MAX_COMPETITORS:
        raise ValueError(f"Up to {MAX_COMPETITORS} competitors per client.")
    return out


def add_competitors(pid, domains):
    """Track more competitors for a client, after the ones it has. Returns (the client's list now, the domains
    added). Raises ValueError when that would go over the limit."""
    client = load().get(pid)
    if not client:
        raise ValueError("That client no longer exists.")
    have = list(client.get("competitors") or [])
    new = [d for d in clean_competitors(list(domains) if not isinstance(domains, str) else domains, "")
           if d not in have and d != core.clean_domain(client["domain"])]
    if len(have) + len(new) > MAX_COMPETITORS:
        room = MAX_COMPETITORS - len(have)
        raise ValueError(f"{client['name']} tracks {len(have)} of {MAX_COMPETITORS} competitors, so there's room for "
                         f"{room} more. Remove some under Settings first." if room else
                         f"{client['name']} already tracks {MAX_COMPETITORS} competitors. Remove some under Settings "
                         "first.")
    update(pid, competitors=have + new)
    return have + new, new


def folders(clients):
    return sorted({c["folder"] for c in clients.values() if c.get("folder")}, key=str.lower)


# ---------------------------------------------------------------------------
# Metrics history: one snapshot per client per day
# ---------------------------------------------------------------------------

def load_history():
    try:
        return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_snapshot(history, pid, snapshot, day=None):
    """Add today's numbers for a client, replacing any taken earlier the same day. Snapshots stay in date order."""
    day = day or date.today().isoformat()
    kept = [s for s in history.get(pid, []) if s.get("date") != day]
    history[pid] = sorted(kept + [{**snapshot, "date": day}], key=lambda s: s["date"])
    return history


def write_history(history):
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.write_text(json.dumps(history, indent=1), encoding="utf-8")


def as_date(text):
    try:
        return date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


ETV_FIELDS = ("traffic", "value")  # built on DataForSEO's estimated traffic, which changes method on core.ETV_SWITCH


def etv_switch_in_period(snapshots, days, today=None):
    """True when the period reaches back before DataForSEO's traffic estimate switch and there are numbers from
    both sides of it, so traffic changes start from the switch instead of the period's start."""
    dates = [d for d in (as_date(s.get("date")) for s in snapshots or []) if d]
    start = (today or date.today()) - timedelta(days=days)
    return bool(dates) and core.etv_model(dates[-1]) == "new" and start < core.ETV_SWITCH \
        and any(core.etv_model(d) == "earlier" for d in dates)


def trend(snapshots, field, days, today=None, who=None):
    """(value now, change over the period or None, values over the period for a trend line). The change compares
    the latest snapshot with the last one taken on or before the period's start, or with the earliest one when the
    history is shorter than the period. who: a competitor's domain, to read its numbers instead of the client's.
    Traffic and its value only compare numbers from the same side of DataForSEO's switch to a new traffic estimate
    (core.ETV_SWITCH), so the switch never shows as a rise or a fall."""
    def get(s):
        source = (s.get("competitors") or {}).get(who) or {} if who else s
        return source.get(field)

    rows = [(as_date(s.get("date")), get(s)) for s in snapshots or []]
    rows = [(d, v) for d, v in rows if d and v is not None]
    if not rows:
        return None, None, []
    if field in ETV_FIELDS:
        # Only numbers from the same side of DataForSEO's traffic estimate switch are compared
        model = core.etv_model(rows[-1][0])
        rows = [(d, v) for d, v in rows if core.etv_model(d) == model]
    today = today or date.today()
    start = today - timedelta(days=days)
    before = [v for d, v in rows if d <= start]
    base = before[-1] if before else rows[0][1]
    latest = rows[-1][1]
    series = ([before[-1]] if before else []) + [v for d, v in rows if d > start]
    return latest, (latest - base) if len(rows) > 1 else None, series


# ---------------------------------------------------------------------------
# Refreshing the numbers: a few requests cover every client
# ---------------------------------------------------------------------------

LABS = "/v3/dataforseo_labs/google"
PATH_OVERVIEW = f"{LABS}/domain_rank_overview/live"
PATH_BULK_TRAFFIC = f"{LABS}/bulk_traffic_estimation/live"
PATH_BULK_RANKS = "/v3/backlinks/bulk_ranks/live"
PATH_BULK_REFDOMAINS = "/v3/backlinks/bulk_referring_domains/live"
BACKLINKS_TASK = 0.024        # Backlinks API: per request (DataForSEO's pricing page, after the July 2026 rise)
BACKLINKS_ITEM = 0.000036     # ...plus per domain returned
BULK_TARGETS = 1000           # domains one bulk request takes


def location_of(project):
    return {"location_code": core.COUNTRIES[project["country"]]["code"],
            "language_code": core.LANGUAGES[project["language"]]}


def refresh_requests(projects):
    """(name, path, payload) for every request a refresh sends: one Labs overview per client (traffic, its value,
    keywords), one bulk Backlinks request each for domain rank and referring domains covering every client and
    competitor, and one bulk Labs request per country for the competitors' traffic and keywords. Domain-level
    numbers are country-wide: a city setting only changes where rankings are checked."""
    out, domains, rivals = [], [], {}
    for p in projects:
        out.append((f"overview|{p['id']}", PATH_OVERVIEW, [{"target": p["domain"], **location_of(p)}]))
        for d in [p["domain"]] + list(p.get("competitors") or []):
            if d not in domains:
                domains.append(d)
        loc = tuple(location_of(p).values())
        for d in p.get("competitors") or []:
            rivals.setdefault(loc, [])
            if d not in rivals[loc]:
                rivals[loc].append(d)
    for i in range(0, len(domains), BULK_TARGETS):
        part = domains[i:i + BULK_TARGETS]
        out.append(("ranks", PATH_BULK_RANKS, [{"targets": part, "rank_scale": "one_hundred"}]))
        out.append(("refdomains", PATH_BULK_REFDOMAINS, [{"targets": part}]))
    for (loc_code, lang_code), targets in rivals.items():
        for i in range(0, len(targets), BULK_TARGETS):
            out.append(("traffic", PATH_BULK_TRAFFIC, [{"targets": targets[i:i + BULK_TARGETS], "location_code": loc_code,
                                                         "language_code": lang_code}]))
    return out


def refresh_estimate(projects):
    total = 0.0
    for name, _, payload in refresh_requests(projects):
        task = payload[0]
        if name.startswith("overview"):
            total += core.labs_estimate(1)
        elif name == "traffic":
            total += core.labs_estimate(len(task["targets"]))
        else:
            total += BACKLINKS_TASK + BACKLINKS_ITEM * len(task["targets"])
    return round(total, 6)


def whole(value):
    """Rounded the ordinary way (1234.5 is 1235), for numbers that are never negative."""
    return None if value is None else int(float(value) + 0.5)


def by_target(result):
    """Bulk replies, by domain."""
    items = ((result or [{}])[0] or {}).get("items") or []
    return {core.clean_domain(i.get("target")): i for i in items if i and i.get("target")}


def snapshots_from(projects, replies):
    """Each client's numbers from a refresh's replies: {name: result}. Missing pieces stay out, never zero."""
    ranks, refs, traffic = {}, {}, {}
    for name, result in replies.items():
        if name == "ranks":
            ranks.update(by_target(result))
        elif name == "refdomains":
            refs.update(by_target(result))
        elif name == "traffic":
            traffic.update(by_target(result))
    out = {}
    for p in projects:
        snap = {"country": p["country"]}
        overview = replies.get(f"overview|{p['id']}")
        if overview is not None:
            items = [i for i in (((overview or [{}])[0] or {}).get("items") or []) if i]
            organic = ((items[0].get("metrics") or {}).get("organic") or {}) if items else {}
            snap.update({"traffic": whole(organic.get("etv") or 0), "keywords": organic.get("count") or 0,
                         "value": whole(organic.get("estimated_paid_traffic_cost") or 0)})
        own = core.clean_domain(p["domain"])
        if own in ranks:
            snap["rank"] = ranks[own].get("rank")
        if own in refs:
            snap["refdomains"] = refs[own].get("referring_main_domains")
        rivals = {}
        for d in p.get("competitors") or []:
            organic = ((traffic.get(d) or {}).get("metrics") or {}).get("organic") or {}
            rivals[d] = {k: v for k, v in {"rank": (ranks.get(d) or {}).get("rank"),
                                           "refdomains": (refs.get(d) or {}).get("referring_main_domains"),
                                           "traffic": whole(organic.get("etv")),
                                           "keywords": organic.get("count")}.items() if v is not None}
        if rivals:
            snap["competitors"] = rivals
        out[p["id"]] = snap
    return out


def refresh(projects, host, call=None, history=None):
    """Send a refresh's requests and keep each client's numbers in the history. Returns (cost, problems).
    A request that fails leaves its numbers out; the rest are still kept. history: a dict to keep Sandbox numbers
    in instead of client_history.json, so made-up numbers never mix with real ones."""
    call = call or core.call_api
    keep = history is None
    replies, cost, problems = {}, 0.0, []
    for name, path, payload in refresh_requests(projects):
        try:
            out = call(path, payload, host=host)
        except core.DataForSEOError as err:
            problems.append(f"{name.split('|')[0]}: {err}")
            if err.auth_problem:
                break
            continue
        replies[name] = out["result"]
        cost += float(out.get("cost") or 0)
    history = load_history() if keep else history
    for pid, snap in snapshots_from(projects, replies).items():
        if len(snap) > 1:  # more than the country
            save_snapshot(history, pid, snap)
    if keep:
        write_history(history)
    return round(cost, 6), problems


def save_refresh_record(projects, cost, scheduled=False):
    """A Live refresh in the library, with its cost and the numbers it brought, like every other Live request."""
    history = load_history()
    now = datetime.now()
    record = {"key": f"client-refresh-{now.strftime('%Y%m%d%H%M%S%f')}", "module": "client_refresh",
              "label": f"Projects: domain numbers for {len(projects)} client{'s' if len(projects) != 1 else ''}",
              "mode": "live", "created": now.isoformat(timespec="seconds"), "cost": cost,
              "extra": {"scheduled": scheduled},
              "rows": [{"Client": p["name"], "Domain": p["domain"],
                        **{k: (history.get(p["id"]) or [{}])[-1].get(k) for k in ("rank", "refdomains", "traffic", "value",
                                                                                     "keywords")}} for p in projects]}
    core.save_record(record)
    return record


def last_refresh(snapshots):
    return as_date(snapshots[-1]["date"]) if snapshots else None


# ---------------------------------------------------------------------------
# Tracked keywords: the Rank tracker's checks in position groups
# ---------------------------------------------------------------------------

def bucket_of(pos):
    for label, lo, hi in BUCKETS:
        if pos is not None and pos >= lo and (hi is None or pos <= hi):
            return label
    return None


def check_date(check):
    return as_date(check.get("finished") or check.get("created"))


def tracked(project, checks, days, today=None):
    """The latest finished check against the one at the start of the period: keywords tracked, how many moved up
    and down, and how many sit in each position group now with the change. None before the first check."""
    done = [c for c in checks if c.get("status") == "finished" and check_date(c)]
    if not done:
        return None
    latest = done[-1]
    start = (today or date.today()) - timedelta(days=days)
    earlier = [c for c in done[:-1] if check_date(c) <= start]
    base = earlier[-1] if earlier else (done[0] if len(done) > 1 else None)
    keywords = [kw for kw in latest["extra"]["keywords"] if kw in (latest.get("results") or {})]
    now = {kw: rt.position(latest, kw) for kw in keywords}
    then = {kw: rt.position(base, kw) for kw in keywords if kw in (base.get("results") or {})} if base else {}
    up = down = 0
    for kw, pos in now.items():
        if kw not in then:
            continue
        status, _ = rt.movement(then[kw], pos)
        up += status in ("Up", "New")
        down += status in ("Down", "Lost")
    buckets = []
    for label, _, _ in BUCKETS:
        count = len([p for p in now.values() if bucket_of(p) == label])
        before = len([p for p in then.values() if bucket_of(p) == label]) if base else None
        buckets.append({"label": label, "count": count, "change": None if before is None else count - before})
    return {"tracked": len(keywords), "up": up if base else None, "down": down if base else None,
            "buckets": buckets, "checked": check_date(latest), "compared": check_date(base) if base else None,
            "depth": int(latest["extra"]["settings"]["depth"])}


# ---------------------------------------------------------------------------
# Health: the latest Technical audit of the client's domain
# ---------------------------------------------------------------------------

_HEALTH_CACHE = {}  # crawl key: summary, since building the findings of a big crawl takes a moment


def crawls_for(domain, records=None):
    """Finished crawls of this domain (Live, saved), oldest first."""
    records = core.list_saved() if records is None else records
    domain = core.clean_domain(domain)
    found = [r for r in records if r.get("module") == "technical" and r.get("report") and not ta.failed(r)
             and core.clean_domain((r.get("extra") or {}).get("domain")) == domain]
    return sorted(found, key=lambda r: r.get("created") or "")


def crawl_summary(record):
    """Health score and page counts of one finished crawl, counted the way Ahrefs' card counts them: crawled,
    redirects (3xx), broken (anything but 2xx and 3xx, failed loads included) and blocked by robots.txt."""
    cache_key = (record.get("key"), (record.get("report") or {}).get("fetched"),
                 (record.get("report") or {}).get("details"), json.dumps(ta.view_of(record), sort_keys=True))
    if cache_key in _HEALTH_CACHE:
        return _HEALTH_CACHE[cache_key]
    report = record.get("report") or {}
    pages = ta.report_pages(record)
    findings, _ = ta.build_findings(record)
    codes = [p.get("status_code") or 0 for p in pages]
    summary = {"score": ta.health(findings, pages), "crawled": len(pages),
               "redirects": len([c for c in codes if 300 <= c < 400]),
               "broken": len([c for c in codes if not 200 <= c < 400]),
               "blocked": len([i for i in report.get("non_indexable") or []
                               if i and "robots" in str(i.get("reason") or "").lower()]),
               "date": as_date(record.get("created")), "key": record.get("key")}
    _HEALTH_CACHE[cache_key] = summary
    return summary


def health(domain, records=None):
    """The latest crawl's summary, with the score's change since the crawl before it. None before any crawl."""
    crawls = crawls_for(domain, records)
    if not crawls:
        return None
    now = crawl_summary(crawls[-1])
    before = crawl_summary(crawls[-2]) if len(crawls) > 1 else None
    change = (now["score"] - before["score"]) if before and None not in (now["score"], before["score"]) else None
    return {**now, "change": change}
