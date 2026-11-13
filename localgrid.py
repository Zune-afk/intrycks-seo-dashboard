"""Local rank grid: where a business ranks in Google Maps across a grid of points around it (like Local Falcon).

How it stays accurate
- Each grid point is its own Google Maps search at that exact spot ("latitude,longitude,zoom", 7 decimals).
- search_places is turned off for grid searches, as DataForSEO recommends for local-intent keywords.
- The business is matched by Google's listing id (cid), then place_id, then website, then exact name.

How it saves credit
- The Standard queue ($0.0006 per point) is the default; Priority ($0.0012) is optional. Live mode isn't used for grids.
- Up to 100 points go in one request. Depth is 20, inside the cheapest billing tier (up to 100 results).
- Collecting results is free, and every result is saved as it arrives.
- Looking up a business costs one live search; the profile is then saved and reused for free.
"""

import math
import re
import uuid
from datetime import datetime
from urllib.parse import unquote_plus, urlsplit

import pandas as pd
import requests
import streamlit as st

import core
import ui

PATH_POST = "/v3/serp/google/maps/task_post"
PATH_READY = "/v3/serp/google/maps/tasks_ready"
PATH_GET = "/v3/serp/google/maps/task_get/advanced/{id}"
PATH_LIVE = "/v3/serp/google/maps/live/advanced"

QUEUES = {
    "Standard": {"price": 0.0006, "priority": 1,
                 "help": "Cheapest. Results usually arrive within about 5 minutes, occasionally longer."},
    "Priority": {"price": 0.0012, "priority": 2,
                 "help": "Twice the price. Results usually arrive within about a minute."},
}
LOOKUP_PRICE = 0.002
DEPTH = 20
NOT_FOUND = DEPTH + 1
GRID_SIZES = [3, 5, 7, 9]
ZOOMS = {
    12: "12z, wide area",
    13: "13z, recommended",
    14: "14z, closer",
    15: "15z, neighbourhood",
}
KM_PER_MILE = 1.609344
PENDING_CODES = (40601, 40602)

BANDS = [
    (1, 3, "1 to 3", ui.GOOD_STRONG, ui.WHITE),
    (4, 6, "4 to 6", ui.WARN_FILL, ui.INK),
    (7, 10, "7 to 10", ui.ORANGE_FILL, ui.INK),
    (11, 20, "11 to 20", ui.BAD_FILL, ui.WHITE),
    (NOT_FOUND, NOT_FOUND, "Not in top 20", ui.FAINT, ui.WHITE),
]
# Summary groups used on the map card, as in Local Falcon: High 1-3, Med 4-10, Low 11-20, Out = not in the top 20.
GROUPS = [("High", 1, 3, ui.GOOD_STRONG), ("Med", 4, 10, ui.WARN_FILL), ("Low", 11, 20, ui.BAD_FILL),
          ("Out", NOT_FOUND, NOT_FOUND, ui.NEUTRAL_FILL)]


def band(rank):
    value = rank or NOT_FOUND
    for lo, hi, label, color, text in BANDS:
        if lo <= value <= hi:
            return label, color, text
    return BANDS[-1][2], BANDS[-1][3], BANDS[-1][4]


def default_unit(country):
    return "mi" if country in ("United States", "United Kingdom") else "km"


def to_km(value, unit):
    return float(value) * (KM_PER_MILE if unit == "mi" else 1.0)


def km_per_degree(lat):
    """Length of one degree of latitude and of longitude at this latitude (WGS84 series), in km."""
    phi = math.radians(lat)
    lat_km = (111132.92 - 559.82 * math.cos(2 * phi) + 1.175 * math.cos(4 * phi) - 0.0023 * math.cos(6 * phi)) / 1000
    lng_km = (111412.84 * math.cos(phi) - 93.5 * math.cos(3 * phi) + 0.118 * math.cos(5 * phi)) / 1000
    return lat_km, lng_km


