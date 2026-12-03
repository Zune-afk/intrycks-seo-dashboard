"""Prospecting for the sales team: businesses with their own website, from a Google Maps search (a category and a
place) or a CSV of domains. Later steps add each site's traffic, a lead estimate, the decision maker and an email
draft.

Step 1, finding the businesses:
- one Live Google Maps search ($0.002, up to 100 businesses for the same price), saved for 30 days;
- businesses without a website, and listings whose website is a directory or social profile (Yelp, Facebook...),
  are left out, and a chain's branches on the same domain count once;
- a CSV of domains is read on this computer, free.
"""

import csv
import functools
import io
import json
from datetime import datetime, timedelta

import core

PATH_MAPS = "/v3/serp/google/maps/live/advanced"
MAPS_PRICE = 0.002          # one Live Google Maps search, up to 100 results
DEPTHS = [20, 50, 100]      # businesses asked for; the price is the same up to 100
KEEP_DAYS = 30              # a saved search is reused this long, then asked for again
MAX_DOMAINS = 1000          # domains one CSV can bring in (one bulk traffic request)
MODULE = "prospects"

# Websites that are listings on someone else's site, not the business's own: directories, review and booking
# sites, social profiles and link pages. Subdomains count too (m.facebook.com).
DIRECTORIES = {
    "yelp.com", "facebook.com", "instagram.com", "linkedin.com", "twitter.com", "x.com", "tiktok.com",
    "youtube.com", "pinterest.com", "yellowpages.com", "yellowpages.ca", "yell.com", "bbb.org", "angi.com",
    "angieslist.com", "homeadvisor.com", "thumbtack.com", "houzz.com", "nextdoor.com", "tripadvisor.com",
    "foursquare.com", "mapquest.com", "groupon.com", "opentable.com", "zocdoc.com", "healthgrades.com",
    "vitals.com", "doctor.com", "webmd.com", "avvo.com", "justia.com", "findlaw.com", "lawyers.com",
    "superpages.com", "manta.com", "chamberofcommerce.com", "alignable.com", "linktr.ee", "linkin.bio",
    "google.com", "goo.gl", "g.page", "booksy.com", "vagaro.com", "fresha.com", "styleseat.com",
    "squareup.com", "doordash.com", "ubereats.com", "grubhub.com", "toasttab.com", "realtor.com", "zillow.com",
    "trulia.com", "apartments.com", "indeed.com", "glassdoor.com", "wikipedia.org",
}


def is_directory(domain):
    return any(core.domain_matches(domain, d) for d in DIRECTORIES)


def search_payload(category, place, m, depth=100):
    """The Google Maps search for a category in a place, like "dentist Austin, Texas", in the chosen country."""
    keyword = " ".join(f"{(category or '').strip()} {(place or '').strip()}".split())
    return [{"keyword": keyword, "location_code": m["loc_code"], "language_code": m["lang_code"], "depth": depth}]


def runner():
    """core.run_query that fetches again once a saved search is over 30 days old."""
    return functools.partial(core.run_query, max_age_days=KEEP_DAYS)


def empty_skips():
    return {"directory": 0, "no website": 0, "duplicate": 0, "not a domain": 0}


def businesses(record):
    """(rows, skipped) from a Maps search record. rows: one per own website, in Google's order, with how many
    branches share it. skipped: how many listings were left out, and why."""
    result = core.first_result(record) or {}
    items = [i for i in (result.get("items") or []) if i and i.get("type") == "maps_search"]
    rows, by_domain, skipped = [], {}, empty_skips()
    for item in items:
        domain = core.clean_domain(item.get("domain") or item.get("url") or "")
        if not domain:
            skipped["no website"] += 1
            continue
        if is_directory(domain):
            skipped["directory"] += 1
            continue
        if domain in by_domain:
            by_domain[domain]["Branches"] += 1
            skipped["duplicate"] += 1
            continue
        rating = item.get("rating") or {}
        row = {"Name": item.get("title") or "", "Domain": domain, "Phone": item.get("phone") or "",
               "Address": item.get("address") or "", "Category": item.get("category") or "",
               "Rating": rating.get("value"), "Reviews": rating.get("votes_count"), "Branches": 1}
        by_domain[domain] = row
        rows.append(row)
    return rows, skipped


