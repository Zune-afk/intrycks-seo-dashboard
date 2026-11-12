"""Technical audit: crawl a site with DataForSEO's On-Page API and turn the results into findings.

House rules (Intrycks): findings identify, they don't prescribe. The health score is the share of crawled pages
with no Critical or High finding, the way Ahrefs scores site health. Category grades start at 100 and each finding
deducts by severity: Critical 15, High 8, Medium 3, Low 1.
"""

import math
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import requests
import streamlit as st

import core
import ui

CRAWL_MODES = {
    "Standard": {"price": 0.00015, "params": {},
                 "help": "Reads each page's HTML. Covers status codes, titles, descriptions, headings, canonicals, "
                         "links, redirects, duplicates and speed timings."},
    "With resources": {"price": 0.00045, "params": {"load_resources": True},
                       "help": "Also loads images, CSS and scripts, so broken images and heavy files show up."},
    "JavaScript": {"price": 0.0015, "params": {"enable_javascript": True},
                   "help": "Runs the page's JavaScript first. Use for sites that build content with JavaScript."},
    "Browser rendering": {"price": 0.0051,
                          "params": {"load_resources": True, "enable_javascript": True, "enable_browser_rendering": True},
                          "help": "Renders every page like Chrome and measures Core Web Vitals (LCP and CLS). "
                                  "About 34 times the cost of Standard."},
}
LIGHTHOUSE_PRICE = 0.005
SEVERITY_WEIGHT = {"Critical": 15, "High": 8, "Medium": 3, "Low": 1}
SEVERITY_ORDER = ["Critical", "High", "Medium", "Low"]
# Red, orange, amber, grey: text colours dark enough to read on white, and the soft tints behind severity
# labels in tables (the finding badges use the same four colours)
SEVERITY_COLOR = ui.SEVERITY_COLOR  # colours live with the other tokens in ui.py
SEVERITY_TINT = ui.SEVERITY_TINT
OWNERS = ["Unassigned", "ZunNurain", "Alaina", "TJ", "Bob", "Developer", "Client"]

GOOGLE_BOT_PAGE = "+http:" + "/" * 2 + "www.google.com/bot.html"
AGENTS = {  # the crawler's user agent: DataForSEO's own, or Google's crawlers as they identify themselves
    "DataForSEO's crawler": None,
    "Googlebot smartphone": "Mozilla/5.0 (Linux; Android 6.0.1; Nexus 5X Build/MMB29P) AppleWebKit/537.36 "
                            f"(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36 (compatible; Googlebot/2.1; "
                            f"{GOOGLE_BOT_PAGE})",
    "Googlebot desktop": f"Mozilla/5.0 (compatible; Googlebot/2.1; {GOOGLE_BOT_PAGE})",
}
WEB_AGENT = "Mozilla/5.0 (compatible; IntrycksAudit/1.0)"  # reading a client's sitemap and page code from this PC


def estimate(pages, mode, lighthouse):
    return pages * CRAWL_MODES[mode]["price"] + (LIGHTHOUSE_PRICE if lighthouse else 0)


def host_for(record):
    return record.get("host") or (core.LIVE_HOST if record.get("mode") == "live" else core.SANDBOX_HOST)


def settings_of(record):
    return (record.get("extra") or {}).get("settings") or {}


def charged(record):
    """What DataForSEO charged for a finished crawl: the pages it crawled at the mode's price, plus Lighthouse.
    The whole page limit is reserved when a crawl starts, and pages that weren't crawled are refunded."""
    report = record.get("report") or {}
    settings = settings_of(record)
    crawled = ((report.get("summary") or {}).get("crawl_status") or {}).get("pages_crawled")
    if crawled is None:
        crawled = len([p for p in report.get("pages") or [] if p])
    limit = int(settings.get("pages") or crawled or 0)
    price = CRAWL_MODES.get(settings.get("mode"), CRAWL_MODES["Standard"])["price"]
    return round(min(int(crawled), limit) * price + (LIGHTHOUSE_PRICE if report.get("lighthouse") else 0), 6)


def settle(record):
    """Older crawls kept the amount reserved at the start as their cost. Once a crawl has its report, its cost
    becomes what was charged and the reserved amount is kept beside it. Returns True when the record changed."""
    if not record.get("report") or "reserved" in record:
        return False
    record["reserved"] = float(record.get("cost") or 0)
    record["cost"] = charged(record)
    if record.get("mode") == "live":
        core.save_record(record)
    return True


# What DataForSEO's extended crawl status means, in plain words
CRAWL_STATUS_WORDS = {
    "site_unreachable": "DataForSEO couldn't reach the site at all: the server didn't answer.",
    "invalid_page_status_code": "The start page answered with an error code (400 or higher). Firewalls and bot "
                                "protection, such as Cloudflare, often do this to crawlers.",
    "forbidden_meta_tag": "The start page has a robots noindex meta tag, so the crawler stopped there.",
    "forbidden_robots": "The site's robots.txt blocks crawlers.",
    "forbidden_http_header": "The start page sent an X-Robots-Tag noindex header, so the crawler stopped there. "
                             "When the page doesn't normally send it, a retry usually works.",
    "too_many_redirects": "The start page redirected more than 10 times.",
    "unknown": "DataForSEO didn't give a reason.",
}


def crawl_status(record):
    return ((((record.get("report") or {}).get("summary") or {}).get("domain_info") or {})
            .get("extended_crawl_status"))


def failed(record):
    """A crawl that finished without a single HTML page to audit."""
    report = record.get("report")
    if record.get("status") == "failed":
        return True
    return bool(report) and not any(p and p.get("resource_type") in (None, "html") for p in report.get("pages") or [])


def failure_text(record):
    status = crawl_status(record)
    words = CRAWL_STATUS_WORDS.get(status) or ("The crawl finished without any pages." if status in (None, "no_errors")
                                               else f"DataForSEO said: {str(status).replace('_', ' ')}.")
    return f"{words} (DataForSEO's crawl status: {str(status or 'none').replace('_', ' ')}.)"


# ---------------------------------------------------------------------------
# Crawl lifecycle
# ---------------------------------------------------------------------------

def start_crawl(target, settings):
    domain = core.clean_domain(target)
    if not core.valid_domain(domain):  # checked before anything is sent: a crawl of "kcfarmstand" reserves the page
        raise core.DataForSEOError(core.DOMAIN_HINT)  # limit, fails as site_unreachable and shows a failed row
    task = {"target": domain, "max_crawl_pages": int(settings["pages"]), "enable_www_redirect_check": True,
            "tag": "intrycks-dashboard", **CRAWL_MODES[settings["mode"]]["params"]}
    raw = (target or "").strip()
    if raw.lower().startswith(("http:", "https:")) and raw.rstrip("/") != core.url_for(domain).rstrip("/"):
        task["start_url"] = raw
    if settings.get("sitemap"):
        task["respect_sitemap"] = True
    if settings.get("schema"):
        task["validate_micromarkup"] = True
    if settings.get("spell"):
        task["check_spell"] = True
        task["check_spell_language"] = "en"
    agent = AGENTS.get(settings.get("agent"))
    if agent:
        task["custom_user_agent"] = agent
        if "smartphone" in settings["agent"] and task.get("enable_javascript"):
            task["browser_preset"] = "mobile"
    rules = robots_rules(settings.get("exclude") or [])
    if rules:
        task["custom_robots_txt"] = rules  # merged with the site's own robots.txt, so these paths aren't crawled
    live = core.is_live()
    host = core.LIVE_HOST if live else core.SANDBOX_HOST
    core.require_funds(estimate(settings["pages"], settings["mode"], settings.get("lighthouse")))
    out = core.call_api("/v3/on_page/task_post", [task], host=host)
    if not out.get("task_id"):
        raise core.DataForSEOError("DataForSEO accepted the request but didn't return a crawl id. Try again.")
    record = {
        "key": f"crawl-{out['task_id']}",
        "module": "technical",
        "label": f"Technical audit: {domain}",
        "mode": "live" if live else "sandbox",
        "host": host,
        "created": datetime.now().isoformat(timespec="seconds"),
        "cost": float(out["cost"] or 0),  # reserved now; set to what was charged when the crawl finishes
        "reserved": float(out["cost"] or 0),
        "task_id": out["task_id"],
        "status": "crawling",
        "extra": {"domain": domain, "settings": settings, "target": raw or domain,
                  "estimate": estimate(settings["pages"], settings["mode"], settings.get("lighthouse"))},
        "report": None,
    }
    if live:
        core.save_record(record)
        st.session_state.spent = st.session_state.get("spent", 0.0) + record["cost"]
        st.session_state.pop("balance", None)
    return record


def get_status(record):
    out = core.call_api(f"/v3/on_page/summary/{record['task_id']}", host=host_for(record), method="GET")
    result = out["result"][0] if out["result"] else {}
    status = result.get("crawl_status") or {}
    return {
        "progress": result.get("crawl_progress") or "in_progress",
        "crawled": status.get("pages_crawled") or 0,
        "queue": status.get("pages_in_queue") or 0,
        "max": status.get("max_crawl_pages") or (record.get("extra") or {}).get("settings", {}).get("pages") or 0,
    }


def stop_crawl(record):
    core.call_api("/v3/on_page/force_stop", [{"id": record["task_id"]}], host=host_for(record))


def _try(fetch, notes, what):
    try:
        return fetch()
    except core.DataForSEOError as err:
        notes.append(f"{what} couldn't load: {err}")
        return None


