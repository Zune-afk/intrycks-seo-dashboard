"""Google Analytics 4 for a client: organic search traffic (GA4's "Organic Search" channel: Google, Bing and the
other search engines), the channel split, organic landing pages and Google organic landing pages for the same days
as Search Console, so the two can sit in one table.

Getting the numbers right:
- dates follow the property's own time zone, and the period ends yesterday (today isn't complete);
- users can't be added up day by day, so period users come from a period report, not from the daily totals;
- engagement rate is engaged sessions / sessions, worked out again whenever rows are combined;
- key events (GA4's name for conversions since 2024) count only from the day an event was marked as one;
- GA4 may group rare rows into "(other)" or hold back small numbers (thresholding); both are flagged.
"""

from datetime import date, datetime, timedelta

import core
import google_auth as ga

HOST = "analyticsdata.googleapis.com"
ADMIN = "analyticsadmin.googleapis.com"
ORGANIC = "Organic Search"
HISTORY_DAYS = 486
REFETCH_DAYS = 4
PAGES = 1000  # landing pages kept per period
DAILY_METRICS = ["sessions", "engagedSessions", "keyEvents", "totalRevenue"]
CHANNEL_METRICS = ["sessions", "totalUsers", "engagedSessions", "keyEvents", "totalRevenue"]
PAGE_METRICS = ["sessions", "engagedSessions", "keyEvents", "totalRevenue"]


def text_filter(field, value):
    return {"filter": {"fieldName": field, "stringFilter": {"matchType": "EXACT", "value": value}}}


ORGANIC_ONLY = text_filter("sessionDefaultChannelGroup", ORGANIC)
GOOGLE_ORGANIC = {"andGroup": {"expressions": [ORGANIC_ONLY, text_filter("sessionSource", "google")]}}


# ---------------------------------------------------------------------------
# Properties
# ---------------------------------------------------------------------------

def properties(email):
    """Every GA4 property an account can read: {"property": "properties/123", "name", "account_name", "account"}."""
    out, token = [], None
    while True:
        params = {"pageSize": 200, **({"pageToken": token} if token else {})}
        data = ga.call(email, ADMIN, "/v1beta/accountSummaries", params=params)
        for acc in data.get("accountSummaries") or []:
            for p in acc.get("propertySummaries") or []:
                out.append({"property": p["property"], "name": p.get("displayName") or p["property"],
                            "account_name": acc.get("displayName") or "", "account": email})
        token = data.get("nextPageToken")
        if not token:
            return out


def squash(text):
    return "".join(ch for ch in (text or "").lower() if ch.isalnum())


def suggest(client, options):
    """The property whose name holds the client's domain name or the client's name; failing that, the first
    property in an account named that way (an account can hold old sites too, so its own name counts less)."""
    stem = squash(core.clean_domain(client.get("domain")).split(".")[0])
    name = squash(client.get("name"))

    def matches(text):
        hay = squash(text)
        return (len(stem) >= 3 and stem in hay) or (len(name) >= 3 and name in hay)

    return (next((o for o in options if matches(o["name"])), None)
            or next((o for o in options if matches(o["account_name"])), None))


def label(option):
    return f"{option['name']} ({option['account_name']})" if option.get("account_name") else option["name"]


# ---------------------------------------------------------------------------
# Fetching
# ---------------------------------------------------------------------------

def number(value):
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return int(x) if x.is_integer() else x


def parse(report):
    dims = [h["name"] for h in report.get("dimensionHeaders") or []]
    metrics = [h["name"] for h in report.get("metricHeaders") or []]
    rows = []
    for r in report.get("rows") or []:
        row = {d: v.get("value") for d, v in zip(dims, r.get("dimensionValues") or [])}
        row.update({m: number(v.get("value")) for m, v in zip(metrics, r.get("metricValues") or [])})
        rows.append(row)
    meta = report.get("metadata") or {}
    return {"rows": rows, "thresholded": bool(meta.get("subjectToThresholding")),
            "other": bool(meta.get("dataLossFromOtherRow")), "time_zone": meta.get("timeZone"),
            "currency": meta.get("currencyCode")}


def batch(conn, reports):
    data = ga.call(conn["account"], HOST, f"/v1beta/{conn['property']}:batchRunReports", {"requests": reports})
    return [parse(r) for r in data.get("reports") or []]


