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
import html
import io
import json
import re
import time
from datetime import datetime, timedelta

import requests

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


# ---------------------------------------------------------------------------
# Step 3: the decision maker's name and email, from the site's own pages (free), or Hunter.io (optional)
# ---------------------------------------------------------------------------

CONTACTS_FILE = core.DATA_DIR / "prospect_contacts.json"  # what was found, by domain, kept 30 days (not in Git)
# Pages read, in this order: contact pages first (where most sites put their email), then about and team pages.
# "dentist" isn't a page word: it matched service pages like cosmetic-dentistry.
CONTACT_WORDS = ("contact", "get-in-touch", "reach-us", "find-us", "location")
PAGE_WORDS = ("about", "team", "staff", "meet", "leadership", "who-we-are", "our-story", "people", "doctor",
              "attorney", "founder", "owner", "company")
LEGAL_WORDS = ("privacy", "terms", "accessibility", "legal", "disclaimer")  # read only when nothing else had an email
GUESSES = ("/contact", "/contact-us")  # tried when the home page links to no contact page
MAX_PAGES = 5               # the home page and up to 4 contact, about or team pages
MAX_EXTRA = 2               # then, with no email yet, up to 2 more (a guessed contact page, the privacy page)
FINDER = 2                  # the finder's version: contacts saved by an older one are looked for again
PAGE_PAUSE = 0.3            # seconds between pages of one site
TEST_CONTACTS = 5
# Roles that can say yes to a purchase, the most senior first
ROLES = ["Owner", "Co-Owner", "Founder", "Co-Founder", "CEO", "President", "Managing Director", "Managing Partner",
         "Principal", "Partner", "Director", "General Manager", "Practice Manager", "Office Manager", "Manager",
         "DDS", "DMD"]
GENERIC = {"info", "contact", "contactus", "hello", "hi", "office", "admin", "support", "sales", "enquiries",
           "enquiry", "inquiries", "inquiry", "team", "reception", "frontdesk", "front.desk", "appointments",
           "appointment", "booking", "bookings", "mail", "email", "help", "service", "services", "customerservice",
           "marketing", "noreply", "no-reply", "donotreply", "billing", "accounts", "careers", "jobs", "hr",
           "general", "post", "webmaster", "privacy", "legal", "press", "media", "news"}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,24}")
NOT_EMAILS = ("example.", "sentry", "wixpress", "@2x", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg",
              "yourdomain", "domain.com", "email.com", "yoursite", "godaddy", "your@", "you@", "name@", "user@",
              "test@", "johndoe@", "john.doe@", "jane.doe@")
# An email written to dodge spam robots: "info (at) site (dot) com", "info [at] site [dot] com"
AT = r"\s*[\[\(\{]\s*at\s*[\]\)\}]\s*"
DOT = r"\s*(?:[\[\(\{]\s*dot\s*[\]\)\}]|\.)\s*"
DISGUISED = re.compile(r"([A-Za-z0-9._%+-]+)" + AT + r"([A-Za-z0-9-]+(?:" + DOT + r"[A-Za-z0-9-]+)*" + DOT
                       + r"[A-Za-z]{2,24})\b", re.I)
NAME = r"([A-Z][a-z]+(?:\s+[A-Z]\.)?\s+[A-Z][a-z]+(?:-[A-Z][a-z]+)?)"
ROLE_RE = "|".join(re.escape(r) for r in sorted(ROLES, key=len, reverse=True))
# Between a name and its role only separators, short joining words and letters after a name ("Sarah Lane, DDS,
# Owner", "Maria Gomez - Office Manager"), so "Bright Smile Dental. Learn More About Owner Benefits" isn't a person
DASHES = re.escape("-" + chr(0x2013) + chr(0x2014))
CONNECT = (r"(?:\s*(?:[,:|()" + DASHES + r"]|\bis\b|\bthe\b|\bour\b|\band\b|"
           r"\b(?:DDS|DMD|MD|PhD|Esq|CPA|Jr|Sr)\b\.?))*\s*")