DOMAIN_HEADERS = ("domain", "website", "web site", "url", "site", "homepage")
NAME_HEADERS = ("name", "business", "business name", "company", "company name")
PHONE_HEADERS = ("phone", "phone number", "telephone", "tel")


def column(header, wanted):
    for i, h in enumerate(header):
        if h.strip().lower() in wanted:
            return i
    return None


def read_csv(raw):
    """(rows, skipped) from a CSV of domains. The domain column is the one headed domain, website or url (or the
    first column when there's no such heading); name and phone columns are kept when there are any."""
    text = raw.decode("utf-8-sig", errors="replace") if isinstance(raw, bytes) else raw
    lines = [r for r in csv.reader(io.StringIO(text)) if any(c.strip() for c in r)]
    if not lines:
        return [], empty_skips()
    header = [c.strip() for c in lines[0]]
    at = column(header, DOMAIN_HEADERS)
    body = lines[1:] if at is not None or column(header, NAME_HEADERS) is not None else lines
    at = at or 0
    name_at, phone_at = column(header, NAME_HEADERS), column(header, PHONE_HEADERS)
    rows, seen, skipped = [], set(), empty_skips()
    for line in body:
        cell = lambda i: line[i].strip() if i is not None and i < len(line) else ""  # noqa: E731
        domain = core.clean_domain(cell(at))
        if not core.valid_domain(domain):
            skipped["not a domain"] += 1
            continue
        if is_directory(domain):
            skipped["directory"] += 1
            continue
        if domain in seen:
            skipped["duplicate"] += 1
            continue
        seen.add(domain)
        rows.append({"Name": cell(name_at), "Domain": domain, "Phone": cell(phone_at), "Address": "",
                     "Category": "", "Rating": None, "Reviews": None, "Branches": 1})
    return rows, skipped  # the page keeps the first MAX_DOMAINS


def skipped_text(skipped, extra=0):
    parts = [f"{n} {why}" for why, n in [("directory or social listings (Yelp, Facebook and the like)",
                                          skipped["directory"]),
                                         ("with no website", skipped["no website"]),
                                         ("more branches of a business already listed", skipped["duplicate"]),
                                         ("lines that aren't domains", skipped["not a domain"])] if n]
    if extra:
        parts.append(f"{extra} past the first {MAX_DOMAINS}")
    return ("Left out: " + "; ".join(parts) + ".") if parts else "Nothing was left out."


def prospect_list(rows, skipped, source, label, record=None):
    """The list the page works on: kept in the session, and in the search's saved record."""
    return {"source": source, "label": label, "rows": rows, "skipped": skipped,
            "record": (record or {}).get("key"), "made": datetime.now().isoformat(timespec="seconds")}


def render_saved(record, ctx, how=None):
    """A saved prospect search, in Saved reports."""
    import pandas as pd
    import streamlit as st
    import ui
    rows, skipped = businesses(record)
    st.caption(f"{len(rows)} businesses with their own website. " + skipped_text(skipped))
    if rows:
        df = pd.DataFrame(rows)
        st.dataframe(df, key=f"{ctx}-{record['key']}-prospects", hide_index=True, width="stretch",
                     height=ui.table_height(len(df), 520))
        ui.download(df, record, ctx, record.get("label") or "prospects")


# ---------------------------------------------------------------------------
# Step 2: each site's monthly organic traffic, and the leads it might bring
# ---------------------------------------------------------------------------

PATH_TRAFFIC = "/v3/dataforseo_labs/google/bulk_traffic_estimation/live"
TEST_SIZE = 5               # the first check covers this many domains, before the rest
LEAD_RATE = 2.5             # percent of monthly visits that become a lead (editable on the page)
LOW_SHARE = 0.6             # the lead range runs from 60% to 100% of traffic x rate
MIN_TRAFFIC = 1000          # the table's default minimum monthly traffic
TRAFFIC_FILE = core.DATA_DIR / "prospect_traffic.json"  # traffic by country and domain, kept 30 days (not in Git)