def report(dims, metrics, ranges, dim_filter=None, limit=None, order=None):
    body = {"dateRanges": ranges, "dimensions": [{"name": d} for d in dims],
            "metrics": [{"name": m} for m in metrics]}
    if dim_filter:
        body["dimensionFilter"] = dim_filter
    if limit:
        body["limit"] = str(limit)
    if order:
        body["orderBys"] = [{"metric": {"metricName": order}, "desc": True}]
    return body


def fetch_daily(conn, kept, today=None):
    """Sessions, engaged sessions, key events and revenue by day: organic ("o") and all channels ("a"). All 16
    months the first time, then from a few days before the newest kept day. Ends yesterday."""
    today = today or date.today()
    oldest = today - timedelta(days=HISTORY_DAYS)
    start = max(date.fromisoformat(max(kept)) - timedelta(days=REFETCH_DAYS), oldest) if kept else oldest
    got = batch(conn, [report(["date", "sessionDefaultChannelGroup"], DAILY_METRICS,
                              [{"startDate": str(start), "endDate": "yesterday"}], limit=250000)])[0]
    daily = {k: v for k, v in (kept or {}).items() if k < str(start)}
    fresh = {}
    for r in got["rows"]:
        day = f"{r['date'][:4]}-{r['date'][4:6]}-{r['date'][6:]}"
        values = [r.get(m) or 0 for m in DAILY_METRICS]
        entry = fresh.setdefault(day, {"o": [0, 0, 0, 0], "a": [0, 0, 0, 0]})
        entry["a"] = [x + y for x, y in zip(entry["a"], values)]
        if r.get("sessionDefaultChannelGroup") == ORGANIC:
            entry["o"] = [x + y for x, y in zip(entry["o"], values)]
    daily.update(fresh)
    return dict(sorted(daily.items())), {"time_zone": got["time_zone"], "currency": got["currency"]}


def ranges(days):
    """The period (ending yesterday, in the property's time zone) and the one before it."""
    return [{"startDate": f"{days}daysAgo", "endDate": "yesterday", "name": "current"},
            {"startDate": f"{2 * days}daysAgo", "endDate": f"{days + 1}daysAgo", "name": "previous"}]


def fetch_tables(conn, days, gsc_dates=None):
    """A period's channels, organic landing pages, devices and countries (one batched request), and Google organic
    landing pages for Search Console's dates when given."""
    both, now = ranges(days), ranges(days)[:1]
    reports = [report(["sessionDefaultChannelGroup"], CHANNEL_METRICS, both),
               report(["landingPage"], PAGE_METRICS, both, ORGANIC_ONLY, PAGES * 2, "sessions"),
               report(["deviceCategory"], ["sessions", "engagedSessions", "keyEvents"], now, ORGANIC_ONLY),
               report(["country"], ["sessions", "engagedSessions", "keyEvents"], now, ORGANIC_ONLY, 50, "sessions")]
    if gsc_dates:
        reports.append(report(["landingPage"], ["sessions", "engagedSessions", "keyEvents"],
                              [{"startDate": gsc_dates[0], "endDate": gsc_dates[1]}], GOOGLE_ORGANIC, PAGES,
                              "sessions"))
    got = batch(conn, reports)
    out = {"days": days, "made": datetime.now().isoformat(timespec="seconds"),
           "channels": got[0]["rows"], "pages": got[1]["rows"], "devices": got[2]["rows"], "countries": got[3]["rows"],
           "google_pages": got[4]["rows"] if gsc_dates else None, "gsc_dates": list(gsc_dates) if gsc_dates else None,
           "thresholded": any(g["thresholded"] for g in got), "other": any(g["other"] for g in got),
           "time_zone": got[0]["time_zone"], "currency": got[0]["currency"]}
    return out


# ---------------------------------------------------------------------------
# The sums
# ---------------------------------------------------------------------------

def rate(part, whole):
    return part / whole if whole else None


def daily_totals(daily, start, end, which="o"):
    """Sessions, engaged sessions, key events and revenue over a run of days. which: "o" organic, "a" all."""
    rows = [v[which] for k, v in (daily or {}).items() if str(start) <= k <= str(end)]
    s, e, k, r = (sum(x[i] for x in rows) for i in range(4))
    return {"sessions": s, "engaged": e, "key_events": k, "revenue": r, "engagement": rate(e, s), "days": len(rows)}


def daily_periods(daily, days):
    """The period ending on the newest kept day, and the one before."""
    if not daily:
        return None
    end = date.fromisoformat(max(daily))
    start = end - timedelta(days=days - 1)
    return (start, end), (start - timedelta(days=days), start - timedelta(days=1))


