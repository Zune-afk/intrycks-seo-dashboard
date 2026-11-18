"""Google Search Console for a client: the daily totals (kept for good, so the history grows past Google's 16
months), and a period's queries, pages, countries and devices, with the period before for comparison.

Getting the numbers right (Google's own rules, docs/GSC_GA4_PLAN.md):
- average position is weighted by impressions: sum(position x impressions) / sum(impressions);
- CTR is clicks / impressions, never an average of CTRs;
- the totals come from the date-only figures: Google leaves rare ("anonymized") queries out of the query rows, so the
  query rows add up to less, and the gap is shown as "not listed";
- page rows are counted per page and the totals per site, so the two are never added together;
- days follow California time, and the newest days may still change (first_incomplete_date).
"""

import statistics
from datetime import date, datetime, timedelta
from urllib.parse import quote, urlsplit

import core
import google_auth as ga

HOST = "www.googleapis.com"
ROWS = 25000            # the most Google returns in one request
HISTORY_DAYS = 486      # about 16 months, all Search Console keeps
REFETCH_DAYS = 4        # the newest days are fetched again, since they may still change
PERMISSIONS = {"siteOwner": "Owner", "siteFullUser": "Full user", "siteRestrictedUser": "Restricted user"}
DOMAIN_PREFIX = "sc-domain:"

# Opportunities: judgement calls, stated on screen with each list
STRIKING = (8, 20)          # positions just off page one, or low on it
STRIKING_IMPRESSIONS = 20   # at least this many impressions in the period
CTR_BANDS = {1: "1", 2: "2", 3: "3", 4: "4 to 5", 5: "4 to 5", 6: "6 to 10", 7: "6 to 10", 8: "6 to 10",
             9: "6 to 10", 10: "6 to 10"}
CTR_SAMPLE = 3              # queries with 50+ impressions needed in a band to know its usual CTR
CTR_SAMPLE_IMPRESSIONS = 50
CTR_IMPRESSIONS = 100       # a query is compared once it has this many impressions
CTR_SHARE = 0.5             # flagged when its CTR is under half the band's usual CTR
FALL_BEFORE = 10            # clicks in the period before, at least
FALL_CLICKS = 5             # a drop of at least this many clicks...
FALL_SHARE = 0.2            # ...and at least this share of them
SPLIT_IMPRESSIONS = 50      # a query is checked for several pages once it has this many impressions
SPLIT_SHARE = 0.1           # a page counts when it takes at least this share of the query's impressions


# ---------------------------------------------------------------------------
# Properties
# ---------------------------------------------------------------------------

def sites(email):
    """The Search Console properties an account can read (unverified ones left out)."""
    data = ga.call(email, HOST, "/webmasters/v3/sites")
    return [{"site": s["siteUrl"], "permission": PERMISSIONS[s["permissionLevel"]], "account": email}
            for s in data.get("siteEntry") or [] if s.get("siteUrl") and s.get("permissionLevel") in PERMISSIONS]


def site_domain(site):
    return site[len(DOMAIN_PREFIX):] if site.startswith(DOMAIN_PREFIX) else core.clean_domain(site)


def label(site):
    if site.startswith(DOMAIN_PREFIX):
        return f"{site[len(DOMAIN_PREFIX):]} (Domain property)"
    return f"{site} (URL prefix)"


def suggest(domain, options):
    """The property for a client's domain: the Domain property first (it covers http, https, www and subdomains),
    then a URL-prefix property for the same site, https and the shortest first."""
    d = core.clean_domain(domain)
    for o in options:
        if o["site"] == DOMAIN_PREFIX + d:
            return o
    prefix = [o for o in options if not o["site"].startswith(DOMAIN_PREFIX) and core.clean_domain(o["site"]) == d]
    prefix.sort(key=lambda o: (not o["site"].startswith("https:"), len(o["site"])))
    return prefix[0] if prefix else None


# ---------------------------------------------------------------------------
# Fetching
# ---------------------------------------------------------------------------

def query(conn, start, end, dimensions=(), row_limit=ROWS, **extra):
    body = {"startDate": str(start), "endDate": str(end), "dimensions": list(dimensions), "type": "web",
            "dataState": "all", "rowLimit": row_limit, **extra}
    data = ga.call(conn["account"], HOST, "/webmasters/v3/sites/" + quote(conn["site"], safe="")
                   + "/searchAnalytics/query", body)
    return data.get("rows") or [], data.get("metadata") or {}


