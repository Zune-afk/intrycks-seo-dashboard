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
from datetime import datetime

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
