"""Each client's Search Console and GA4 data, kept in google_data/<client id>.json in the data folder (not in Git;
copied into the client's demo). A client's connection lives on its project as
{"gsc": {"site", "account"}, "ga4": {"property", "name", "account"}}.

Refreshing is free (Google doesn't charge for these APIs) and happens when a client is opened and its data is from
an earlier day, when Refresh is pressed, when properties are saved on the Google connections page, and in the daily
update. Never in a client demo. Google is read as the robot account (google_auth.py).
"""

import json
from datetime import date, datetime

import core
import ga4
import google_auth as ga
import gsc

DIR = core.DATA_DIR / "google_data"


def path(pid):
    return DIR / f"{pid}.json"


def load(pid):
    try:
        data = json.loads(path(pid).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(pid, data):
    DIR.mkdir(parents=True, exist_ok=True)
    temp = path(pid).with_suffix(".tmp")
    temp.write_text(json.dumps(data), encoding="utf-8")
    temp.replace(path(pid))


def connection(client):
    return client.get("google") or {}


def connected(client):
    c = connection(client)
    return bool(c.get("gsc") or c.get("ga4"))


def same(kept, conn, key):
    return bool(kept) and kept.get(key) == conn.get(key) and kept.get("account") == conn.get("account")


def gsc_due(kept, days, today):
    if kept.get("fetched_on") != str(today):
        return True
    end = gsc.period_end(kept.get("daily"), kept.get("incomplete"))
    table = (kept.get("tables") or {}).get(str(days))
    return bool(end) and (not table or table.get("end") != str(end))


def ga4_due(kept, days, today, gsc_dates):
    if kept.get("fetched_on") != str(today):
        return True
    table = (kept.get("tables") or {}).get(str(days))
    return not table or table.get("made", "")[:10] != str(today) or table.get("gsc_dates") != gsc_dates


def gsc_dates(data, days):
    """Search Console's current period for these days, as two ISO dates, or None."""
    kept = data.get("gsc") or {}
    end = gsc.period_end(kept.get("daily"), kept.get("incomplete"))
    if not end:
        return None
    cur, _ = gsc.periods(end, days)
    return [str(cur[0]), str(cur[1])]


def due(client, days, today=None):
    """True when opening this client should fetch something from Google."""
    if core.PRESENTER or not connected(client):
        return False
    today = today or date.today()
    conn, data = connection(client), load(client["id"])
    if conn.get("gsc"):
        kept = data.get("gsc") or {}
        if not same(kept, conn["gsc"], "site") or (not kept.get("error") and gsc_due(kept, days, today)):
            return True
    if conn.get("ga4"):
        kept = data.get("ga4") or {}
        if not same(kept, conn["ga4"], "property") or (
                not kept.get("error") and ga4_due(kept, days, today, gsc_dates(data, days))):
            return True
    return False


def refresh(client, days, force=False, today=None):
    """Fetch what's missing or out of date. Returns the problems, in plain words (also kept with the data)."""
    if core.PRESENTER or not connected(client):
        return []
    today = today or date.today()
    conn, data, problems = connection(client), load(client["id"]), []
    stamp = datetime.now().isoformat(timespec="seconds")

    if conn.get("gsc"):
        c = conn["gsc"]
        kept = data.get("gsc") if same(data.get("gsc"), c, "site") else {"site": c["site"], "account": c["account"]}
        try:
            if force or kept.get("fetched_on") != str(today):
                kept["daily"], kept["incomplete"] = gsc.fetch_daily(c, kept.get("daily"), today)
                kept["fetched_on"], kept["updated"] = str(today), stamp
            end = gsc.period_end(kept.get("daily"), kept.get("incomplete"))
            table = (kept.get("tables") or {}).get(str(days))
            if end and (force or not table or table.get("end") != str(end)):
                tables = {k: v for k, v in (kept.get("tables") or {}).items() if v.get("end") == str(end)}
                tables[str(days)] = gsc.fetch_tables(c, end, days)
                kept["tables"], kept["updated"] = tables, stamp
            kept.pop("error", None)
        except ga.GoogleError as err:
            kept["error"] = str(err)
            problems.append(f"Search Console: {err}")
        data["gsc"] = kept
    else:
        data.pop("gsc", None)

    if conn.get("ga4"):
        c = conn["ga4"]
        kept = data.get("ga4") if same(data.get("ga4"), c, "property") else {"property": c["property"],
                                                                               "account": c["account"]}
        kept["name"] = c.get("name") or kept.get("name")
        dates = gsc_dates(data, days)
        try:
            if force or kept.get("fetched_on") != str(today):
                kept["daily"], about = ga4.fetch_daily(c, kept.get("daily"), today)
                kept.update(about)
                kept["fetched_on"], kept["updated"] = str(today), stamp
            table = (kept.get("tables") or {}).get(str(days))
            if force or not table or table.get("made", "")[:10] != str(today) or table.get("gsc_dates") != dates:
                tables = {k: v for k, v in (kept.get("tables") or {}).items() if v.get("made", "")[:10] == str(today)}
                tables[str(days)] = ga4.fetch_tables(c, days, dates)
                kept["tables"], kept["updated"] = tables, stamp
            kept.pop("error", None)
        except ga.GoogleError as err:
            kept["error"] = str(err)
            problems.append(f"GA4: {err}")
        data["ga4"] = kept
    else:
        data.pop("ga4", None)

    save(client["id"], data)
    return problems


def forget(pid):
    path(pid).unlink(missing_ok=True)


def card_numbers(client, days):
    """The card's Google numbers for the period, from the kept daily totals (nothing is fetched): Search Console
    clicks, impressions and position, GA4 organic sessions and key events, each with the change and a daily series.
    None when the client isn't connected or nothing is kept yet."""
    if not connected(client):
        return None
    data = load(client["id"])
    out = {}
    g = data.get("gsc") or {}
    end = gsc.period_end(g.get("daily"), g.get("incomplete"))
    if end and connection(client).get("gsc"):
        both = gsc.compare(g["daily"], end, days)
        (start, stop), _ = both["dates"]
        series = [v for k, v in g["daily"].items() if str(start) <= k <= str(stop)]
        out["gsc"] = {**both, "clicks_series": [v[0] for v in series], "shown_series": [v[1] for v in series],
                      "position_series": [v[2] for v in series]}
    a = data.get("ga4") or {}
    spans = ga4.daily_periods(a.get("daily"), days)
    if spans and connection(client).get("ga4"):
        cur, prev = spans
        series = [v["o"] for k, v in a["daily"].items() if str(cur[0]) <= k <= str(cur[1])]
        out["ga4"] = {"current": ga4.daily_totals(a["daily"], *cur), "previous": ga4.daily_totals(a["daily"], *prev),
                      "dates": spans, "sessions_series": [v[0] for v in series]}
    return out or None