def fetch_daily(conn, kept, today=None):
    """The daily totals: all 16 months the first time, then from a few days before the newest kept day.
    Returns (daily, first incomplete day). daily: {"YYYY-MM-DD": [clicks, impressions, position]}."""
    today = today or date.today()
    oldest = today - timedelta(days=HISTORY_DAYS)
    start = max(date.fromisoformat(max(kept)) - timedelta(days=REFETCH_DAYS), oldest) if kept else oldest
    rows, meta = query(conn, start, today, ["date"])
    daily = {k: v for k, v in (kept or {}).items() if k < str(start)}
    for r in rows:
        daily[r["keys"][0]] = [r["clicks"], r["impressions"], r["position"]]
    return dict(sorted(daily.items())), meta.get("first_incomplete_date")


def period_end(daily, incomplete=None):
    """The last whole day: the day before the first one Google says may still change, or the newest day."""
    if not daily:
        return None
    newest = date.fromisoformat(max(daily))
    if incomplete:
        return min(newest, date.fromisoformat(incomplete) - timedelta(days=1))
    return newest


def periods(end, days):
    """(current, previous): two runs of `days` days, the current one ending on `end`."""
    start = end - timedelta(days=days - 1)
    return (start, end), (start - timedelta(days=days), start - timedelta(days=1))


def compact(rows, keys=1):
    return [r["keys"][:keys] + [r["clicks"], r["impressions"], r["position"]] for r in rows]


def fetch_tables(conn, end, days, branded=True):
    """A period's queries, pages, countries, devices, queries by page and Google's brand split, with the period
    before for the queries, pages and brand split."""
    cur, prev = periods(end, days)
    out = {"end": str(end), "days": days, "made": datetime.now().isoformat(timespec="seconds"),
           "current": [str(cur[0]), str(cur[1])], "previous": [str(prev[0]), str(prev[1])]}
    for name, period, dims, limit in [("queries", cur, ["query"], ROWS), ("queries_before", prev, ["query"], ROWS),
                                      ("pages", cur, ["page"], ROWS), ("pages_before", prev, ["page"], ROWS),
                                      ("countries", cur, ["country"], 250), ("devices", cur, ["device"], 10),
                                      ("query_pages", cur, ["query", "page"], ROWS)]:
        out[name] = compact(query(conn, period[0], period[1], dims, limit)[0], len(dims))
    out["limited"] = [n for n in ("queries", "pages", "query_pages") if len(out[n]) >= ROWS]
    out["branded"] = None
    if branded:
        # Google's own brand label: from 21 February 2026, for larger properties only. Others get no rows, or an
        # error on older API versions; either way the brand terms are used instead.
        try:
            now = compact(query(conn, cur[0], cur[1], ["brandedClassification"], 10)[0])
            before = compact(query(conn, prev[0], prev[1], ["brandedClassification"], 10)[0])
            if now:
                out["branded"] = {"current": {r[0]: r[1:3] for r in now}, "previous": {r[0]: r[1:3] for r in before}}
        except ga.GoogleError as err:
            if err.status != 400:
                raise
    return out


# ---------------------------------------------------------------------------
# The sums
# ---------------------------------------------------------------------------

def totals(daily, start, end):
    """Clicks, impressions, CTR and average position over a run of days, from the daily totals."""
    rows = [v for k, v in (daily or {}).items() if str(start) <= k <= str(end)]
    clicks = sum(r[0] for r in rows)
    shown = sum(r[1] for r in rows)
    return {"clicks": clicks, "impressions": shown, "ctr": clicks / shown if shown else None,
            "position": sum(r[2] * r[1] for r in rows) / shown if shown else None, "days": len(rows)}


def compare(daily, end, days):
    """{"current", "previous", "dates"} for a period ending on `end`."""
    cur, prev = periods(end, days)
    return {"current": totals(daily, *cur), "previous": totals(daily, *prev), "dates": (cur, prev)}


def ctr(clicks, shown):
    return clicks / shown if shown else None


def rows_table(rows, before=None, name="Query"):
    """The rows as table lines: clicks, impressions, CTR and position, with the change from the period before.
    Position change is positive when the position got better (a smaller number)."""
    prev = {r[0]: r for r in before or []}
    out = []
    for key, clicks, shown, pos in rows:
        b = prev.get(key)
        out.append({name: key, "Clicks": clicks, "Clicks change": clicks - (b[1] if b else 0),
                    "Impressions": shown, "CTR": ctr(clicks, shown), "Position": pos,
                    "Position change": (b[3] - pos) if b else None})
    return out


def listed(rows):
    return sum(r[1] for r in rows or []), sum(r[2] for r in rows or [])