def range_of(row):
    return row.get("dateRange") or "current"


def channel(tables, name, which="current"):
    rows = [r for r in tables.get("channels") or [] if r.get("sessionDefaultChannelGroup") == name
            and range_of(r) == which]
    return rows[0] if rows else {}


def headline(tables):
    """Organic search for the period and the one before: sessions, users, engagement rate, key events, revenue,
    and organic's share of all sessions."""
    out = {}
    for which in ("current", "previous"):
        o = channel(tables, ORGANIC, which)
        everything = sum(r.get("sessions") or 0 for r in tables.get("channels") or [] if range_of(r) == which)
        out[which] = {"sessions": o.get("sessions") or 0, "users": o.get("totalUsers") or 0,
                      "engagement": rate(o.get("engagedSessions") or 0, o.get("sessions") or 0),
                      "key_events": o.get("keyEvents") or 0, "revenue": o.get("totalRevenue") or 0,
                      "share": rate(o.get("sessions") or 0, everything), "all": everything}
    return out


def channel_rows(tables):
    rows = [r for r in tables.get("channels") or [] if range_of(r) == "current"]
    return sorted(({"Channel": r.get("sessionDefaultChannelGroup"), "Sessions": r.get("sessions") or 0}
                   for r in rows), key=lambda r: (-r["Sessions"], r["Channel"]))


def page_rows(tables):
    """Organic landing pages: sessions with their change, engagement rate, key events and revenue."""
    before = {r.get("landingPage"): r for r in tables.get("pages") or [] if range_of(r) == "previous"}
    out = []
    for r in [r for r in tables.get("pages") or [] if range_of(r) == "current"]:
        b = before.get(r.get("landingPage")) or {}
        out.append({"Landing page": r.get("landingPage"), "Sessions": r.get("sessions") or 0,
                    "Sessions change": (r.get("sessions") or 0) - (b.get("sessions") or 0),
                    "Engagement rate": rate(r.get("engagedSessions") or 0, r.get("sessions") or 0),
                    "Key events": r.get("keyEvents") or 0, "Revenue": r.get("totalRevenue") or 0})
    return sorted(out, key=lambda r: (-r["Sessions"], r["Landing page"] or ""))


def split_rows(rows, field):
    return sorted(({field.capitalize() if field != "deviceCategory" else "Device": r.get(field),
                    "Sessions": r.get("sessions") or 0, "Engagement rate": rate(r.get("engagedSessions") or 0,
                                                                                r.get("sessions") or 0),
                    "Key events": r.get("keyEvents") or 0} for r in rows or []),
                  key=lambda r: -r["Sessions"])


def joined_pages(gsc_pages, google_pages, domain):
    """Search Console's pages beside GA4's Google organic landing pages, joined on the page's path (only pages on
    the client's own site). Lines with neither clicks nor sessions are left out."""
    import gsc  # here: gsc and ga4 stay independent otherwise
    d = core.clean_domain(domain)
    by_path = {}
    for page, clicks, shown, pos in gsc_pages or []:
        if core.clean_domain(page) != d:
            continue
        line = by_path.setdefault(gsc.path_of(page), {"Page": page, "Clicks": 0, "Impressions": 0, "_pos": 0.0,
                                                      "Sessions": 0, "_engaged": 0, "Key events": 0})
        line["Clicks"] += clicks
        line["Impressions"] += shown
        line["_pos"] += pos * shown
    for r in google_pages or []:
        path = r.get("landingPage") or ""
        if not path.startswith("/"):  # "(not set)" and other non-pages
            continue
        line = by_path.setdefault(gsc.path_of(path), {"Page": core.url_for(d, path), "Clicks": 0, "Impressions": 0,
                                                      "_pos": 0.0, "Sessions": 0, "_engaged": 0, "Key events": 0})
        line["Sessions"] += r.get("sessions") or 0
        line["_engaged"] += r.get("engagedSessions") or 0
        line["Key events"] += r.get("keyEvents") or 0
    out = []
    for line in by_path.values():
        if not (line["Clicks"] or line["Sessions"]):
            continue
        out.append({"Page": line["Page"], "Clicks": line["Clicks"], "Impressions": line["Impressions"],
                    "Position": line["_pos"] / line["Impressions"] if line["Impressions"] else None,
                    "Sessions": line["Sessions"], "Engagement rate": rate(line["_engaged"], line["Sessions"]),
                    "Key events": line["Key events"]})
    return sorted(out, key=lambda r: (-r["Clicks"], -r["Sessions"], r["Page"]))