def traffic_estimate(count):
    """What checking this many domains costs: one bulk request (DataForSEO Labs: per request plus per domain)."""
    return core.labs_estimate(count) if count else 0.0


def load_traffic():
    try:
        data = json.loads(TRAFFIC_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def traffic_key(domain, loc_code):
    return f"{loc_code}|{core.clean_domain(domain)}"


def known_traffic(domains, loc_code, kept=None, now=None):
    """{domain: {"traffic", "keywords", "checked"}} for domains checked in this country in the last 30 days.
    traffic None: DataForSEO has no data for the site."""
    kept = load_traffic() if kept is None else kept
    now = now or datetime.now()
    out = {}
    for d in domains:
        entry = kept.get(traffic_key(d, loc_code))
        if entry and now - datetime.fromisoformat(entry["checked"]) < timedelta(days=KEEP_DAYS):
            out[d] = entry
    return out


def traffic_payload(domains, m):
    return [{"targets": list(domains), "location_code": m["loc_code"], "language_code": m["lang_code"]}]


def traffic_from(result, domains, now=None):
    """{domain: {"traffic", "keywords", "checked"}} from a bulk reply; a domain DataForSEO didn't return gets
    traffic None (no data), so it isn't asked for again within 30 days."""
    stamp = (now or datetime.now()).isoformat(timespec="seconds")
    items = ((result or [{}])[0] or {}).get("items") or []
    got = {core.clean_domain(i.get("target")): i for i in items if i and i.get("target")}
    out = {}
    for d in domains:
        organic = ((got.get(d) or {}).get("metrics") or {}).get("organic") or {}
        etv = organic.get("etv")
        out[d] = {"traffic": int(float(etv) + 0.5) if etv is not None else None,
                  "keywords": organic.get("count"), "checked": stamp}
    return out


def check_traffic(domains, m):
    """Ask DataForSEO for these domains' traffic (one bulk request) and keep it. Live only: the caller has shown
    the cost and had it approved. Returns (found, cost)."""
    estimate = traffic_estimate(len(domains))
    core.require_funds(estimate)
    out = core.call_api(PATH_TRAFFIC, traffic_payload(domains, m), host=core.LIVE_HOST)
    found = traffic_from(out["result"], domains)
    kept = load_traffic()
    kept.update({traffic_key(d, m["loc_code"]): v for d, v in found.items()})
    TRAFFIC_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = TRAFFIC_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(kept), encoding="utf-8")
    temp.replace(TRAFFIC_FILE)
    return found, out["cost"]


def sample_traffic(domains, m):
    """Sandbox: DataForSEO's free sample reply, kept for this visit only."""
    out = core.call_api(PATH_TRAFFIC, traffic_payload(domains, m), host=core.SANDBOX_HOST)
    return traffic_from(out["result"], domains)


def whole(value):
    return int(value + 0.5)


def leads(traffic, rate=LEAD_RATE):
    """(low, high) leads a month: traffic x rate%, and 60% of that. 1,000 visits at 2.5%: 15 to 25."""
    if traffic is None:
        return None, None
    high = traffic * rate / 100
    return whole(high * LOW_SHARE), whole(high)


def lead_text(low, high):
    if low is None:
        return ""
    return f"{low:,}" if low == high else f"{low:,} to {high:,}"


def table(rows, traffic, rate=LEAD_RATE, minimum=MIN_TRAFFIC):
    """(lines, unchecked, no_data): the prospects with traffic of at least `minimum`, highest first, with their
    lead range; how many aren't checked yet; how many DataForSEO has no data for."""
    lines, unchecked, no_data = [], 0, 0
    for r in rows:
        t = traffic.get(r["Domain"])
        if t is None:
            unchecked += 1
            continue
        if t["traffic"] is None:
            no_data += 1
            continue
        if t["traffic"] < minimum:
            continue
        low, high = leads(t["traffic"], rate)
        lines.append({"Name": r["Name"], "Domain": r["Domain"], "Phone": r["Phone"],
                      "Monthly traffic": t["traffic"], "Leads a month": lead_text(low, high),
                      "Leads low": low, "Leads high": high})
    lines.sort(key=lambda x: (-x["Monthly traffic"], x["Domain"]))
    return lines, unchecked, no_data