NAME_THEN_ROLE = re.compile(r"(?:Dr\.?\s+)?" + NAME + CONNECT + r"\b((?i:" + ROLE_RE + r"))\b")
# A role, then a colon or "is", then the name ("Owner: Maria Gomez", "Our owner is Dr. Sarah Lane")
ROLE_THEN_NAME = re.compile(r"\b((?i:" + ROLE_RE + r"))\b\s*(?::|\bis\b)\s*(?:Dr\.?\s+)?" + NAME)
FOUNDED_BY = re.compile(r"\bfounded by\s+(?:Dr\.?\s+)?" + NAME, re.I)
NOT_NAMES = {"Our", "The", "Contact", "About", "Meet", "Team", "Dental", "Dentistry", "Family", "Office", "Services",
             "Home", "Book", "Call", "Read", "More", "Learn", "Welcome", "Clinic", "Center", "Centre", "Practice",
             "Group", "Company", "Business", "Privacy", "Policy", "Us", "Today", "New", "Patients", "Online",
             "Request", "Appointment", "Free", "Get", "Your", "Why", "Choose", "All", "Rights", "Reserved", "Terms",
             "Copyright", "Site", "Map", "Blog", "News", "Care", "Health", "Medical", "Law", "Firm", "Owner",
             "Founder", "President", "Director", "Manager", "Partner", "Principal", "Benefits", "Special", "Offer",
             "Administrative", "Assistant", "Clinical", "Premier", "Access", "As", "Pediatric", "Orthodontic",
             "Orthodontics", "Executive", "Regional", "Operations", "Marketing", "Patient", "Insurance", "Financial",
             "Treatment", "Coordinator", "Front", "Desk", "Lead", "Senior", "Associate", "General", "Emergency",
             "Smile", "Smiles", "Kids", "Children", "Implant", "Implants", "Cosmetic", "Sales", "Customer", "Service",
             "Support", "Development", "Human", "Resources", "Chief", "Officer", "Vice", "Head", "Board", "With",
             "For", "And", "By", "In", "At", "On", "To", "Of", "From", "Is", "Hygienist", "Hygiene", "Surgeon",
             "Surgery", "Oral", "Doctor", "Doctors", "Staff", "Members", "Member", "Location", "Locations"}
# Shared inboxes that aren't for sales: picked only when nothing else was found
LAST = {"careers", "jobs", "hr", "billing", "accounts", "privacy", "legal", "press", "media", "webmaster",
        "noreply", "no-reply", "donotreply", "hipaa", "list.hipaa", "referrals", "referral", "recruiting", "dpo",
        "data.protection", "dataprotection", "compliance", "abuse"}


def canonical(role):
    """A role as ROLES spells it (owner: Owner)."""
    return next((r for r in ROLES if r.lower() == role.lower()), role)


def role_rank(role):
    low = [r.lower() for r in ROLES]
    return low.index(role.lower()) if role and role.lower() in low else len(ROLES)


def page_text(code):
    """The words a visitor reads (no scripts or styles), with a space between elements."""
    import schema_check as sc
    parts, todo = [], [sc.parse_html(code)]
    while todo:
        n = todo.pop()
        if isinstance(n, str):
            parts.append(n)
        elif n.tag not in ("script", "style", "noscript", "template"):
            todo += reversed(n.children)
            parts.append(" ")
    return " ".join("".join(parts).split())


def is_name(name):
    return all(w.strip(".") not in NOT_NAMES for w in name.split())


def people_in_text(text):
    """[(name, role)] named with a decision-making role in the page's words."""
    found = []
    for m in NAME_THEN_ROLE.finditer(text):
        name = m.group(1)
        span = text[m.end(1):m.end()]  # every role written right after the name: the most senior counts
        roles = [r for r in ROLES if re.search(r"\b" + re.escape(r) + r"\b", span, re.I)]
        found.append((name, min(roles, key=role_rank) if roles else canonical(m.group(2))))
    found += [(m.group(2), canonical(m.group(1))) for m in ROLE_THEN_NAME.finditer(text)]
    found += [(m.group(1), "Founder") for m in FOUNDED_BY.finditer(text)]
    return [(n, r) for n, r in found if is_name(n)]