def grid_points(lat, lng, size, spacing_km):
    """Square grid centred on (lat, lng), with points exactly spacing_km apart along every row and column.
    Row 0 is the north edge, column 0 the west edge."""
    half = (size - 1) / 2
    lat_km, _ = km_per_degree(lat)
    points = []
    for r in range(size):
        row_lat = lat + (half - r) * spacing_km / lat_km
        _, row_lng_km = km_per_degree(row_lat)
        for c in range(size):
            points.append({"row": r, "col": c,
                           "lat": round(row_lat, 7),
                           "lng": round(lng + (c - half) * spacing_km / row_lng_km, 7)})
    return points


def estimate(size, n_keywords, queue):
    return estimate_points(size * size, n_keywords, queue)


def estimate_points(n_points, n_keywords, queue):
    """A scan's cost: one Maps search per point and keyword."""
    return n_points * max(n_keywords, 1) * QUEUES[queue]["price"]


# ---------------------------------------------------------------------------
# The grid's layout: the square grid, with points the user dragged elsewhere ("moved") or left out ("removed")
# on the preview map. Points keep their row and column, so the grid view and history still line up.
# ---------------------------------------------------------------------------

MAX_MOVE_KM = 50  # a dragged point further than this from the business is refused (a slip of the mouse)


def default_layout(business, settings):
    spacing_km = to_km(settings["spacing"], settings["unit"])
    center = settings.get("center") or (business["lat"], business["lng"])
    return grid_points(center[0], center[1], settings["size"], spacing_km)


def layout_key(business, settings):
    """What a layout belongs to: a new business, grid size or spacing starts again from the square grid."""
    return "|".join(str(x) for x in (business_key(business), settings["size"], settings["spacing"],
                                     settings["unit"], settings.get("center")))


def active_points(points):
    """The points a scan searches from: every point not left out."""
    return [{k: p[k] for k in ("row", "col", "lat", "lng", "moved") if k in p} for p in points if not p.get("removed")]


def layout_counts(points):
    moved = len([p for p in points if p.get("moved") and not p.get("removed")])
    removed = len([p for p in points if p.get("removed")])
    return moved, removed


def scan_layout_text(record):
    """For a finished scan: "Searched from 23 of the 5x5 grid's 25 points: 1 moved, 2 left out.", or ""."""
    extra = record.get("extra") or {}
    size = (extra.get("settings") or {}).get("size") or 0
    points = extra.get("points") or []
    moved = len([p for p in points if p.get("moved")])
    left_out = size * size - len(points)
    if not moved and left_out <= 0:
        return ""
    bits = ([f"{moved} moved"] if moved else []) + ([f"{left_out} left out"] if left_out > 0 else [])
    return (f"Searched from {len(points)} of the {size}x{size} grid's {size * size} points, as adjusted on the map: "
            + ", ".join(bits) + ".")


def layout_text(points):
    """Like "23 points: 2 moved, 2 left out", or "" for the plain grid."""
    moved, removed = layout_counts(points)
    if not moved and not removed:
        return ""
    bits = ([f"{moved} moved"] if moved else []) + ([f"{removed} left out"] if removed else [])
    return f"{len(points) - removed} points: " + ", ".join(bits)


def apply_edit(points, edited, business):
    """The layout after an edit on the map, checked: the same rows and columns, real coordinates, nothing dragged
    more than MAX_MOVE_KM from the business. Returns the new points, or None when the edit doesn't fit."""
    if not isinstance(edited, list) or len(edited) != len(points):
        return None
    by_spot = {(p["row"], p["col"]): p for p in points}
    out = []
    for e in edited:
        try:
            spot = (int(e["row"]), int(e["col"]))
            lat, lng = round(float(e["lat"]), 7), round(float(e["lng"]), 7)
        except (KeyError, TypeError, ValueError):
            return None
        old = by_spot.get(spot)
        if not old or not (-90 <= lat <= 90 and -180 <= lng <= 180):
            return None
        lat_km, lng_km = km_per_degree(business["lat"])
        if math.hypot((lat - business["lat"]) * lat_km, (lng - business["lng"]) * lng_km) > MAX_MOVE_KM:
            return None
        moved = bool(e.get("moved")) or (lat, lng) != (old["lat"], old["lng"])
        point = {"row": spot[0], "col": spot[1], "lat": lat, "lng": lng}
        if moved:
            point["moved"] = True
        if e.get("removed"):
            point["removed"] = True
        out.append(point)
    return sorted(out, key=lambda p: (p["row"], p["col"]))