def finish(record):
    """Fetch every part of the report (free) plus Lighthouse if chosen (paid), then save."""
    host = host_for(record)
    tid = record["task_id"]
    settings = (record.get("extra") or {}).get("settings") or {}
    notes = []

    def get(path, payload=None, method="POST"):
        return core.call_api(path, payload, host=host, method=method)["result"]

    def items(result):
        first = result[0] if result else {}
        return (first or {}).get("items") or []

    summary = _try(lambda: get(f"/v3/on_page/summary/{tid}", method="GET"), notes, "The crawl summary")
    pages = _try(lambda: items(get("/v3/on_page/pages", [{"id": tid, "limit": 1000}])), notes, "The page list")
    dup_titles = _try(lambda: items(get("/v3/on_page/duplicate_tags",
                                        [{"id": tid, "type": "duplicate_title", "limit": 100}])), notes, "Duplicate titles")
    dup_desc = _try(lambda: items(get("/v3/on_page/duplicate_tags",
                                      [{"id": tid, "type": "duplicate_description", "limit": 100}])),
                    notes, "Duplicate descriptions")
    redirects = _try(lambda: items(get("/v3/on_page/redirect_chains", [{"id": tid, "limit": 100}])), notes,
                     "Redirect chains")
    non_indexable = _try(lambda: items(get("/v3/on_page/non_indexable", [{"id": tid, "limit": 1000}])), notes,
                         "Non-indexable pages")
    link_sets = {key: _try(lambda f=filters: [trim_link(i) for i in items(get(
        "/v3/on_page/links", [{"id": tid, "limit": 1000, "filters": f}])) if i], notes, what)
        for key, (what, filters) in LINK_SETS.items()}
    lighthouse = None
    if settings.get("lighthouse"):
        url = core.url_for((record.get("extra") or {}).get("domain", ""))
        try:
            out = core.call_api("/v3/on_page/lighthouse/live/json", [{"url": url, "for_mobile": True}], host=host)
            lighthouse = out["result"][0] if out["result"] else None
            record["cost"] = float(record.get("cost") or 0) + float(out["cost"] or 0)
            if record.get("mode") == "live":
                st.session_state.spent = st.session_state.get("spent", 0.0) + float(out["cost"] or 0)
                st.session_state.pop("balance", None)
        except core.DataForSEOError as err:
            notes.append(f"Lighthouse couldn't run: {err}")
    record["report"] = {
        "summary": (summary or [{}])[0] or {},
        "pages": pages or [],
        "dup_titles": dup_titles or [],
        "dup_desc": dup_desc or [],
        "redirects": redirects or [],
        "non_indexable": non_indexable or [],
        **{key: found or [] for key, found in link_sets.items()},
        "lighthouse": lighthouse,
        "notes": notes,
        "fetched": datetime.now().isoformat(timespec="seconds"),
    }
    record["status"] = "failed" if failed({"report": record["report"]}) else "finished"
    if record["status"] == "finished":
        add_details(record, save=False)
    record.setdefault("reserved", float(record.get("cost") or 0))
    record["cost"] = charged(record)
    if record.get("mode") == "live":
        started = core.ledger_started()
        if started and (record.get("created") or "") >= started:  # its reservation is in the spending log
            pages_part = record["cost"] - (LIGHTHOUSE_PRICE if record["report"].get("lighthouse") else 0)
            core.log_spend(pages_part - float(record["reserved"]), "on_page refund for pages not crawled")
        core.save_record(record)
    return record


# ---------------------------------------------------------------------------
# Evidence details, fetched once the crawl is done (free): links by kind, each flagged page's images and files,
# near-duplicates and structured data, plus the sitemap and frame addresses read from this PC
# ---------------------------------------------------------------------------

LINK_FIELDS = ("type", "link_from", "link_to", "page_to_status_code", "text", "dofollow", "link_attribute",
               "direction", "image_alt", "hreflang", "is_valid_hreflang")
ON_PAGE_LINKS = ["type", "in", ["anchor", "image"]]  # links in the page, not redirects, canonicals or <link> tags
LINK_SETS = {  # report key: (what it is, filters for DataForSEO's links list)
    "broken_links": ("Broken links", ["is_broken", "=", True]),
    "redirect_links": ("Links to redirects", [["direction", "=", "internal"], "and", ON_PAGE_LINKS, "and",
                                              ["page_to_status_code", ">=", 300], "and",
                                              ["page_to_status_code", "<", 400]]),
    "http_links": ("Links to http pages", [["page_from_scheme", "=", "https"], "and", ["page_to_scheme", "=", "http"],
                                           "and", ON_PAGE_LINKS]),
    "nofollow_links": ("Nofollowed internal links", [["direction", "=", "internal"], "and", ON_PAGE_LINKS, "and",
                                                     ["dofollow", "=", False]]),
    "hreflang_links": ("hreflang links", ["type", "=", "alternate"]),
}
DETAILS_VERSION = 1
LOOKUP_MOST = 200  # pages looked up for each kind of detail
FRAME_LOOKUPS = 40  # pages whose code is read from this PC to name their frames
LOOKUP_WORKERS = 6  # DataForSEO allows 30 requests at once


def trim_link(link):
    return {k: link.get(k) for k in LINK_FIELDS if link.get(k) is not None}


def _tests(value):
    """A field's validator results as (level, message) pairs, whether DataForSEO sends one result, a list of them,
    or messages grouped by level."""
    if not value:
        return []
    if isinstance(value, dict):
        if "message" in value or "level" in value:
            return [(str(value.get("level") or "").lower(), value.get("message"))]
        out = []
        for level, found in value.items():
            for item in found if isinstance(found, list) else [found]:
                if item:
                    out.append((str(level).lower(), item.get("message") if isinstance(item, dict) else item))
        return out
    if isinstance(value, list):
        return [pair for item in value for pair in (_tests(item) if isinstance(item, dict) else [("error", item)])]
    return [("error", value)]


def _schema_of(result):
    """Types and validator messages of one page's structured data (DataForSEO's microdata list)."""
    types, errors, warnings = [], [], []

    def walk(fields, path):
        for field in fields or []:
            if not isinstance(field, dict):
                continue
            name = " > ".join(x for x in (path, field.get("name")) if x)
            for level, text in _tests(field.get("test_results")):
                message = f"{name}: {text}" if name else str(text)
                (errors if level in ("fatal", "error") else warnings if level == "warning" else []).append(message)
            walk(field.get("fields"), name)

    for item in (result or {}).get("items") or []:
        info = (item or {}).get("inspection_info") or {}
        item_types = [str(t).rsplit("/", 1)[-1] for t in info.get("types") or []]
        types += [t for t in item_types if t not in types]
        walk(info.get("fields"), ", ".join(item_types))
    return {"types": types, "errors": errors[:20], "warnings": warnings[:20],
            "error_count": len(errors), "warning_count": len(warnings)}


def _resources_of(items):
    images = [r for r in items if r and r.get("resource_type") == "image"]
    missing = [r.get("url") for r in images if not str((r.get("meta") or {}).get("alternative_text") or "").strip()]
    broken = [{"url": r.get("url"), "status": r.get("status_code")} for r in items
              if r and (r.get("resource_type") == "broken" or (r.get("status_code") or 0) >= 400)]
    return {"images": len(images), "missing_alt": missing[:20], "missing_alt_count": len(missing),
            "broken_resources": broken[:20]}


def _duplicates_of(result):
    out = []
    for item in (result or {}).get("items") or []:
        for group in (item or {}).get("pages") or []:
            pages = group.get("page") or []
            for page in pages if isinstance(pages, list) else [pages]:
                if page and page.get("url"):
                    out.append({"url": page["url"], "similarity": group.get("similarity")})
    return out[:10]


FRAME_TAG = re.compile(r"<i?frame\b[^>]*?\ssrc\s*=\s*[\"']?([^\"'\s>]+)", re.I)


def read_web(url, most=20_000_000):
    """A page or file from the client's site, read from this PC (not DataForSEO, so free). None if it can't load."""
    try:
        resp = requests.get(url, timeout=15, headers={"User-Agent": WEB_AGENT})
        if resp.status_code != 200 or len(resp.content or b"") > most:
            return None
        return resp.content
    except Exception:  # noqa: BLE001  any failure to read the site leaves this detail out
        return None


def frames_in(url):
    """The frame addresses in a page's code (before JavaScript runs). False when the page couldn't be read."""
    body = read_web(url)
    if body is None:
        return False
    return list(dict.fromkeys(FRAME_TAG.findall(body.decode("utf-8", "replace"))))[:5]


def _locs(body):
    """(sitemap files, page addresses) listed in one sitemap or sitemap index."""
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        return [], []
    files, pages = [], []
    for node in root:
        loc = next((c.text.strip() for c in node if c.tag.endswith("loc") and c.text), None)
        if loc:
            (files if node.tag.endswith("sitemap") else pages).append(loc)
    return files, pages


def read_sitemap(record, most_files=30, most_urls=20000):
    """The site's XML sitemap, found through robots.txt or the usual addresses, read from this PC."""
    domain = (record.get("extra") or {}).get("domain", "")
    start = core.url_for((record.get("extra") or {}).get("target") or domain)
    base = re.match(r"^[a-z]+:/+[^/]+", start, re.I).group(0)
    robots = read_web(base + "/robots.txt") or b""
    queue = re.findall(r"(?im)^\s*sitemap\s*:\s*(\S+)", robots.decode("utf-8", "replace"))
    usual = [] if queue else [base + "/sitemap.xml", base + "/sitemap_index.xml", base + "/wp-sitemap.xml"]
    queue = queue or list(usual)
    files, urls, seen = [], [], set()
    while queue and len(files) < most_files and len(urls) < most_urls:
        address = queue.pop(0)
        if address in seen:
            continue
        seen.add(address)
        body = None if address.lower().endswith(".gz") else read_web(address)
        if body is None:
            continue
        more, pages = _locs(body)
        if not more and not pages:
            continue
        files.append(address)
        queue = [q for q in queue if q not in usual] + more  # one of the usual addresses is enough
        urls += pages
    unique = list(dict.fromkeys(urls))[:most_urls]
    return {"files": files, "urls": unique, "read": datetime.now().isoformat(timespec="seconds"),
            "problem": None if files else ("No XML sitemap could be read from robots.txt, /sitemap.xml, "
                                           "/sitemap_index.xml or /wp-sitemap.xml.")}


def add_details(record, save=True):
    """Fetch the evidence details for a finished crawl. DataForSEO's lists are free to read for 30 days after the
    crawl; the sitemap and frame addresses come from the site itself."""
    report = record.get("report") or {}
    host, tid = host_for(record), record["task_id"]
    settings = settings_of(record)
    notes = [n for n in report.get("notes") or [] if not n.startswith("Some evidence details")]
    pages = [p for p in report.get("pages") or [] if p and p.get("url")]

    def flagged(test):
        return [p["url"] for p in pages if test(p)][:LOOKUP_MOST]

    def first(path, payload):
        result = core.call_api(path, payload, host=host)["result"]
        return result[0] if result else {}

    if "redirect_links" not in report:  # crawls from before these lists were kept
        for key, (what, filters) in LINK_SETS.items():
            if key == "broken_links" and report.get(key):
                continue
            found = _try(lambda f=filters: [trim_link(i) for i in (first(
                "/v3/on_page/links", [{"id": tid, "limit": 1000, "filters": f}]).get("items") or []) if i],
                notes, what)
            report[key] = found or []
    jobs = []
    for url in flagged(lambda p: chk(p, "no_image_alt") or p.get("broken_resources")):
        jobs.append(("resources", url, lambda u=url: _resources_of(first(
            "/v3/on_page/resources", [{"id": tid, "url": u, "limit": 1000}]).get("items") or [])))
    for url in flagged(lambda p: p.get("duplicate_content")):
        jobs.append(("duplicates", url, lambda u=url: _duplicates_of(first(
            "/v3/on_page/duplicate_content", [{"id": tid, "url": u, "limit": 20}]))))
    if settings.get("schema"):
        for url in flagged(lambda p: chk(p, "has_micromarkup")):
            jobs.append(("schema", url, lambda u=url: _schema_of(first("/v3/on_page/microdata", [{"id": tid, "url": u}]))))
    for url in flagged(lambda p: chk(p, "frame"))[:FRAME_LOOKUPS]:
        jobs.append(("frames", url, lambda u=url: frames_in(u)))

    details, missed = {}, 0

    def run(job):
        kind, url, fetch = job
        try:
            return kind, url, fetch()
        except (core.DataForSEOError, TypeError, AttributeError, KeyError, ValueError):
            return kind, url, "missed"  # a reply that didn't load, or came in a shape this can't read

    with ThreadPoolExecutor(max_workers=LOOKUP_WORKERS) as pool:
        for kind, url, value in pool.map(run, jobs):
            if value == "missed":
                missed += 1
            elif value is not None:
                details.setdefault(url, {})[kind] = value
    if missed:
        notes.append(f"Some evidence details didn't load ({missed} of {len(jobs)} page lookups). DataForSEO keeps a "
                     "crawl's details for 30 days.")
    report["page_details"] = details
    if settings.get("sitemap"):
        report["sitemap"] = read_sitemap(record)
    report["details"] = DETAILS_VERSION
    report["notes"] = notes
    record["report"] = report
    if save and record.get("mode") == "live":
        core.save_record(record)
    return record