def striking(rows):
    """Queries at positions 8 to 20 with at least 20 impressions, the most impressions first."""
    low, high = STRIKING
    found = [r for r in rows if low <= r[3] <= high and r[2] >= STRIKING_IMPRESSIONS]
    return sorted(found, key=lambda r: (-r[2], r[3], r[0]))


def ctr_band(position):
    return CTR_BANDS.get(int(position + 0.5))


def usual_ctr(rows):
    """The site's own usual CTR for each position band: the median CTR of its queries with 50+ impressions there,
    once a band has at least 3 of them."""
    by_band = {}
    for key, clicks, shown, pos in rows:
        band = ctr_band(pos)
        if band and shown >= CTR_SAMPLE_IMPRESSIONS:
            by_band.setdefault(band, []).append(clicks / shown)
    return {band: statistics.median(v) for band, v in by_band.items() if len(v) >= CTR_SAMPLE}


def ctr_gaps(rows):
    """Queries with 100+ impressions whose CTR is under half the site's usual CTR at that position. Each with the
    clicks it would have at the usual CTR, the most missed first."""
    usual = usual_ctr(rows)
    out = []
    for key, clicks, shown, pos in rows:
        band = ctr_band(pos)
        if band in usual and shown >= CTR_IMPRESSIONS and clicks / shown < usual[band] * CTR_SHARE:
            out.append({"Query": key, "Position": pos, "Impressions": shown, "Clicks": clicks,
                        "CTR": clicks / shown, "Usual CTR": usual[band],
                        "Clicks at the usual CTR": int(shown * usual[band] + 0.5)})
    return sorted(out, key=lambda r: (-(r["Clicks at the usual CTR"] - r["Clicks"]), r["Query"]))


def falling(rows, before, name="Query"):
    """Lines with at least 10 clicks before that lost at least 5 clicks and at least a fifth of them, the biggest
    drop first. A line missing from the current period had no clicks in it."""
    now = {r[0]: r for r in rows}
    out = []
    for key, clicks_b, shown_b, pos_b in before or []:
        r = now.get(key)
        clicks = r[1] if r else 0
        drop = clicks_b - clicks
        if clicks_b >= FALL_BEFORE and drop >= FALL_CLICKS and drop >= clicks_b * FALL_SHARE:
            out.append({name: key, "Clicks": clicks, "Clicks before": clicks_b, "Clicks change": clicks - clicks_b,
                        "Position": r[3] if r else None, "Position before": pos_b})
    return sorted(out, key=lambda r: (r["Clicks change"], r[name]))


def split_queries(query_pages):
    """Queries with 50+ impressions where two or more pages each take at least a tenth of the impressions. One
    line per page, the query with the most impressions first."""
    by_query = {}
    for q, page, clicks, shown, pos in query_pages or []:
        by_query.setdefault(q, []).append((page, clicks, shown, pos))
    out = []
    for q, pages in by_query.items():
        total = sum(p[2] for p in pages)
        if total < SPLIT_IMPRESSIONS:
            continue
        real = [p for p in pages if p[2] >= total * SPLIT_SHARE]
        if len(real) < 2:
            continue
        for page, clicks, shown, pos in sorted(real, key=lambda p: -p[2]):
            out.append({"Query": q, "Query impressions": total, "Page": page, "Share": shown / total,
                        "Clicks": clicks, "Position": pos})
    return sorted(out, key=lambda r: (-r["Query impressions"], r["Query"], -r["Share"]))


def brand_split(total, rows, terms, google=None):
    """Clicks and impressions from brand searches, other searches, and searches Google doesn't list. total: the
    period's totals. google: Google's own brand label ({"BRANDED": [clicks, impressions], ...}), used when there."""
    if google:
        brand, other, source = google.get("BRANDED") or [0, 0], google.get("NON_BRANDED") or [0, 0], "google"
    else:
        import site_audit as sa  # here: it imports the screens
        brand, other = [0, 0], [0, 0]
        for key, clicks, shown, pos in rows or []:
            side = brand if terms and sa.is_branded(key, terms) else other
            side[0] += clicks
            side[1] += shown
        source = "terms"
    rest = [max(total["clicks"] - brand[0] - other[0], 0), max(total["impressions"] - brand[1] - other[1], 0)]
    return {"source": source, "Brand": brand, "Non-brand": other, "Not listed": rest}


def path_of(url):
    """A page's path without its query and with no trailing slash (the home page is "/"), for joining with GA4."""
    path = urlsplit(url).path or "/"
    return path if path == "/" else path.rstrip("/")


def country_name(code):
    return (code or "").upper()


def device_name(code):
    return (code or "").capitalize()