def leave_out_centre(points):
    """Leave out the middle point (often the business's own front door), or bring it back."""
    size = round(math.sqrt(len(points)))
    mid = int((size - 1) / 2)
    return [{**p, "removed": not p.get("removed")} if (p["row"], p["col"]) == (mid, mid) else p for p in points]


def host():
    return core.LIVE_HOST if core.is_live() else core.SANDBOX_HOST


def _charge(cost):
    if core.is_live() and cost:
        st.session_state.spent = st.session_state.get("spent", 0.0) + cost
        st.session_state.pop("balance", None)


# ---------------------------------------------------------------------------
# Businesses
# ---------------------------------------------------------------------------

def business_from_item(item):
    rating = item.get("rating") or {}
    return {
        "name": item.get("title"), "cid": str(item.get("cid") or "") or None, "place_id": item.get("place_id"),
        "lat": item.get("latitude"), "lng": item.get("longitude"), "address": item.get("address"),
        "domain": core.clean_domain(item.get("domain") or "") or None, "category": item.get("category"),
        "rating": rating.get("value"), "reviews": rating.get("votes_count"), "phone": item.get("phone"),
        "claimed": item.get("is_claimed"), "feature_id": (item.get("feature_id") or "").lower() or None,
    }


# A Google error or a timeout gets one more try in the business lookup. DataForSEO's own faults (5xxxx) are
# already retried inside core.call_api.
LOOKUP_RETRY = (40101, 40103, "timeout")


def with_link_hint(err):
    return core.DataForSEOError(
        f"{err} Pasting the business's Google Maps link instead is free and doesn't depend on DataForSEO.",
        code=err.code)


def lookup_business(name, area, m):
    """One live Google Maps search for the business by name. Returns candidate listings.
    Temporary errors get one automatic retry; failed requests aren't charged."""
    task = {"keyword": f"{name} {area}".strip(), "location_code": m["loc_code"], "language_code": m["lang_code"],
            "depth": 10}
    core.require_funds(LOOKUP_PRICE)
    try:
        out = core.call_api(PATH_LIVE, [task], host=host(), timeout=60)
    except core.DataForSEOError as err:
        if core.is_temporary(err.code):
            raise with_link_hint(err)
        if err.code not in LOOKUP_RETRY:
            raise
        try:
            out = core.call_api(PATH_LIVE, [{**task, "search_places": False}], host=host(), timeout=60)
        except core.DataForSEOError as err2:
            raise with_link_hint(err2)
    _charge(out["cost"])
    result = out["result"][0] if out["result"] else {}
    items = [i for i in (result.get("items") or []) if i and i.get("type") == "maps_search"]
    return [business_from_item(i) for i in items if i.get("latitude") is not None], out["cost"]


FEATURE_ID = re.compile(r"(0x[0-9a-f]+):(0x[0-9a-f]+)", re.I)
PIN = re.compile(r"!3d(-?\d+(?:\.\d+)?)!4d(-?\d+(?:\.\d+)?)")
VIEW = re.compile(r"@(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)")
LL_PARAM = re.compile(r"[?&](?:ll|q)=(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)")
SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I)
CID_PARAM = re.compile(r"[?&](?:cid|ludocid)=(\d+)")
SHORT_HOSTS = ("maps.app.goo.gl", "goo.gl")