def links_on(record, url):
    """Every link on one crawled page (DataForSEO's links list, free for 30 days after the crawl)."""
    out = core.call_api("/v3/on_page/links", [{"id": record["task_id"], "page_from": path_of(url), "limit": 1000}],
                        host=host_for(record))
    first = out["result"][0] if out["result"] else {}
    return [trim_link(i) for i in first.get("items") or [] if i]


def links_with_places(record, url, pages):
    """A page's links, each marked as in the site template (also on the home page and on another page) or in the
    page's own content."""
    links = links_on(record, url)
    home = home_url(record, pages)
    deepest = sorted((p for p in pages if is_html_ok(p) and p.get("url") != home),
                     key=lambda p: (-(p.get("click_depth") or 0), p.get("url")))
    compare_with = [u for u in [home] + [p.get("url") for p in deepest] if u != url][:2]
    shared = set()
    if len(compare_with) == 2:
        shared = {target_of(link) for link in links_on(record, compare_with[0])} & \
                 {target_of(link) for link in links_on(record, compare_with[1])}
    for link in links:
        link["_where"] = "Site template" if target_of(link) in shared else "Page content"
    return links


def needs_details(record):
    report = record.get("report") or {}
    return bool(report) and not failed(record) and report.get("details") != DETAILS_VERSION


# ---------------------------------------------------------------------------
# Findings
# ---------------------------------------------------------------------------

def chk(page, key):
    return bool((page.get("checks") or {}).get(key))


def has(page, key):
    return key in (page.get("checks") or {})


def meta(page):
    return page.get("meta") or {}


def title_text(page):
    t = " ".join(str(meta(page).get("title") or "").split())  # some themes put line breaks in the title
    return f'"{t}" ({meta(page).get("title_length") or len(t or "")} chars)' if t else "No title"


def ms(value):
    return "n/a" if value is None else f"{float(value) / 1000:.1f} s"


def h1s(page):
    return [h for h in ((meta(page).get("htags") or {}).get("h1") or []) if h]


def is_html_ok(page):
    return (page.get("resource_type") in (None, "html")) and (page.get("status_code") or 0) == 200


def F(fid, title, category, severity, what, impact, test, evidence=None, requires=None, applies=None):
    """A page check. requires: a DataForSEO check that must be in the crawl's data; applies: a test on the record
    (for checks that need a setting or data from elsewhere)."""
    return {"id": fid, "title": title, "category": category, "severity": severity, "what": what, "impact": impact,
            "test": test, "evidence": evidence or (lambda p: ""), "requires": requires, "applies": applies}


# ---------------------------------------------------------------------------
# Evidence from the crawl's link lists (broken links, links to redirects, http links)
# ---------------------------------------------------------------------------

def anchor_of(link):
    text = " ".join(str(link.get("text") or "").split())
    if text:
        return f"“{text[:60]}”"
    return "an image link" if link.get("type") == "image" else "no anchor text"


def post_id_hint(url):
    """WordPress links by post id (?p=1007) usually point to a draft, scheduled or deleted post."""
    return " (a WordPress link by post id, usually to an unpublished or deleted post)" if re.search(r"[?&]p=\d+", url or "") \
        else ""


def target_of(link):
    return link.get("link_to") or link.get("page_to") or ""


def follow_text(link):
    attributes = [a for a in link.get("link_attribute") or [] if a]
    if attributes:
        return "rel " + ", ".join(attributes)
    return "nofollow" if link.get("dofollow") is False else "followed"


def describe_links(links, most=3, template=(), source=False):
    """Links as evidence: where each one points (or, with source, the page it's on), its status and anchor text,
    and whether it sits in the site template."""
    seen, parts = set(), []
    for link in links:
        where = link.get("link_from") if source else target_of(link)
        if where in seen:
            continue
        seen.add(where)
        status = "" if source else (f" ({link['page_to_status_code']})" if link.get("page_to_status_code") else "")
        shared = ", in the site template" if target_of(link) in template else ""
        nofollow = ", nofollow" if link.get("dofollow") is False and not source else ""
        parts.append(f"{where}{status}, {anchor_of(link)}{nofollow}{shared}{post_id_hint(where)}")
    shown = "; ".join(parts[:most])
    return shown + (f"; and {len(parts) - most} more" if len(parts) > most else "")


def by_page(links):
    out = {}
    for link in links or []:
        if link and link.get("link_from"):
            out.setdefault(link["link_from"], []).append(link)
    return out


def link_targets(links):
    """{target: {"status", "pages": set of linking pages, "anchors": set}} for a list of links."""
    out = {}
    for link in links or []:
        if not link:
            continue
        target = link.get("link_to") or link.get("page_to")
        row = out.setdefault(target, {"status": link.get("page_to_status_code"), "pages": set(), "anchors": set()})
        if link.get("link_from"):
            row["pages"].add(link["link_from"])
        row["anchors"].add(anchor_of(link))
    return out


TEMPLATE_SHARE = 0.5  # a link on half the crawled pages or more sits in the site's template (header, menu, footer)


def template_targets(links, html_pages):
    """Targets linked from at least half of the crawled pages (and 5 or more): links in the shared template."""
    least = max(5, math.ceil(TEMPLATE_SHARE * html_pages)) if html_pages else 0
    return {t: row for t, row in link_targets(links).items() if least and len(row["pages"]) >= least}


# ---------------------------------------------------------------------------
# Page types, indexing and URLs left out of the report
# ---------------------------------------------------------------------------

PAGE_TYPES = [  # (type, pattern on the address after the host), first match wins
    ("Author archive", r"/author/"),
    ("Category archive", r"/categor(y|ies)/"),
    ("Tag archive", r"/(tag|tags|product-tag)/|/tagged/"),
    ("Paginated list", r"/page/\d+/?$|[?&](page|paged)=\d+"),
    ("Product", r"/products?/."),
    ("Shop category", r"/(product-category|collections)/"),
    ("Date archive", r"^/\d{4}/(\d{2}/)?(\d{2}/)?$"),
    ("Search results", r"[?&]s=|^/search(/|$|\?)"),
    ("Feed", r"/feed/?$"),
    ("Blog post", r"/(blog|blogs|news|articles?)/."),
]
TYPE_NAMES = [name for name, _ in PAGE_TYPES] + ["Home page", "Page"]
# Lists of other pages, whose text is mostly titles and excerpts: left out of the content checks unless asked
SKIP_TYPES = ["Author archive", "Category archive", "Tag archive", "Paginated list", "Date archive", "Search results",
              "Feed"]
# Checks about a page's own text and metadata. They don't apply to pages kept out of search (noindex, blocked or
# canonicalised to another URL), or to the page types above.
CONTENT_CHECKS = {"thin_content", "duplicate_content", "low_readability", "duplicate_title", "duplicate_description",
                  "irrelevant_title", "irrelevant_description", "title_too_long", "title_too_short", "no_description",
                  "no_h1", "multiple_h1", "missing_canonical", "og_tags", "no_schema", "misspelling"}
REASON_WORDS = {"meta_tag": "noindex tag", "robots_txt": "blocked by robots.txt",
                "http_header": "noindex header (X-Robots-Tag)", "canonical": "canonical points elsewhere"}


def path_of(url):
    return re.sub(r"^[a-z]+:/+[^/?#]+", "", url or "", flags=re.I) or "/"


def page_type(url):
    rest = path_of(url)
    for name, pattern in PAGE_TYPES:
        if re.search(pattern, rest, re.I):
            return name
    return "Home page" if rest == "/" else "Page"


def norm_url(url):
    """An address as crawlers compare them: scheme and host in lower case, no #fragment, / for an empty path."""
    url = (url or "").split("#")[0]
    found = re.match(r"^([a-z]+:/+[^/?]+)(.*)$", url, re.I)
    return (found.group(1).lower() + (found.group(2) or "/")) if found else url


def canonical_elsewhere(page):
    canonical = meta(page).get("canonical")
    return bool(canonical) and norm_url(canonical) != norm_url(page.get("url"))


def pattern_regex(pattern):
    """A URL pattern with * wildcards (like /author/* or *?replytocom=*) as a regular expression."""
    return re.compile(".*".join(re.escape(part) for part in pattern.strip().split("*")), re.I)


def excluded(url, patterns):
    return any(pattern_regex(p).search(url or "") for p in patterns or [] if p and p.strip())


def clean_patterns(text):
    """Exclude patterns typed one per line (or separated by commas)."""
    return list(dict.fromkeys(p.strip() for p in re.split(r"[\n,]+", text or "") if p.strip()))


def robots_rules(patterns):
    """The exclude patterns that are paths (like /author/*) as robots.txt rules for the crawler, so it skips them."""
    paths = [path_of(p.strip()) for p in patterns or [] if p and re.match(r"^(/|[a-z]+:/)", p.strip(), re.I)]
    return ("User-agent: *\n" + "\n".join(f"Disallow: {p}" for p in paths)) if paths else ""


def view_of(record):
    """What this report leaves out: URL patterns (removed everywhere), page types and pages kept out of search
    (left out of the content checks). Set when the crawl starts and changeable on the report."""
    view = record.get("view") or {}
    settings = settings_of(record)
    return {"exclude": view.get("exclude", settings.get("exclude") or []),
            "skip_types": view.get("skip_types", settings.get("skip_types", SKIP_TYPES)),
            "skip_noindex": view.get("skip_noindex", True)}


def not_indexed_reasons(report):
    """{url: reason} for pages kept out of search: blocked by robots.txt, a noindex tag or header (DataForSEO's
    non-indexable list)."""
    return {norm_url(i.get("url")): REASON_WORDS.get(i.get("reason"), str(i.get("reason") or "not indexable")
                                                      .replace("_", " "))
            for i in report.get("non_indexable") or [] if i and i.get("url")}


def report_pages(record):
    """The crawled pages this report covers: every page except those matching the exclude patterns."""
    patterns = view_of(record)["exclude"]
    return [p for p in (record.get("report") or {}).get("pages") or [] if p and not excluded(p.get("url"), patterns)]