def jsonld_people(code):
    """[(name, role, email)] for people in the page's JSON-LD: a Person, or an organisation's founder or employee."""
    out = []

    def visit(node, role=None):
        if isinstance(node, list):
            for x in node:
                visit(x, role)
        elif isinstance(node, dict):
            kind = node.get("@type")
            kinds = kind if isinstance(kind, list) else [kind]
            if "Person" in kinds and isinstance(node.get("name"), str):
                out.append((node["name"].strip(), node.get("jobTitle") or role or "",
                            str(node.get("email") or "").replace("mailto:", "").strip()))
            for key, value in node.items():
                visit(value, {"founder": "Founder", "employee": "", "owner": "Owner"}.get(key, role))

    for block in re.findall(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", code, re.S | re.I):
        try:
            visit(json.loads(block))
        except ValueError:
            continue
    return out


def cloudflare_email(hexed):
    """An email address Cloudflare's email protection hides in data-cfemail."""
    try:
        key = int(hexed[:2], 16)
        return "".join(chr(int(hexed[i:i + 2], 16) ^ key) for i in range(2, len(hexed), 2))
    except ValueError:
        return ""


def emails_in(code):
    """Email addresses in a page's code: mailto links (also with %40), Cloudflare-protected ones, plain text, HTML
    entities like &#64;, \\u0040 in scripts, and ones written as "info (at) site (dot) com"."""
    from urllib.parse import unquote
    plain = html.unescape(code).replace("\\u0040", "@").replace("\\u002e", ".")
    found = [unquote(e) for e in re.findall(r"mailto:([^\"'?>\s]+)", plain, re.I)]
    found += [cloudflare_email(h) for h in re.findall(r"data-cfemail=[\"']([0-9a-fA-F]+)[\"']", code)]
    found += EMAIL.findall(plain)
    found += [m.group(1) + "@" + re.sub(DOT, ".", m.group(2), flags=re.I) for m in DISGUISED.finditer(page_text(code))]
    out = []
    for e in found:
        e = e.strip().strip(".").lower()
        local = e.split("@")[0]
        if (EMAIL.fullmatch(e) and not any(bad in e for bad in NOT_EMAILS) and e not in out
                and not re.fullmatch(r"[0-9a-f]{16,}", local)):  # a long code, not a mailbox (error trackers)
            out.append(e)
    return out


def linked_pages(code, home, words):
    """The site's own pages whose address or link text has one of the words, in the order the page links them."""
    import schema_check as sc
    import schema_site
    pages, seen = [], {home.rstrip("/")}
    for node in sc.walk(sc.parse_html(code)):
        if node.tag != "a":
            continue
        url = schema_site.tidy(node.attrs.get("href"), home)
        if not url or not schema_site.same_site(url, home) or url.rstrip("/") in seen:
            continue
        if any(w in (url + " " + sc.text_of(node)).lower() for w in words):
            pages.append(url)
            seen.add(url.rstrip("/"))
    return pages


def contact_pages(code, home):
    """Up to 4 of the site's own pages to read: contact pages first, then about and team pages."""
    contact = linked_pages(code, home, CONTACT_WORDS)
    people = [u for u in linked_pages(code, home, PAGE_WORDS) if u not in contact]
    return (contact[:2] + people + contact[2:])[:MAX_PAGES - 1]


def email_kind(email, name=None):
    local = email.split("@")[0].lower()
    if name and any(len(p) > 1 and p.lower() in local for p in name.split()):
        return "personal"
    return "general" if local in GENERIC or re.sub(r"[0-9]+$", "", local) in GENERIC else "other"


def pick(people, emails, domain):
    """The decision maker and the best email: the most senior role found; an email naming them, else one that
    isn't a shared inbox, else a shared inbox like info@; the site's own domain first each time."""
    person = min(people, key=lambda p: role_rank(p[1])) if people else None
    name, role = (person[0], person[1]) if person else ("", "")

    def score(e):
        own = core.domain_matches(e.split("@")[1], domain)
        kind = email_kind(e, name)
        last = kind != "personal" and re.sub(r"[0-9]+$", "", e.split("@")[0]) in LAST
        return (last, {"personal": 0, "other": 1, "general": 2}[kind], 0 if own else 1)

    email = min(emails, key=score) if emails else ""
    return name, role, email, email_kind(email, name) if email else ""


def find_contact(domain, pause=PAGE_PAUSE, now=None):
    """Read the site's home page and up to 4 contact, about or team pages, and pick the decision maker and email.
    Free: read straight from this computer. Returns a dict kept for 30 days."""
    import schema_check as sc
    stamp = (now or datetime.now()).isoformat(timespec="seconds")
    base = {"domain": domain, "via": "site", "checked": stamp, "name": "", "role": "", "email": "", "kind": "",
            "emails": [], "found_on": "", "pages": 0, "problem": "", "finder": FINDER}
    try:
        home, code = sc.fetch(core.url_for(domain))
    except sc.FetchError as err:
        reason = str(err).split(" Some sites")[0].split(" Try again")[0]
        return {**base, "problem": "Couldn't read the site (" + reason.rstrip(".") + "). Open it in your browser "
                                   "to find the email."}
    people, emails, where = [], [], {}
    read = [home.rstrip("/")]

    def read_page(url, page):
        for name, role, email in jsonld_people(page):
            people.append((name, role))
            where.setdefault(name, url)
            if email and email.lower() not in emails:
                emails.append(email.lower())
                where.setdefault(email.lower(), url)
        for name, role in people_in_text(page_text(page)):
            people.append((name, role))
            where.setdefault(name, url)
        for e in emails_in(page):
            if e not in emails:
                emails.append(e)
                where.setdefault(e, url)

    def visit(url):
        if url.rstrip("/") in read:
            return False
        time.sleep(pause)
        try:
            final, page = sc.fetch(url)
        except sc.FetchError:
            return False
        read.append(url.rstrip("/"))
        read_page(final, page)
        return True

    read_page(home, code)
    chosen = contact_pages(code, home)
    for url in chosen:
        visit(url)
    # No email yet: a contact page the menu doesn't link, then the privacy or terms page (they often give one)
    extra = 0
    if not emails and not linked_pages(code, home, CONTACT_WORDS):
        for path in GUESSES:
            if extra < MAX_EXTRA and visit(home.rstrip("/") + path + "/"):
                extra += 1
                break
    if not emails:
        for url in linked_pages(code, home, LEGAL_WORDS):
            if extra >= MAX_EXTRA or emails:
                break
            extra += visit(url)
    name, role, email, kind = pick(people, emails, domain)
    others = sorted([e for e in emails if e != email],
                    key=lambda e: (0 if core.domain_matches(e.split("@")[1], domain) else 1, emails.index(e)))
    return {**base, "name": name, "role": role, "email": email, "kind": kind, "emails": others[:4],
            "pages": len(read), "found_on": where.get(name) or where.get(email) or "",
            "problem": "" if (name or email) else "No name or email on the pages read."}


def load_contacts():
    try:
        data = json.loads(CONTACTS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_contacts(found):
    kept = load_contacts()
    kept.update(found)
    CONTACTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = CONTACTS_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(kept, indent=1), encoding="utf-8")
    temp.replace(CONTACTS_FILE)


def known_contacts(domains, now=None):
    now = now or datetime.now()
    kept = load_contacts()
    return {d: kept[d] for d in domains if d in kept
            and now - datetime.fromisoformat(kept[d]["checked"]) < timedelta(days=KEEP_DAYS)
            and (kept[d].get("finder", 0) >= FINDER or kept[d].get("found_on") == "Hunter.io")}


# Hunter.io (optional): its Domain Search finds people and emails at a domain. One search per site, from the user's
# own Hunter plan (25 free a month). The key goes in secrets.toml under [hunter] api_key = "...". Apollo has a
# similar people search, on paid plans only: its slot is the same shape and can be added the same way.
HUNTER_HOST = "api.hunter.io"


def hunter_key():
    import streamlit as st
    try:
        return (st.secrets.get("hunter") or {}).get("api_key") or None
    except Exception:  # noqa: BLE001 (no secrets file, or no [hunter] part)
        return None


def hunter_contact(domain, key, now=None):
    """The decision maker and email Hunter.io knows for a domain: the most senior person, else the most confident
    personal email."""
    stamp = (now or datetime.now()).isoformat(timespec="seconds")
    base = {"domain": domain, "via": "hunter", "checked": stamp, "name": "", "role": "", "email": "", "kind": "",
            "found_on": "Hunter.io", "pages": 0, "problem": ""}
    try:
        reply = requests.get(core.api_url(HUNTER_HOST, "/v2/domain-search"), params={"domain": domain, "limit": 10},
                             headers={"X-API-KEY": key}, timeout=30)
        body = reply.json()
    except (requests.RequestException, ValueError):
        return {**base, "problem": "Couldn't reach Hunter.io."}
    if reply.status_code != 200:
        errors = (body or {}).get("errors") or [{}]
        return {**base, "problem": "Hunter.io: " + (errors[0].get("details") or f"HTTP {reply.status_code}")}
    people = [e for e in (body.get("data") or {}).get("emails") or [] if e.get("value")]
    if not people:
        return {**base, "problem": "Hunter.io knows no email for this site."}

    def score(e):
        senior = {"executive": 0, "senior": 1}.get(e.get("seniority"), 2)
        role = next((r for r in ROLES if r.lower() in (e.get("position") or "").lower()), "")
        return (role_rank(role), senior, 0 if e.get("type") == "personal" else 1, -(e.get("confidence") or 0))

    best = min(people, key=score)
    name = " ".join(x for x in (best.get("first_name"), best.get("last_name")) if x)
    return {**base, "name": name, "role": best.get("position") or "", "email": best["value"].lower(),
            "kind": "personal" if best.get("type") == "personal" else "general"}


def contact_rows(lines, contacts):
    """The leads table with each site's decision maker and email beside it."""
    out = []
    for line in lines:
        c = contacts.get(line["Domain"]) or {}
        out.append({"Name": line["Name"], "Domain": line["Domain"], "Phone": line["Phone"],
                    "Monthly traffic": line["Monthly traffic"], "Leads a month": line["Leads a month"],
                    "Decision maker": c.get("name", ""), "Role": c.get("role", ""), "Email": c.get("email", ""),
                    "Email type": {"personal": "Personal", "general": "Shared inbox", "other": "Other"}.get(
                        c.get("kind"), ""),
                    "Other emails": ", ".join(c.get("emails") or []),
                    "Found on": c.get("found_on", ""),
                    "Note": c.get("problem", "") if c else "Not looked for yet"})
    return out