def resolve_short_link(url):
    """Share links (maps.app.goo.gl) redirect to the full Google Maps address; follow them. Free."""
    try:
        resp = requests.get(url, allow_redirects=True, timeout=15,
                            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
        return resp.url
    except requests.exceptions.RequestException:
        return url


def business_from_link(text):
    """Read a business straight from its Google Maps link: name, listing id and pin coordinates. No API cost.
    Returns (business, problem). The listing's CID is the decimal form of the second half of its 0x...:0x... id."""
    raw = (text or "").strip()
    if not raw:
        return None, "Paste the link first."
    host = urlsplit(raw if SCHEME.match(raw) else "https:" + "/" * 2 + raw).netloc.lower()
    if host in SHORT_HOSTS or host.endswith(".app.goo.gl"):
        raw = resolve_short_link(raw)
    url = unquote_plus(raw)
    feature = FEATURE_ID.search(url)
    pin = PIN.search(url)
    cid_param = CID_PARAM.search(url)
    name_match = re.search(r"/maps/place/([^/@]+)", url)
    name = name_match.group(1).strip() if name_match else None
    if not pin:
        pin = VIEW.search(url) or LL_PARAM.search(url)
    if not pin:
        return None, ("That link has no map position. Open the business in Google Maps on a computer, click its name "
                      "so its panel opens, then copy the full address from the browser bar.")
    if not feature and not cid_param:
        return None, ("That link is for a map position, not a business listing. Click the business itself in Google "
                      "Maps first, then copy the address from the browser bar.")
    feature_id = f"{feature.group(1)}:{feature.group(2)}".lower() if feature else None
    cid = str(int(feature.group(2), 16)) if feature else cid_param.group(1)
    biz = {"name": name or "Business from Google Maps link", "cid": cid, "place_id": None, "feature_id": feature_id,
           "lat": round(float(pin.group(1)), 7), "lng": round(float(pin.group(2)), 7), "address": None,
           "domain": None, "category": None, "rating": None, "reviews": None, "phone": None, "claimed": None,
           "source": "Google Maps link"}
    return biz, None


def business_key(biz):
    ident = biz.get("cid") or biz.get("place_id") or core.slug(biz.get("name"))
    return f"biz-{core.slug(str(ident))}"


def save_business(biz):
    record = {"key": business_key(biz), "module": "lg_business", "label": biz.get("name"),
              "created": datetime.now().isoformat(timespec="seconds"), "cost": 0, "mode": "live", "business": biz}
    if core.is_live():
        core.save_record(record)
    else:
        st.session_state.setdefault("lg_sandbox_businesses", {})[record["key"]] = record


def list_businesses():
    saved = [r for r in core.list_saved(include_internal=True) if r.get("module") == "lg_business"]
    if not core.is_live():
        saved += list((st.session_state.get("lg_sandbox_businesses") or {}).values())
    seen, out = set(), []
    for r in saved:
        if r["key"] not in seen:
            seen.add(r["key"])
            out.append(r["business"])
    return sorted(out, key=lambda b: (b.get("name") or "").lower())


# ---------------------------------------------------------------------------
# Scans
# ---------------------------------------------------------------------------

def tag_for(scan_id, k, row, col):
    return f"{scan_id}|{k}|{row}|{col}"


def start_scan(business, keywords, settings, m, points=None):
    """points: the layout's points to search from (see active_points); the square grid when None."""
    spacing_km = to_km(settings["spacing"], settings["unit"])
    points = default_layout(business, settings) if points is None else points
    if not points:
        raise core.DataForSEOError("Every point is left out. Bring at least one back on the map.")
    scan_id = uuid.uuid4().hex[:12]
    tasks = []
    for k, kw in enumerate(keywords):
        for p in points:
            tasks.append({
                "keyword": kw, "location_coordinate": f"{p['lat']},{p['lng']},{settings['zoom']}z",
                "language_code": m["lang_code"], "depth": DEPTH, "device": settings["device"],
                "search_places": False, "tag": tag_for(scan_id, k, p["row"], p["col"]),
            })
    record = {
        "key": f"grid-{scan_id}", "module": "localgrid", "scan_id": scan_id,
        "label": f"Local grid: {business['name']} for {', '.join(keywords)}",
        "mode": "live" if core.is_live() else "sandbox", "host": host(),
        "created": datetime.now().isoformat(timespec="seconds"), "cost": 0.0, "status": "running",
        "extra": {"business": business, "keywords": keywords, "settings": settings, "points": points,
                  "country": m["country"], "language": m["language"], "spacing_km": spacing_km,
                  "estimate": estimate_points(len(points), len(keywords), settings["queue"])},
        "tasks": {}, "results": {}, "errors": [], "polls": 0,
    }
    if core.is_live():
        # Checked before the first batch, so a scan is never left half-sent for lack of credit.
        core.require_funds(estimate_points(len(points), len(keywords), settings["queue"]))
        for i in range(0, len(tasks), 100):
            chunk = [{**t, "priority": QUEUES[settings["queue"]]["priority"]} for t in tasks[i:i + 100]]
            out = core.call_api_batch(PATH_POST, chunk, host=core.LIVE_HOST)
            record["cost"] += out["cost"]
            for t in out["tasks"]:
                tag = (t.get("data") or {}).get("tag")
                if t.get("status_code") == 20100 and t.get("id") and tag:
                    record["tasks"][t["id"]] = tag
                else:
                    record["errors"].append(f"{(t.get('data') or {}).get('keyword', 'A point')}: {t.get('status_message')}")
        _charge(record["cost"])
        if not record["tasks"]:
            record["status"] = "failed"
        core.save_record(record)
        return record
    # Sandbox: DataForSEO's sandbox answers live requests instantly with sample data, free of charge.
    bar = st.progress(0.0, text="Running the sandbox scan...")
    for n, t in enumerate(tasks):
        try:
            out = core.call_api(PATH_LIVE, [t], host=core.SANDBOX_HOST)
            record["results"][t["tag"]] = parse_point(out["result"], business)
        except core.DataForSEOError as err:
            record["results"][t["tag"]] = {"rank": None, "items": [], "error": str(err)}
        bar.progress((n + 1) / len(tasks), text=f"Sandbox scan: {n + 1} of {len(tasks)} points")
    bar.empty()
    record["status"] = "finished"
    record["finished"] = datetime.now().isoformat(timespec="seconds")
    return record


def total_points(record):
    extra = record.get("extra") or {}
    return len(extra.get("points") or []) * len(extra.get("keywords") or [])


def poll(record, max_fetch=60):
    """Collect finished points. Free: DataForSEO only charges when tasks are created."""
    pending = {tid: tag for tid, tag in (record.get("tasks") or {}).items() if tag not in record["results"]}
    if not pending:
        record["status"] = "finished"
        return record
    record["polls"] = record.get("polls", 0) + 1
    ready = []
    try:
        out = core.call_api_batch(PATH_READY, host=record.get("host") or core.LIVE_HOST, method="GET")
        for t in out["tasks"]:
            for r in t.get("result") or []:
                if r and r.get("id") in pending:
                    ready.append(r["id"])
    except core.DataForSEOError:
        ready = []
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
            record["results"][pending[tid]] = parse_point(task.get("result"), record["extra"]["business"])
        elif code == 40102:
            # Google showed no listings at this point, so the business isn't in the top 20 here.
            record["results"][pending[tid]] = {"rank": None, "items": [], "matched_by": None}
        elif code in PENDING_CODES:
            continue
        else:
            record["results"][pending[tid]] = {"rank": None, "items": [], "error": task.get("status_message")}
    if len(record["results"]) >= len(record["tasks"]):
        record["status"] = "finished"
        record["finished"] = datetime.now().isoformat(timespec="seconds")
    if record.get("mode") == "live":
        core.save_record(record)
    return record


def parse_point(result, business):
    res = result[0] if result and result[0] else {}
    items = [i for i in (res.get("items") or []) if i and i.get("type") == "maps_search"]
    rows = []
    for i in items[:DEPTH]:
        b = business_from_item(i)
        b["rank"] = i.get("rank_group")
        rows.append(b)
    match, how = find_match(rows, business)
    return {"rank": match["rank"] if match else None, "matched_by": how, "items": rows}


def norm_name(text):
    return " ".join("".join(ch for ch in (text or "").lower() if ch.isalnum() or ch == " ").split())


ID_FIELDS = (("cid", "Google listing id"), ("feature_id", "Google listing id"), ("place_id", "place id"))
# Sites many businesses give as their website (a Facebook page, a Linktree, a booking page). Two listings linking
# to one of these don't share a website in any useful sense.
SHARED_HOSTS = ("facebook.com", "fb.com", "instagram.com", "linktr.ee", "linkedin.com", "x.com", "twitter.com",
                "youtube.com", "tiktok.com", "yelp.com", "google.com", "g.page", "nextdoor.com", "yellowpages.com",
                "zocdoc.com", "healthgrades.com", "booksy.com", "vagaro.com", "squareup.com", "calendly.com")


def same_website(row, business):
    """True when a listing links to the business's own website (a shared host like facebook.com doesn't count)."""
    site = core.clean_domain(business.get("domain"))
    if not site or any(core.domain_matches(site, h) for h in SHARED_HOSTS):
        return False
    return bool(row.get("domain")) and core.domain_matches(row["domain"], site)


def find_match(rows, business):
    """The business's own listing among Maps results, and how it was recognised. When its Google listing id is
    known, only that id counts: a dentist's own listing at a practice, or another branch of a chain, often has the
    practice's website and sometimes its name, so neither proves a listing is the practice's. Without an id, the
    website decides (the listing whose name matches too comes first), then the exact name."""
    known = [(field, label) for field, label in ID_FIELDS if business.get(field)]
    for field, label in known:
        for r in rows:
            if r.get(field) and str(r[field]) == str(business[field]):
                return r, label
    if known:
        return None, None
    target = norm_name(business.get("name"))
    site = [r for r in rows if same_website(r, business)]
    named = [r for r in site if target and norm_name(r.get("name")) == target]
    if named or site:
        return (named[0], "website and name") if named else (site[0], "website")
    if target:
        for r in rows:
            if norm_name(r.get("name")) == target:
                return r, "exact name"
    return None, None


# ---------------------------------------------------------------------------
# Metrics (Local Falcon definitions)
# ---------------------------------------------------------------------------

def point_results(record, k):
    extra = record["extra"]
    out = []
    for p in extra["points"]:
        res = record["results"].get(tag_for(record["scan_id"], k, p["row"], p["col"]))
        out.append({**p, "res": res})
    return out


def metrics(record, k):
    pts = point_results(record, k)
    measured = [p for p in pts if p["res"] and not p["res"].get("error")]
    ranks = [p["res"]["rank"] for p in measured]
    found = [r for r in ranks if r]
    n = len(measured)
    return {
        "points": len(pts), "measured": n, "found": len(found),
        "arp": (sum(found) / len(found)) if found else None,
        "atrp": (sum(r or NOT_FOUND for r in ranks) / n) if n else None,
        "solv": (100 * len([r for r in found if r <= 3]) / n) if n else None,
        "top3": len([r for r in found if r <= 3]), "top10": len([r for r in found if r <= 10]),
        "matched_by": sorted({p["res"].get("matched_by") for p in measured if p["res"].get("matched_by")}),
    }


def competitors(record, k):
    pts = [p for p in point_results(record, k) if p["res"] and not p["res"].get("error")]
    n = len(pts)
    biz = record["extra"]["business"]
    agg, mine = {}, set()
    for p in pts:
        match = find_match(p["res"]["items"], biz)[0]
        for item in p["res"]["items"]:
            key = item.get("cid") or item.get("place_id") or norm_name(item.get("name"))
            if item is match:
                mine.add(key)
            a = agg.setdefault(key, {"Business": item.get("name"), "ranks": [], "Rating": item.get("rating"),
                                     "Reviews": item.get("reviews"), "Category": item.get("category"),
                                     "Website": item.get("domain"), "cid": item.get("cid"),
                                     "place_id": item.get("place_id")})
            a["ranks"].append(item.get("rank") or NOT_FOUND)
    rows = []
    for key, a in agg.items():
        found = a.pop("ranks")
        rows.append({**a,
                     "Avg rank": round(sum(found) / len(found), 1),
                     "ATRP": round((sum(found) + NOT_FOUND * (n - len(found))) / n, 1) if n else None,
                     "SoLV %": round(100 * len([r for r in found if r <= 3]) / n) if n else 0,
                     "Points found": len(found),
                     "Yours": key in mine})
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return df.sort_values(["SoLV %", "ATRP"], ascending=[False, True]).reset_index(drop=True)


def history(business, keyword, size):
    """Earlier finished scans of the same business, keyword and grid size, oldest first."""
    out = []
    for r in core.list_saved():
        if r.get("module") != "localgrid" or r.get("status") != "finished":
            continue
        extra = r.get("extra") or {}
        b = extra.get("business") or {}
        if business_key(b) != business_key(business) or (extra.get("settings") or {}).get("size") != size:
            continue
        if keyword not in (extra.get("keywords") or []):
            continue
        k = extra["keywords"].index(keyword)
        out.append({"record": r, "k": k, "when": r.get("finished") or r.get("created"), **metrics(r, k)})
    return sorted(out, key=lambda x: x["when"] or "")