def home_url(record, pages):
    """The crawled home page (the start page at click depth 0), which site-wide findings count against."""
    top = [p.get("url") for p in pages if p and p.get("click_depth") == 0 and p.get("url")]
    roots = [p.get("url") for p in pages if p and path_of(p.get("url")) == "/" and p.get("url")]
    return (top or roots or [core.url_for((record.get("extra") or {}).get("domain", ""))])[0]


def context(record):
    """Everything the findings read besides each page: links by page, links in the site template, the details
    looked up per page, pages kept out of search and pages left out of the content checks."""
    report = record.get("report") or {}
    view = view_of(record)
    pages = report_pages(record)
    html_count = len([p for p in pages if is_html_ok(p)])
    links = {key: [link for link in report.get(key) or [] if link and not excluded(link.get("link_from"), view["exclude"])]
             for key in LINK_SETS}
    # rel=alternate also covers RSS and Atom feeds; only the ones with a language code are hreflang
    links["hreflang_links"] = [link for link in links["hreflang_links"] if link.get("hreflang")]
    not_indexed = not_indexed_reasons(report)
    ctx = {"view": view, "pages": pages, "html_count": html_count, "links": links,
           "by_page": {key: by_page(found) for key, found in links.items()},
           "template": {key: set(template_targets(found, html_count)) for key, found in links.items()},
           "nofollow_to": {}, "details": report.get("page_details") or {}, "not_indexed": not_indexed, "skip": {}}
    for link in links["nofollow_links"]:
        ctx["nofollow_to"].setdefault(norm_url(target_of(link)), []).append(link)
    for p in pages:
        url = p.get("url")
        reason = None
        if view["skip_noindex"] and norm_url(url) in not_indexed:
            reason = f"Kept out of search: {not_indexed[norm_url(url)]}"
        elif view["skip_noindex"] and canonical_elsewhere(p):
            reason = "Canonical points to another URL"
        elif page_type(url) in view["skip_types"]:
            reason = page_type(url)
        if reason:
            ctx["skip"][url] = reason
    for key, groups in (("dup_titles", report.get("dup_titles")), ("dup_desc", report.get("dup_desc"))):
        partners = {}
        for group in groups or []:
            urls = [p.get("url") for p in (group or {}).get("pages") or [] if p and p.get("url")]
            for url in urls:
                partners[url] = [u for u in urls if u != url]
        ctx[key] = partners
    return ctx


def annotate(page, ctx):
    """A copy of a page with what the checks read from elsewhere in the crawl."""
    url = page.get("url")
    out = dict(page)
    out["_links"] = {key: ctx["by_page"][key].get(url, []) for key in LINK_SETS}
    out["_broken"] = [link for link in out["_links"]["broken_links"]
                      if target_of(link) not in ctx["template"]["broken_links"]]
    out["_details"] = ctx["details"].get(url) or {}
    out["_skip"] = ctx["skip"].get(url)
    out["_nofollowed_from"] = ctx["nofollow_to"].get(norm_url(url), [])
    kept = {p.get("url") for p in ctx["pages"]}

    def still_shared(partners):
        # a duplicate counts while one of the pages it's shared with is itself checked (not left out)
        return partners is None or any(u in kept and u not in ctx["skip"] for u in partners)

    out["_dup_title"] = ctx["dup_titles"].get(url)
    out["_dup_title_ok"] = still_shared(out["_dup_title"])
    out["_dup_desc"] = ctx["dup_desc"].get(url)
    out["_dup_desc_ok"] = still_shared(out["_dup_desc"])
    copies = out["_details"].get("duplicates")
    out["_dup_content_ok"] = still_shared([c["url"] for c in copies] if copies else None)
    out["_template"] = ctx["template"]
    return out


# Evidence for the page checks ---------------------------------------------------------------------------------

def shared_with(partners):
    if not partners:
        return ""
    shown = ", ".join(partners[:2])
    return f"; shared with {shown}" + (f" and {len(partners) - 2} more" if len(partners) > 2 else "")


def orphan_evidence(p):
    found = "found through the sitemap" if chk(p, "from_sitemap") else "found without a link from a crawled page"
    return f"No internal links point here; {found}"


def readability_evidence(p):
    value = (meta(p).get("content") or {}).get("flesch_kincaid_readability_index")
    return "" if value is None else f"Readability score {value:.0f} out of 100 (Flesch; below 15 is very hard to read)"


def alt_evidence(p):
    found = p["_details"].get("resources") or {}
    total = meta(p).get("images_count")
    count = found.get("missing_alt_count") or 0
    if found.get("images") and count:
        shown = ", ".join(found["missing_alt"][:3])
        more = f" and {count - 3} more" if count > 3 else ""
        verb = "has" if count == 1 else "have"
        return f"{count} of {found['images']} images {verb} no alt text: {shown}{more}"
    return f"At least one of the {core.fmt_int(total)} images has no alt text (the crawl didn't list which)"


def broken_resource_evidence(p):
    found = (p["_details"].get("resources") or {}).get("broken_resources")
    if not found:
        return "An image, script or stylesheet failed to load (the crawl didn't list which)"
    parts = [f"{r['url']} ({r['status']})" if r.get("status") else r["url"] for r in found[:3]]
    return "; ".join(parts) + (f"; and {len(found) - 3} more" if len(found) > 3 else "")


def frame_evidence(p):
    found = p["_details"].get("frames")
    if found is None:
        return f"Frame addresses were read for the first {FRAME_LOOKUPS} pages only"
    if found is False:
        return "The page's code couldn't be read from this PC, so the frame isn't named"
    if not found:
        return ("No frame in the page's HTML before JavaScript runs, so a script adds it (often a chat, booking, "
                "video or tracking widget)")
    return "Frame: " + ", ".join(found[:3])


def duplicate_evidence(p):
    copies = p["_details"].get("duplicates")
    if not copies:
        return "DataForSEO found a near copy among the crawled pages (it didn't list which)"
    shown = "; ".join(f"{c['url']} (similarity {c['similarity']} of 10)" if c.get("similarity") is not None
                      else c["url"] for c in copies[:2])
    return "Near copy of " + shown + (f"; and {len(copies) - 2} more" if len(copies) > 2 else "")


def schema_evidence(p):
    found = p["_details"].get("schema")
    if not found:
        return "The validator reported errors (the details weren't loaded)"
    if not found["errors"] and found["warnings"]:
        more = f"; and {found['warning_count'] - 2} more" if found["warning_count"] > 2 else ""
        return "Warnings: " + "; ".join(found["warnings"][:2]) + more
    more = f"; and {found['error_count'] - 2} more" if found["error_count"] > 2 else ""
    return ("; ".join(found["errors"][:2]) + more) or "The validator reported errors"


OG_TAGS = ("og:title", "og:description", "og:image")


def og_missing(p):
    tags = meta(p).get("social_media_tags") or {}
    return [t for t in OG_TAGS if not str(tags.get(t) or "").strip()]


# Severities follow Ahrefs' error, warning and notice classes (user's choice, November 2026), so the health score
# (pages with no Critical or High finding) reads like Ahrefs' for the same site: slow pages, duplicate or repeated
# titles, big pages and the Lighthouse speed results are Medium (listed, not scored); timings are also noisy, as one
# slow minute on the server would mark every page crawled in it.
PAGE_FINDINGS = [
    F("http_4xx", "Pages returning 4xx errors", "Status codes and redirects", "Critical",
      "Pages that return a client error such as 404 Not Found.",
      "Visitors and search engines reach an error instead of content, and links pointing to these URLs lead nowhere.",
      lambda p: chk(p, "is_4xx_code"), lambda p: f"Status {p.get('status_code')}", "is_4xx_code"),
    F("http_5xx", "Pages returning server errors (5xx)", "Status codes and redirects", "Critical",
      "Pages where the server failed to deliver the page when it was crawled.",
      "Pages that keep failing can drop out of search results, and visitors see an error.",
      lambda p: chk(p, "is_5xx_code"), lambda p: f"Status {p.get('status_code')}", "is_5xx_code"),
    F("redirect_chain", "Redirect chains", "Status codes and redirects", "Medium",
      "URLs reached only after two or more redirects.",
      "Each extra hop adds load time and crawl effort, and some link value can be lost along the chain.",
      lambda p: chk(p, "redirect_chain"), lambda p: f"Redirects to {p.get('location') or 'another URL'}", "redirect_chain"),
    F("meta_refresh", "Meta refresh redirects", "Status codes and redirects", "Medium",
      "Pages that redirect with a meta refresh tag instead of a server redirect.",
      "Search engines treat meta refresh redirects less reliably than server-side redirects.",
      lambda p: chk(p, "has_meta_refresh_redirect"),
      lambda p: f"Meta refresh to {p.get('location') or 'another URL'}", "has_meta_refresh_redirect"),
    F("links_to_redirects", "Internal links to redirecting URLs", "Status codes and redirects", "Low",
      "Pages that link to URLs which redirect elsewhere.",
      "Visitors and crawlers go through an extra redirect hop on the way to the final page.",
      lambda p: chk(p, "has_links_to_redirects"),
      lambda p: describe_links(p["_links"]["redirect_links"], template=p["_template"]["redirect_links"]),
      "has_links_to_redirects"),
    F("redirecting_urls", "Crawled URLs that redirect", "Status codes and redirects", "Low",
      "URLs found through internal links that respond with a redirect.",
      "Crawl effort goes to URLs that don't hold content themselves.",
      lambda p: chk(p, "is_redirect"),
      lambda p: f"{p.get('status_code')} to {p.get('location') or 'another URL'}", "is_redirect"),
    F("canonical_to_broken", "Canonical tags pointing to broken pages", "Indexing and canonicals", "Critical",
      "Pages whose canonical tag names a URL that returns an error.",
      "Search engines are told that the preferred version of the page is a broken URL.",
      lambda p: chk(p, "canonical_to_broken"), lambda p: f"Canonical: {meta(p).get('canonical')}", "canonical_to_broken"),
    F("recursive_canonical", "Canonical loops", "Indexing and canonicals", "Critical",
      "Pages whose canonical points to a page that points back again.",
      "The conflicting signals leave search engines to choose the preferred version themselves.",
      lambda p: chk(p, "recursive_canonical"), lambda p: f"Canonical: {meta(p).get('canonical')}", "recursive_canonical"),
    F("canonical_to_redirect", "Canonical tags pointing to redirects", "Indexing and canonicals", "High",
      "Pages whose canonical tag names a URL that redirects.",
      "The preferred version named in the tag isn't a final page, which weakens the signal.",
      lambda p: chk(p, "canonical_to_redirect"), lambda p: f"Canonical: {meta(p).get('canonical')}", "canonical_to_redirect"),
    F("canonical_chain", "Chained canonical tags", "Indexing and canonicals", "High",
      "Pages whose canonical points to a page that has a different canonical of its own.",
      "Search engines may ignore chained canonical signals.",
      lambda p: chk(p, "canonical_chain"), lambda p: f"Canonical: {meta(p).get('canonical')}", "canonical_chain"),
    F("missing_canonical", "Pages without a canonical tag", "Indexing and canonicals", "Low",
      "Indexable pages that don't declare a canonical URL.",
      "Search engines decide on their own which URL to index when parameters or duplicate versions exist.",
      lambda p: is_html_ok(p) and not meta(p).get("canonical"), lambda p: "No canonical tag"),
    F("orphan", "Orphan pages", "Indexing and canonicals", "Medium",
      "Pages with no internal links pointing to them.",
      "Visitors can't navigate to these pages and they receive no internal link value.",
      lambda p: chk(p, "is_orphan_page"), orphan_evidence, "is_orphan_page"),
    F("link_relation_conflict", "Mixed follow and nofollow internal links", "Indexing and canonicals", "Low",
      "Pages that receive both followed and nofollowed internal links.",
      "The site sends mixed signals about whether these pages deserve link value.",
      lambda p: chk(p, "is_link_relation_conflict"),
      lambda p: ("Nofollowed from " + describe_links(p["_nofollowed_from"], source=True)) if p["_nofollowed_from"]
      else "", "is_link_relation_conflict"),
    F("no_title", "Missing title tags", "Titles and metadata", "Critical",
      "Pages with an empty or missing title tag.",
      "Google writes its own title for these pages in results, and the page topic is less clear to search engines.",
      lambda p: chk(p, "no_title"), lambda p: "No title", "no_title"),
    F("duplicate_title_tag", "More than one title tag", "Titles and metadata", "Medium",
      "Pages that contain two or more title tags.",
      "Search engines may pick the wrong title or disregard both.",
      lambda p: chk(p, "duplicate_title_tag"), title_text, "duplicate_title_tag"),
    F("duplicate_title", "Duplicate titles", "Titles and metadata", "Medium",
      "Pages that share their title with at least one other page.",
      "Pages with identical titles compete with each other and are hard to tell apart in results.",
      lambda p: bool(p.get("duplicate_title")) and p["_dup_title_ok"],
      lambda p: title_text(p) + shared_with(p["_dup_title"])),
    F("title_too_long", "Titles over 65 characters", "Titles and metadata", "Low",
      "Title tags longer than 65 characters.",
      "Google typically truncates long titles in results, so the end of the title may not be seen.",
      lambda p: chk(p, "title_too_long"), title_text, "title_too_long"),
    F("title_too_short", "Titles under 30 characters", "Titles and metadata", "Low",
      "Title tags shorter than 30 characters.",
      "Short titles carry little descriptive wording to match searches.",
      lambda p: chk(p, "title_too_short"), title_text, "title_too_short"),
    F("no_description", "Missing meta descriptions", "Titles and metadata", "Medium",
      "Pages with an empty or missing meta description.",
      "Google builds its own snippet from page text, which may not represent the page well.",
      lambda p: chk(p, "no_description"), lambda p: "No meta description", "no_description"),
    F("duplicate_description", "Duplicate meta descriptions", "Titles and metadata", "Medium",
      "Pages that share their meta description with at least one other page.",
      "Different pages show identical snippets in search results.",
      lambda p: bool(p.get("duplicate_description")) and p["_dup_desc_ok"],
      lambda p: f'"{(meta(p).get("description") or "")[:90]}"' + shared_with(p["_dup_desc"])),
    F("irrelevant_title", "Titles that don't match the page text", "Titles and metadata", "Low",
      "Titles with less than 30% of their words found in the page's text.",
      "The title may not describe what the page actually covers.",
      lambda p: chk(p, "irrelevant_title"), title_text, "irrelevant_title"),
    F("irrelevant_description", "Descriptions that don't match the page text", "Titles and metadata", "Low",
      "Meta descriptions with less than 20% of their words found in the page's text.",
      "The search snippet may not describe what the page actually covers.",
      lambda p: chk(p, "irrelevant_description"), lambda p: f'"{(meta(p).get("description") or "")[:90]}"',
      "irrelevant_description"),
    F("duplicate_meta_tags", "Repeated meta tags", "Titles and metadata", "Low",
      "Pages that declare the same meta tag more than once.",
      "Search engines may read the wrong value.",
      lambda p: chk(p, "duplicate_meta_tags"), lambda p: ", ".join(meta(p).get("duplicate_meta_tags") or []),
      "duplicate_meta_tags"),
    F("no_h1", "Missing H1 headings", "Titles and metadata", "Medium",
      "Pages without an H1 heading.",
      "The main topic of the page is less clear to visitors and search engines.",
      lambda p: chk(p, "no_h1_tag"), lambda p: "No H1", "no_h1_tag"),
    F("multiple_h1", "More than one H1 heading", "Titles and metadata", "Low",
      "Pages with two or more H1 headings.",
      "The page's main heading is ambiguous.",
      lambda p: is_html_ok(p) and len(h1s(p)) > 1, lambda p: " | ".join(h1s(p))[:160]),
    F("duplicate_content", "Duplicate content", "Content", "High",
      "Pages whose content closely matches another crawled page.",
      "Search engines show one version and may filter out the others.",
      lambda p: bool(p.get("duplicate_content")) and p["_dup_content_ok"], duplicate_evidence),
    F("thin_content", "Thin pages", "Content", "Medium",
      "Pages with fewer than 1,024 characters of text.",
      "Pages with little text can be treated as low value and rank poorly.",
      lambda p: chk(p, "low_character_count"),
      lambda p: f"{core.fmt_int(((meta(p).get('content') or {}).get('plain_text_word_count')))} words",
      "low_character_count"),
    F("lorem_ipsum", "Placeholder text (lorem ipsum)", "Content", "High",
      "Pages that contain lorem ipsum placeholder text.",
      "Placeholder copy is visible to visitors and search engines.",
      lambda p: chk(p, "lorem_ipsum"), lambda p: "Lorem ipsum text found in the page", "lorem_ipsum"),
    F("low_readability", "Hard-to-read text", "Content", "Low",
      "Pages scoring below 15 on the Flesch-Kincaid readability test.",
      "The text may be hard for many visitors to read.",
      lambda p: chk(p, "low_readability_rate"), readability_evidence, "low_readability_rate"),
    F("misspelling", "Spelling mistakes", "Content", "Low",
      "Pages where the crawler found spelling mistakes.",
      "Visible errors can reduce visitors' trust.",
      lambda p: chk(p, "has_misspelling"),
      lambda p: ", ".join(w.get("word", "") for w in ((meta(p).get("spell") or {}).get("misspelled") or [])[:8]),
      "has_misspelling"),
    F("broken_links", "Pages with broken links", "Links", "High",
      "Pages that link to URLs returning an error.",
      "Visitors hit dead ends, and link value flows to pages that don't exist.",
      # links that sit in the site template are one site-wide finding instead (Broken links in the site template)
      lambda p: bool(p.get("broken_links")) and (bool(p["_broken"]) or not p["_links"]["broken_links"]),
      lambda p: describe_links(p["_broken"]) or "The crawl's broken link list didn't include this page's links"),
    F("https_to_http_links", "Secure pages linking to http URLs", "Links", "Medium",
      "https pages that link to non-secure http addresses.",
      "Visitors can be moved off the secure version, and browsers may show warnings.",
      lambda p: chk(p, "https_to_http_links"),
      lambda p: describe_links(p["_links"]["http_links"], template=p["_template"]["http_links"]),
      "https_to_http_links"),
    F("no_image_alt", "Images without alt text", "Images", "Medium",
      "Pages with at least one image missing alt text.",
      "Screen reader users miss the image content, and search engines get less context for image search.",
      lambda p: chk(p, "no_image_alt"), alt_evidence, "no_image_alt"),
    F("broken_resources", "Broken images, scripts or stylesheets", "Images", "Medium",
      "Pages where an image, script or stylesheet failed to load.",
      "Parts of the page fail to display or work for visitors.",
      lambda p: bool(p.get("broken_resources")), broken_resource_evidence),
    F("high_loading_time", "Slow pages (over 3 seconds)", "Performance", "Medium",
      "Pages that took more than 3 seconds to load.",
      "Slow pages lose visitors, and page experience is part of how Google ranks pages.",
      lambda p: chk(p, "high_loading_time"),
      lambda p: f"Loaded in {ms((p.get('page_timing') or {}).get('duration_time'))}", "high_loading_time"),
    F("high_waiting_time", "Slow server response (over 1.5 seconds)", "Performance", "Medium",
      "Pages where the server took more than 1.5 seconds to start responding.",
      "A slow first byte delays everything else on the page.",
      lambda p: chk(p, "high_waiting_time"),
      lambda p: f"First byte after {ms((p.get('page_timing') or {}).get('waiting_time'))}", "high_waiting_time"),
    F("huge_page", "Pages over 3 MB", "Performance", "Medium",
      "Pages whose HTML is larger than 3 MB.",
      "Very heavy pages load slowly, especially on mobile connections.",
      lambda p: chk(p, "size_greater_than_3mb"), lambda p: f"{(p.get('size') or 0) / 1024:,.0f} KB",
      "size_greater_than_3mb"),
    F("large_page", "Pages over 1 MB", "Performance", "Medium",
      "Pages whose HTML is larger than 1 MB.",
      "Heavy pages load slowly, especially on mobile connections.",
      lambda p: chk(p, "large_page_size") and not chk(p, "size_greater_than_3mb"),
      lambda p: f"{(p.get('size') or 0) / 1024:,.0f} KB", "large_page_size"),
    F("slow_lcp", "Largest Contentful Paint over 2.5 seconds", "Performance", "Medium",
      "Pages whose main content took more than 2.5 seconds to appear.",
      "Core Web Vitals rate LCP above 2.5 seconds as needing improvement, and above 4 seconds as poor.",
      lambda p: ((p.get("page_timing") or {}).get("largest_contentful_paint") or 0) > 2500,
      lambda p: f"LCP {ms((p.get('page_timing') or {}).get('largest_contentful_paint'))}"),
    F("high_cls", "Layout shift above 0.1", "Performance", "Medium",
      "Pages where content moved around while loading (Cumulative Layout Shift above 0.1).",
      "Core Web Vitals rate CLS above 0.1 as needing improvement, and above 0.25 as poor.",
      lambda p: (meta(p).get("cumulative_layout_shift") or 0) > 0.1,
      lambda p: f"CLS {meta(p).get('cumulative_layout_shift'):.2f}"),
    F("render_blocking", "Render-blocking files", "Performance", "Low",
      "Pages with scripts or stylesheets that block the page from showing until they load.",
      "The page stays blank for longer on slow connections.",
      lambda p: chk(p, "has_render_blocking_resources"),
      lambda p: f"{core.fmt_int(meta(p).get('render_blocking_scripts_count'))} scripts, "
                f"{core.fmt_int(meta(p).get('render_blocking_stylesheets_count'))} stylesheets",
      "has_render_blocking_resources"),
    F("no_compression", "Pages served without compression", "Performance", "Low",
      "Pages sent without gzip or brotli compression.",
      "Uncompressed pages take longer to download.",
      lambda p: chk(p, "no_content_encoding"),
      lambda p: f"Content encoding: {p.get('content_encoding') or 'none'}", "no_content_encoding"),
    F("is_http", "Pages served over http", "Security", "Critical",
      "Pages that load over insecure http instead of https.",
      "Browsers mark these pages as not secure, and Google favours https pages.",
      lambda p: chk(p, "is_http"), lambda p: "Loads over http, not https", "is_http"),
    F("flash", "Flash content", "HTML and URLs", "Medium",
      "Pages with Flash elements.",
      "Modern browsers no longer run Flash, so this content doesn't display.",
      lambda p: chk(p, "flash"), lambda p: "Flash object or embed in the page", "flash"),
    F("no_doctype", "Missing DOCTYPE", "HTML and URLs", "Low",
      "Pages without a DOCTYPE declaration.",
      "Browsers may render the page in quirks mode, which can change how it displays.",
      lambda p: chk(p, "no_doctype"), lambda p: "No DOCTYPE before the page's HTML", "no_doctype"),
    F("deprecated_html", "Deprecated HTML tags", "HTML and URLs", "Low",
      "Pages that use HTML tags that are no longer part of the standard.",
      "Old tags may display inconsistently across browsers.",
      lambda p: chk(p, "deprecated_html_tags"), lambda p: ", ".join(meta(p).get("deprecated_tags") or []),
      "deprecated_html_tags"),
    F("frames", "Frames or iframes", "HTML and URLs", "Low",
      "Pages that use frame, frameset or iframe tags.",
      "Content inside frames may not be credited to the page by search engines.",
      lambda p: chk(p, "frame"), frame_evidence, "frame"),
    F("no_favicon", "Missing favicon", "HTML and URLs", "Low",
      "Pages without a favicon.",
      "Browser tabs and some search results show a generic icon instead of the brand.",
      lambda p: chk(p, "no_favicon"), lambda p: "No favicon found for the page", "no_favicon"),
    F("no_encoding", "Missing character encoding", "HTML and URLs", "Low",
      "Pages that don't declare a character encoding.",
      "Some characters may display incorrectly.",
      lambda p: chk(p, "no_encoding_meta_tag"),
      lambda p: f"Character set declared: {meta(p).get('charset') or 'none'}", "no_encoding_meta_tag"),
    F("url_not_friendly", "Unfriendly URLs", "HTML and URLs", "Low",
      "URLs that are over 120 characters, use parameters or special characters, or don't match the title.",
      "These URLs are harder to read and share, and say less about the page.",
      lambda p: has(p, "seo_friendly_url") and is_html_ok(p) and not chk(p, "seo_friendly_url"),
      lambda p: f"{p.get('url_length') or len(p.get('url') or '')} characters", "seo_friendly_url"),
    F("og_tags", "Pages without Open Graph tags", "Titles and metadata", "Low",
      "Pages missing the Open Graph title, description or image that social networks and chat apps read.",
      "Links shared on Facebook, LinkedIn, WhatsApp or Slack show a plain or wrong preview.",
      lambda p: is_html_ok(p) and bool(og_missing(p)), lambda p: "No " + ", ".join(og_missing(p)),
      applies=lambda r: any("social_media_tags" in meta(p) for p in (r.get("report") or {}).get("pages") or [] if p)),
    F("schema_errors", "Structured data with errors", "Structured data", "Medium",
      "Pages whose schema markup (JSON-LD, Microdata or RDFa) failed DataForSEO's validator: a required value "
      "missing, or a property or type schema.org doesn't define.",
      "Search engines skip markup they can't read, so rich results such as stars, FAQs or business details may not show.",
      lambda p: chk(p, "has_micromarkup_errors"), schema_evidence, "has_micromarkup_errors",
      applies=lambda r: bool(settings_of(r).get("schema"))),
    F("no_schema", "Pages without structured data", "Structured data", "Low",
      "Pages with no schema markup at all (no JSON-LD, Microdata or RDFa).",
      "Search engines get no structured description of the page, which rich results rely on.",
      lambda p: is_html_ok(p) and not chk(p, "has_micromarkup"), lambda p: "No JSON-LD, Microdata or RDFa found",
      "has_micromarkup", applies=lambda r: bool(settings_of(r).get("schema"))),
]


def site_findings(report):
    """Site-wide checks from the crawl summary. Only checks with data are evaluated."""
    summary = report.get("summary") or {}
    info = summary.get("domain_info") or {}
    checks = info.get("checks") or {}
    ssl = info.get("ssl_info") or {}
    metrics = summary.get("page_metrics") or {}
    out = []

    def add(fid, title, severity, what, impact, failed, evidence="", category="Site-wide setup"):
        out.append({"id": fid, "title": title, "category": category, "severity": severity, "what": what,
                    "impact": impact, "failed": failed, "evidence": evidence})

    status = info.get("extended_crawl_status")
    if status is not None:
        add("crawl_blocked", "The crawler couldn't crawl the site normally", "Critical",
            "DataForSEO's crawler reported a problem reaching or reading the start page.",
            "If a crawler can't get in, search engines may struggle in the same way.",
            status != "no_errors",
            f"Crawler status: {str(status).replace('_', ' ')}. {CRAWL_STATUS_WORDS.get(status, '')}".strip())
    if checks.get("start_page_deny_flag") is not None:
        add("start_page_blocked", "The start page refuses crawlers", "Critical",
            "The home page returns 403 Forbidden to crawlers.",
            "Search engines can't read the most important page on the site.",
            bool(checks.get("start_page_deny_flag")))
    if checks.get("ssl") is not None:
        add("no_ssl", "No SSL certificate", "Critical", "The site has no SSL certificate.",
            "Browsers flag the site as not secure and Google favours https sites.",
            not checks.get("ssl"), category="Security")
    if ssl.get("valid_certificate") is not None:
        add("invalid_ssl", "Invalid SSL certificate", "Critical",
            "The SSL certificate is expired, revoked or otherwise invalid.",
            "Browsers show a full-page security warning before the site loads.",
            not ssl.get("valid_certificate"), f"Issued by {ssl.get('certificate_issuer') or 'unknown'}", "Security")
    expires = ssl.get("certificate_expiration_date")
    if expires:
        try:
            when = datetime.strptime(expires[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
            days = (when - datetime.now(timezone.utc)).days
            add("ssl_expiring", "SSL certificate expires within 30 days", "High",
                "The SSL certificate is close to its expiry date.",
                "If it lapses, browsers block visitors with a security warning.",
                days <= 30, f"Expires {when:%d %b %Y} ({days} days)", "Security")
        except ValueError:
            pass
    if checks.get("test_https_redirect") is not None:
        add("no_https_redirect", "http doesn't redirect to https", "High",
            "Visiting the http version of the home page doesn't redirect to https.",
            "Two versions of the site can be indexed, and some visitors land on the insecure one.",
            not checks.get("test_https_redirect"), category="Security")
    if checks.get("test_www_redirect") is not None:
        add("no_www_redirect", "www and non-www both load", "Medium",
            "The www and non-www versions of the domain don't redirect to one version.",
            "Search engines can see two copies of every page, splitting signals between them.",
            not checks.get("test_www_redirect"),
            f"Redirect status code: {info.get('www_redirect_status_code') or 'none'}")
    if checks.get("sitemap") is not None:
        add("no_sitemap", "No XML sitemap found", "Medium", "The crawler didn't find an XML sitemap.",
            "Search engines rely only on links to discover pages, so new or deep pages can be missed.",
            not checks.get("sitemap"), category="Indexing and canonicals")
    if checks.get("robots_txt") is not None:
        add("no_robots", "No robots.txt file", "Medium", "The site has no robots.txt file.",
            "Crawlers get no guidance on what to skip, and the sitemap isn't referenced there.",
            not checks.get("robots_txt"), category="Indexing and canonicals")
    if checks.get("test_page_not_found") is not None:
        add("soft_404", "Missing pages don't return 404", "Medium",
            "When a page doesn't exist, the server answers with something other than a 404 status.",
            "Search engines can index error pages as if they were real content (soft 404s).",
            not checks.get("test_page_not_found"),
            f"Missing pages return status {info.get('page_not_found_status_code') or 'unknown'}",
            "Status codes and redirects")
    if checks.get("test_directory_browsing") is not None:
        add("directory_browsing", "Folder listings are open", "Medium",
            "Some server folders list their files to anyone who visits them.",
            "Internal files can be exposed and crawled.",
            not checks.get("test_directory_browsing"),
            f"Folder pages return status {info.get('directory_browsing_status_code') or 'unknown'}", "Security")
    if checks.get("test_canonicalization") is not None:
        add("ip_canonicalization", "The site loads on its bare IP address", "Low",
            "Visiting the server's IP address doesn't redirect to the domain.",
            "A duplicate copy of the site can be reached on the IP address.",
            not checks.get("test_canonicalization"),
            f"IP address returns status {info.get('canonicalization_status_code') or 'unknown'}")
    if checks.get("test_hidden_server_signature") is not None:
        add("server_signature", "Server software is visible", "Low",
            "The server announces its software name and version to visitors.",
            "Public version details make known vulnerabilities easier to target.",
            not checks.get("test_hidden_server_signature"), f"Server: {info.get('server') or 'unknown'}", "Security")
    if checks.get("http2") is not None:
        add("no_http2", "Not using HTTP/2", "Low", "The server doesn't use the HTTP/2 protocol.",
            "Pages with many files load slower than they could over HTTP/2.",
            not checks.get("http2"), category="Performance")
    loops = metrics.get("redirect_loop")
    if loops is not None:
        add("redirect_loop", "Redirect loops", "Critical", "Redirects that eventually point back to where they started.",
            "Browsers and crawlers never reach a final page.",
            bool(loops), f"{core.fmt_int(loops)} loops", "Status codes and redirects")
    return out


def lighthouse_summary(lh):
    if not lh:
        return None
    cats = lh.get("categories") or {}
    audits = lh.get("audits") or {}

    def score(key):
        val = (cats.get(key) or {}).get("score")
        return None if val is None else round(float(val) * 100)

    def num(key):
        return (audits.get(key) or {}).get("numericValue")

    return {
        "url": lh.get("finalUrl") or lh.get("requestedUrl"),
        "scores": {"Performance": score("performance"), "Accessibility": score("accessibility"),
                   "Best practices": score("best-practices"), "SEO": score("seo")},
        "lcp": num("largest-contentful-paint"), "cls": num("cumulative-layout-shift"),
        "tbt": num("total-blocking-time"), "fcp": num("first-contentful-paint"), "si": num("speed-index"),
    }


def lighthouse_findings(lh_sum):
    if not lh_sum:
        return []
    out = []
    url = lh_sum.get("url") or "Home page"
    perf = lh_sum["scores"].get("Performance")

    def add(fid, title, severity, what, impact, evidence):
        out.append({"id": fid, "title": title, "category": "Performance", "severity": severity, "what": what,
                    "impact": impact, "failed": True, "evidence": evidence, "url": url})

    if perf is not None and perf < 90:
        add("lh_performance", f"Home page mobile performance score is {perf}", "Medium",
            "Google Lighthouse rated the home page's mobile performance below 90 out of 100.",
            "Lighthouse rates 0 to 49 as poor and 50 to 89 as needing improvement.", f"Score {perf} out of 100")
    lcp = lh_sum.get("lcp")
    if lcp and lcp > 2500:
        add("lh_lcp", "Home page Largest Contentful Paint is slow on mobile", "Medium",
            "The home page's main content took more than 2.5 seconds to appear on a simulated mobile connection.",
            "Core Web Vitals rate LCP above 2.5 seconds as needing improvement, and above 4 seconds as poor.",
            f"LCP {lcp / 1000:.1f} s")
    cls = lh_sum.get("cls")
    if cls is not None and cls > 0.1:
        add("lh_cls", "Home page layout shifts while loading", "Medium",
            "Content on the home page moved around while it loaded.",
            "Core Web Vitals rate CLS above 0.1 as needing improvement, and above 0.25 as poor.", f"CLS {cls:.2f}")
    tbt = lh_sum.get("tbt")
    if tbt and tbt > 200:
        add("lh_tbt", "Home page is slow to respond to taps on mobile", "Medium",
            "The main thread was blocked long enough to delay responses to taps and clicks.",
            "Total Blocking Time is Lighthouse's lab stand-in for Interaction to Next Paint, a Core Web Vital.",
            f"Total Blocking Time {tbt:,.0f} ms")
    return out


def template_finding(ctx, home):
    """Broken links that sit in the site template (on half the crawled pages or more): one finding, counted once."""
    rows = []
    for target, row in sorted(link_targets([link for link in ctx["links"]["broken_links"]
                                            if target_of(link) in ctx["template"]["broken_links"]]).items()):
        anchors = ", ".join(sorted(row["anchors"])[:2])
        rows.append({"URL": target, "Evidence": f"Status {row['status'] or 'error'}, {anchors}, linked from "
                                                f"{core.fmt_int(len(row['pages']))} of {core.fmt_int(ctx['html_count'])} "
                                                f"crawled pages{post_id_hint(target)}"})
    return {"id": "template_broken_links", "title": "Broken links in the site template", "category": "Links",
            "severity": "High",
            "what": "Links on most pages, in the shared header, menu or footer, that point to URLs returning an error.",
            "impact": "Visitors meet the same dead end on almost every page. Because the link sits in the shared "
                      "template, it counts once in the health score, against the home page.",
            "affected": rows, "site": True, "hurts": [home]}


def sitemap_findings(record, ctx):
    """Sitemap against crawl: listed URLs that don't return 200, are kept out of search or weren't reached, and
    indexable pages missing from it. Empty when the sitemap wasn't read."""
    sitemap = (record.get("report") or {}).get("sitemap") or {}
    listed = [u for u in sitemap.get("urls") or [] if not excluded(u, ctx["view"]["exclude"])]
    if not listed:
        return []
    crawled = {norm_url(p.get("url")): p for p in ctx["pages"]}
    in_map = {norm_url(u) for u in listed}
    hosts = {re.match(r"^[a-z]+:/+([^/?]+)", u, re.I).group(1).lower() for u in crawled if re.match(r"^[a-z]+:/+", u)}
    errors, kept_out, unreached = [], [], []
    for url in listed:
        key = norm_url(url)
        page = crawled.get(key)
        if key in ctx["not_indexed"]:
            kept_out.append({"URL": url, "Evidence": f"In the sitemap, {ctx['not_indexed'][key]}"})
        elif page and (page.get("status_code") or 0) != 200:
            moved = f", redirects to {page['location']}" if page.get("location") else ""
            errors.append({"URL": url, "Evidence": f"Status {page.get('status_code') or 'none'}{moved}"})
        elif page and canonical_elsewhere(page):
            kept_out.append({"URL": url, "Evidence": f"In the sitemap, canonical points to {meta(page).get('canonical')}"})
        elif not page:
            host = re.match(r"^[a-z]+:/+([^/?]+)", key, re.I)
            other = host and hosts and host.group(1).lower() not in hosts
            unreached.append({"URL": url, "Evidence": "Listed in the sitemap, on a different host from the crawled "
                                                      "pages" if other else "Listed in the sitemap, not reached"})
    missing = [{"URL": p.get("url"), "Evidence": "Found through links only"} for p in ctx["pages"]
               if is_html_ok(p) and norm_url(p.get("url")) not in in_map and norm_url(p.get("url")) not in ctx["not_indexed"]
               and not canonical_elsewhere(p) and p.get("url") not in ctx["skip"]]
    cat = "Indexing and canonicals"
    out = [
        {"id": "sitemap_errors", "title": "Sitemap URLs that don't return 200", "category": cat, "severity": "Medium",
         "what": "Addresses listed in the XML sitemap that answered with a redirect or an error when crawled.",
         "impact": "A sitemap is read as a list of final, working pages. Redirects and errors in it waste crawl "
                   "effort and weaken the signal.", "affected": errors},
        {"id": "sitemap_noindex", "title": "Sitemap URLs kept out of search", "category": cat, "severity": "Medium",
         "what": "Addresses in the XML sitemap that are noindex, blocked by robots.txt or canonicalised to another URL.",
         "impact": "The sitemap asks search engines to index pages that the pages themselves keep out: a mixed signal.",
         "affected": kept_out},
        {"id": "not_in_sitemap", "title": "Indexable pages missing from the sitemap", "category": cat, "severity": "Low",
         "what": "Crawled pages that can be indexed but aren't listed in the XML sitemap.",
         "impact": "Search engines find these pages only through links, so new or deep pages can be found later.",
         "affected": missing},
    ]
    stop = ((record.get("report") or {}).get("summary") or {}).get("crawl_stop_reason")
    if stop != "limit_exceeded":  # when the page limit ended the crawl, unreached pages are expected
        out.append({"id": "sitemap_not_crawled", "title": "Sitemap URLs the crawl didn't reach", "category": cat,
                    "severity": "Low", "what": "Addresses in the XML sitemap that the crawler never reached.",
                    "impact": "Pages the site itself lists weren't checked. They may sit on another host, behind a "
                              "block, or have no links pointing to them.", "affected": unreached})
    return out


def hreflang_findings(ctx):
    """Language annotations (rel=alternate hreflang): invalid codes, targets that don't return 200, and pairs that
    aren't confirmed from both sides. Empty when the site has none."""
    links = ctx["links"]["hreflang_links"]
    if not links:
        return []
    pairs = {(norm_url(link.get("link_from")), norm_url(target_of(link))) for link in links}
    checked = {norm_url(p.get("url")) for p in ctx["pages"] if is_html_ok(p)}
    invalid, broken, one_way = {}, {}, {}
    for link in links:
        source, target = link.get("link_from"), target_of(link)
        code = link.get("hreflang") or "no code"
        if link.get("is_valid_hreflang") is False:
            invalid.setdefault(source, []).append(f"“{code}” for {target}")
        status = link.get("page_to_status_code")
        if status and status != 200:
            broken.setdefault(source, []).append(f"{target} ({status}, {code})")
        a, b = norm_url(source), norm_url(target)
        if a != b and b in checked and (b, a) not in pairs:
            one_way.setdefault(source, []).append(f"{target} ({code}) doesn't link back")

    def rows(found):
        return [{"URL": url, "Evidence": "; ".join(items[:3]) + (f"; and {len(items) - 3} more" if len(items) > 3 else "")}
                for url, items in found.items()]

    cat = "Indexing and canonicals"
    return [
        {"id": "hreflang_invalid", "title": "Invalid hreflang codes", "category": cat, "severity": "Medium",
         "what": "hreflang annotations whose language or region code isn't valid.",
         "impact": "Search engines ignore annotations they can't read, so the wrong language version can show.",
         "affected": rows(invalid)},
        {"id": "hreflang_broken", "title": "hreflang pointing to redirects or errors", "category": cat,
         "severity": "Medium", "what": "hreflang annotations naming a URL that redirects or returns an error.",
         "impact": "Search engines skip alternates that aren't working pages.", "affected": rows(broken)},
        {"id": "hreflang_no_return", "title": "hreflang without a return link", "category": cat, "severity": "Medium",
         "what": "Pages naming an alternate language version that doesn't name them back.",
         "impact": "Google ignores hreflang pairs that aren't confirmed from both pages.", "affected": rows(one_way)},
    ]


def build_findings(record):
    """Every finding with its affected URLs and evidence, plus the checks that passed."""
    report = record.get("report") or {}
    settings = settings_of(record)
    ctx = context(record)
    pages = [annotate(p, ctx) for p in ctx["pages"]]
    findings, passed = [], []
    resources_loaded = bool(CRAWL_MODES.get(settings.get("mode"), CRAWL_MODES["Standard"])["params"].get("load_resources"))
    unmeasured = timings_unmeasured(ctx["pages"])
    for spec in PAGE_FINDINGS:
        if spec["id"] == "broken_resources" and not resources_loaded:
            continue
        if spec["id"] in ("high_loading_time", "high_waiting_time") and unmeasured:
            continue  # the server's response time wasn't measured, so slow pages can't be told apart
        if spec["id"] in ("slow_lcp", "high_cls") and settings.get("mode") != "Browser rendering":
            continue
        if spec["id"] == "misspelling" and not settings.get("spell"):
            continue
        if spec["requires"] and not any(has(p, spec["requires"]) for p in pages):
            continue
        if spec["applies"] and not spec["applies"](record):
            continue
        affected = []
        for p in pages:
            if spec["id"] in CONTENT_CHECKS and p["_skip"]:
                continue
            try:
                if spec["test"](p):
                    affected.append({"URL": p.get("url"), "Evidence": spec["evidence"](p) or ""})
            except (TypeError, ValueError, AttributeError, KeyError):
                continue
        entry = {k: spec[k] for k in ("id", "title", "category", "severity", "what", "impact")}
        entry["affected"] = affected
        (findings if affected else passed).append(entry)
    home = home_url(record, ctx["pages"])
    extra = [template_finding(ctx, home)] + sitemap_findings(record, ctx) + hreflang_findings(ctx)
    for entry in extra:
        (findings if entry["affected"] else passed).append(entry)
    for item in site_findings(report):
        entry = {k: item[k] for k in ("id", "title", "category", "severity", "what", "impact")}
        entry["affected"] = [{"URL": home, "Evidence": item.get("evidence") or ""}] if item["failed"] else []
        entry["site"] = True
        (findings if item["failed"] else passed).append(entry)
    for item in lighthouse_findings(lighthouse_summary(report.get("lighthouse"))):
        entry = {k: item[k] for k in ("id", "title", "category", "severity", "what", "impact")}
        entry["affected"] = [{"URL": item["url"], "Evidence": item["evidence"]}]
        entry["site"] = True
        findings.append(entry)
    findings.sort(key=lambda f: (SEVERITY_ORDER.index(f["severity"]), -len(f["affected"])))
    return findings, passed


def score(findings):
    """Intrycks rule, used for category grades: 100 minus 15/8/3/1 per finding, floor 0."""
    return max(0, 100 - sum(SEVERITY_WEIGHT[f["severity"]] for f in findings))


def page_health(findings, pages):
    """(healthy pages, crawled pages). A page is healthy when no Critical or High finding lists it.
    Site-wide Critical or High findings count against the home page."""
    urls = {p.get("url") for p in pages if p and p.get("url")}
    hurt = set()
    for f in findings:
        if f["severity"] in ("Critical", "High"):
            hurt |= set(f.get("hurts") or [a["URL"] for a in f["affected"]])
    return len(urls) - len(hurt & urls), len(urls)


def health(findings, pages):
    """Health score, 0 to 100: the share of crawled pages with no Critical or High finding. None if nothing was crawled."""
    healthy, total = page_health(findings, pages)
    return round(100 * healthy / total) if total else None


def grade(value):
    for cutoff, letter in ((90, "A"), (80, "B"), (70, "C"), (60, "D")):
        if value >= cutoff:
            return letter
    return "F"


# Grade badges: a soft tint with the letter in a dark shade of the same colour
GRADE_STYLE = ui.GRADE_STYLE


def grade_style(letter):
    background, text = GRADE_STYLE[letter]
    return f"background:{background};color:{text}"


CATEGORIES = ["Site-wide setup", "Status codes and redirects", "Indexing and canonicals", "Titles and metadata",
              "Content", "Links", "Images", "Structured data", "Performance", "Security", "HTML and URLs"]


def category_scores(findings, passed):
    out = []
    for cat in CATEGORIES:
        in_cat = [f for f in findings if f["category"] == cat]
        evaluated = in_cat or [f for f in passed if f["category"] == cat]
        if not evaluated:
            continue
        value = score(in_cat)
        out.append({"Category": cat, "Score": value, "Grade": grade(value), "Findings": len(in_cat)})
    return out


def needs_confirmation(record):
    report = record.get("report") or {}
    settings = (record.get("extra") or {}).get("settings") or {}
    summary = report.get("summary") or {}
    items = []
    if summary.get("crawl_stop_reason") == "limit_exceeded":
        items.append(("Pages beyond the crawl limit",
                      f"The crawl stopped at the {settings.get('pages')}-page limit, so the site has more pages "
                      "that weren't checked."))
    if summary.get("crawl_stop_reason") == "force_stopped":
        items.append(("Crawl stopped early", "The crawl was stopped by hand, so not every page was checked."))
    view = view_of(record)
    blocked = [i for i in report.get("non_indexable") or [] if i and not excluded(i.get("url"), view["exclude"])]
    if blocked:
        items.append(("Pages kept out of search",
                      f"{len(blocked)} URLs are blocked by robots.txt, a noindex tag or a header. These are often "
                      "intentional (thank-you pages, filters, admin areas). The list is in the Indexing and links tab."))
    ctx = context(record)
    if ctx["skip"]:
        kinds = {}
        for reason in ctx["skip"].values():
            kind = "kept out of search" if reason.startswith("Kept out") else reason.lower()
            kinds[kind] = kinds.get(kind, 0) + 1
        listed = ", ".join(f"{n} {k}" for k, n in sorted(kinds.items(), key=lambda x: -x[1]))
        items.append(("Pages left out of the content checks",
                      f"{len(ctx['skip'])} pages aren't checked for titles, descriptions, headings, thin or duplicate "
                      f"content: {listed}. Change this under Leave out of this report."))
    left_out = len([p for p in report.get("pages") or [] if p]) - len(ctx["pages"])
    if left_out:
        items.append(("Pages left out by your patterns",
                      f"{left_out} crawled pages match {', '.join(view['exclude'])} and aren't in this report."))
    if settings.get("agent") and AGENTS.get(settings.get("agent")):
        items.append(("Crawled as Googlebot",
                      f"The crawler identified itself as {settings['agent']}. Some sites and firewalls block "
                      "crawlers that say they're Googlebot but don't come from Google."))
    if settings.get("mode") != "Browser rendering" and not settings.get("lighthouse"):
        items.append(("Core Web Vitals not measured",
                      "LCP and CLS need Browser rendering mode or the Lighthouse option."))
    if not CRAWL_MODES.get(settings.get("mode"), CRAWL_MODES["Standard"])["params"].get("load_resources"):
        items.append(("Images, scripts and stylesheets not loaded",
                      "Broken images and heavy files are only checked in With resources or Browser rendering mode."))
    if timings_unmeasured(ctx["pages"]):
        items.append(("Server response time not measured",
                      "DataForSEO returned 0 for time to first byte on every page of this crawl (it does this in "
                      "With resources crawls). First byte isn't shown, load times leave out the server's response, "
                      "and the slow page and slow server checks didn't run. JavaScript and Browser rendering crawls "
                      "measure both."))
    if not settings.get("schema"):
        items.append(("Structured data not validated", "Turn on Check structured data to include schema markup."))
    if not settings.get("sitemap"):
        items.append(("Orphan pages", "Orphan detection is most complete when the crawl also reads the sitemap."))
    sitemap = report.get("sitemap")
    if sitemap and sitemap.get("problem"):
        items.append(("Sitemap not read", sitemap["problem"]))
    elif sitemap and summary.get("crawl_stop_reason") == "limit_exceeded":
        crawled = {norm_url(p.get("url")) for p in ctx["pages"]}
        unreached = len([u for u in sitemap.get("urls") or [] if norm_url(u) not in crawled])
        if unreached:
            items.append(("Sitemap pages beyond the crawl limit",
                          f"{core.fmt_int(unreached)} of the sitemap's {core.fmt_int(len(sitemap.get('urls') or []))} "
                          "URLs weren't crawled before the page limit. The list is in the Sitemap section of the "
                          "Indexing and links tab."))
    if not ctx["links"]["hreflang_links"] and "hreflang_links" in report:
        items.append(("No hreflang annotations", "No page names a language or region version, which is expected "
                                                 "for a site in one language."))
    if needs_details(record):
        items.append(("Evidence details not loaded", "Load them from the note above the findings. It's free."))
    for note in report.get("notes") or []:
        items.append(("Data that didn't load", note))
    return items


def timings_unmeasured(pages):
    """True when DataForSEO returned 0 for the first byte of every page (its With resources crawls do this)."""
    waits = [(p.get("page_timing") or {}).get("waiting_time") for p in pages if is_html_ok(p)]
    waits = [w for w in waits if w is not None]
    return bool(waits) and not any(waits)


# ---------------------------------------------------------------------------
# Comparing two crawls of a site
# ---------------------------------------------------------------------------

def renders_js(record):
    return bool(CRAWL_MODES.get(settings_of(record).get("mode"), CRAWL_MODES["Standard"])["params"]
                .get("enable_javascript"))


def compare(old, new):
    """Issues in the newer crawl that are new, fixed or still open since the older one, by finding and URL.
    A finding the newer crawl didn't check (another mode or setting) is "not checked", not fixed."""
    old_findings, _ = build_findings(old)
    new_findings, new_passed = build_findings(new)
    checked = {f["id"] for f in new_findings + new_passed}
    rows, summary = [], {}

    def issues(findings):
        return {(f["id"], a["URL"]): (f, a) for f in findings for a in f["affected"]}

    before, after = issues(old_findings), issues(new_findings)
    for key in sorted(set(before) | set(after), key=lambda k: (k[0], str(k[1]))):
        f, a = after.get(key) or before[key]
        if key in after and key in before:
            change = "Still open"
        elif key in after:
            change = "New"
        else:
            change = "Fixed" if key[0] in checked else "Not checked"
        rows.append({"Change": change, "Severity": f["severity"], "Finding": f["title"], "URL": a["URL"],
                     "Evidence": a.get("Evidence") or ""})
        counts = summary.setdefault(f["id"], {"Finding": f["title"], "Severity": f["severity"], "New": 0, "Fixed": 0,
                                              "Still open": 0, "Not checked": 0})
        counts[change] += 1
    order = {"New": 0, "Still open": 1, "Fixed": 2, "Not checked": 3}
    rows.sort(key=lambda r: (order[r["Change"]], SEVERITY_ORDER.index(r["Severity"]), r["Finding"], str(r["URL"])))
    by_finding = sorted(summary.values(), key=lambda s: (SEVERITY_ORDER.index(s["Severity"]), s["Finding"]))
    old_pages, new_pages = report_pages(old), report_pages(new)
    old_urls, new_urls = {norm_url(p.get("url")) for p in old_pages}, {norm_url(p.get("url")) for p in new_pages}
    return {"rows": rows, "by_finding": by_finding,
            "health": (health(old_findings, old_pages), health(new_findings, new_pages)),
            "pages": (len(old_pages), len(new_pages)),
            "only_new": sorted(p.get("url") for p in new_pages if norm_url(p.get("url")) not in old_urls),
            "only_old": sorted(p.get("url") for p in old_pages if norm_url(p.get("url")) not in new_urls)}


def squash(text):
    return " ".join(str(text or "").split()).casefold()


RENDER_WORDS_SHARE = 1.3  # rendered text this much longer than the raw HTML's (and 50 words or more)
RENDER_LINKS_MORE = 5     # and this many more internal links


def render_diff(raw, rendered):
    """What only exists after JavaScript runs: pages crawled with and without JavaScript, compared field by field.
    raw is the crawl without JavaScript, rendered the one with it."""
    before = {norm_url(p.get("url")): p for p in report_pages(raw) if is_html_ok(p)}
    rows = []
    for page in report_pages(rendered):
        if not is_html_ok(page):
            continue
        old = before.get(norm_url(page.get("url")))
        if not old:
            continue
        url = page.get("url")

        def add(what, without, with_js):
            rows.append({"URL": url, "What differs": what, "Without JavaScript": without, "With JavaScript": with_js})

        words_raw = (meta(old).get("content") or {}).get("plain_text_word_count") or 0
        words_js = (meta(page).get("content") or {}).get("plain_text_word_count") or 0
        if words_js >= 50 + words_raw and words_js >= RENDER_WORDS_SHARE * words_raw:
            add("Text only after JavaScript", f"{core.fmt_int(words_raw)} words", f"{core.fmt_int(words_js)} words")
        links_raw = meta(old).get("internal_links_count") or 0
        links_js = meta(page).get("internal_links_count") or 0
        if links_js - links_raw >= RENDER_LINKS_MORE:
            add("Links only after JavaScript", f"{core.fmt_int(links_raw)} internal links",
                f"{core.fmt_int(links_js)} internal links")
        for label, value in (("Canonical", lambda p: meta(p).get("canonical")), ("Title", lambda p: meta(p).get("title")),
                             ("H1", lambda p: " | ".join(h1s(p))),
                             ("Meta description", lambda p: meta(p).get("description"))):
            if squash(value(old)) != squash(value(page)):
                add(f"{label} changes with JavaScript", value(old) or "none", value(page) or "none")
    raw_urls = {norm_url(p.get("url")) for p in report_pages(raw)}
    found_later = sorted(p.get("url") for p in report_pages(rendered) if norm_url(p.get("url")) not in raw_urls)
    return {"rows": rows, "only_rendered": found_later}
