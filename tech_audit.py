"""Technical audit: crawl a site with DataForSEO's On-Page API and turn the results into findings.

House rules (Intrycks): findings identify, they don't prescribe. The health score is the share of crawled pages
with no Critical or High finding, the way Ahrefs scores site health. Category grades start at 100 and each finding
deducts by severity: Critical 15, High 8, Medium 3, Low 1.
"""

from datetime import datetime, timezone

import streamlit as st

import core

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
SEVERITY_COLOR = {"Critical": "#B91C1C", "High": "#C2410C", "Medium": "#B45309", "Low": "#475569"}
SEVERITY_TINT = {"Critical": "#FEE2E2", "High": "#FFEDD5", "Medium": "#FEF3C7", "Low": "#F1F5F9"}
OWNERS = ["Unassigned", "ZunNurain", "Alaina", "TJ", "Bob", "Developer", "Client"]


def estimate(pages, mode, lighthouse):
    return pages * CRAWL_MODES[mode]["price"] + (LIGHTHOUSE_PRICE if lighthouse else 0)


def host_for(record):
    return record.get("host") or (core.LIVE_HOST if record.get("mode") == "live" else core.SANDBOX_HOST)


# ---------------------------------------------------------------------------
# Crawl lifecycle
# ---------------------------------------------------------------------------

def start_crawl(target, settings):
    domain = core.clean_domain(target)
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
        "cost": float(out["cost"] or 0),
        "task_id": out["task_id"],
        "status": "crawling",
        "extra": {"domain": domain, "settings": settings,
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
    broken_links = _try(lambda: items(get("/v3/on_page/links",
                                          [{"id": tid, "limit": 1000, "filters": ["is_broken", "=", True]}])),
                        notes, "Broken links")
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
        "broken_links": broken_links or [],
        "lighthouse": lighthouse,
        "notes": notes,
        "fetched": datetime.now().isoformat(timespec="seconds"),
    }
    record["status"] = "finished"
    if record.get("mode") == "live":
        core.save_record(record)
    return record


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
    t = meta(page).get("title")
    return f'"{t}" ({meta(page).get("title_length") or len(t or "")} chars)' if t else "No title"


def ms(value):
    return "n/a" if value is None else f"{float(value) / 1000:.1f} s"


def h1s(page):
    return [h for h in ((meta(page).get("htags") or {}).get("h1") or []) if h]


def is_html_ok(page):
    return (page.get("resource_type") in (None, "html")) and (page.get("status_code") or 0) == 200


def F(fid, title, category, severity, what, impact, test, evidence=None, requires=None):
    return {"id": fid, "title": title, "category": category, "severity": severity, "what": what, "impact": impact,
            "test": test, "evidence": evidence or (lambda p: ""), "requires": requires}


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
      lambda p: chk(p, "has_meta_refresh_redirect"), None, "has_meta_refresh_redirect"),
    F("links_to_redirects", "Internal links to redirecting URLs", "Status codes and redirects", "Low",
      "Pages that link to URLs which redirect elsewhere.",
      "Visitors and crawlers go through an extra redirect hop on the way to the final page.",
      lambda p: chk(p, "has_links_to_redirects"), None, "has_links_to_redirects"),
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
      lambda p: chk(p, "is_orphan_page"), None, "is_orphan_page"),
    F("link_relation_conflict", "Mixed follow and nofollow internal links", "Indexing and canonicals", "Low",
      "Pages that receive both followed and nofollowed internal links.",
      "The site sends mixed signals about whether these pages deserve link value.",
      lambda p: chk(p, "is_link_relation_conflict"), None, "is_link_relation_conflict"),
    F("no_title", "Missing title tags", "Titles and metadata", "Critical",
      "Pages with an empty or missing title tag.",
      "Google writes its own title for these pages in results, and the page topic is less clear to search engines.",
      lambda p: chk(p, "no_title"), lambda p: "No title", "no_title"),
    F("duplicate_title_tag", "More than one title tag", "Titles and metadata", "High",
      "Pages that contain two or more title tags.",
      "Search engines may pick the wrong title or disregard both.",
      lambda p: chk(p, "duplicate_title_tag"), title_text, "duplicate_title_tag"),
    F("duplicate_title", "Duplicate titles", "Titles and metadata", "High",
      "Pages that share their title with at least one other page.",
      "Pages with identical titles compete with each other and are hard to tell apart in results.",
      lambda p: bool(p.get("duplicate_title")), title_text),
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
      lambda p: bool(p.get("duplicate_description")),
      lambda p: f'"{(meta(p).get("description") or "")[:90]}"'),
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
      lambda p: bool(p.get("duplicate_content")), None),
    F("thin_content", "Thin pages", "Content", "Medium",
      "Pages with fewer than 1,024 characters of text.",
      "Pages with little text can be treated as low value and rank poorly.",
      lambda p: chk(p, "low_character_count"),
      lambda p: f"{core.fmt_int(((meta(p).get('content') or {}).get('plain_text_word_count')))} words",
      "low_character_count"),
    F("lorem_ipsum", "Placeholder text (lorem ipsum)", "Content", "High",
      "Pages that contain lorem ipsum placeholder text.",
      "Placeholder copy is visible to visitors and search engines.",
      lambda p: chk(p, "lorem_ipsum"), None, "lorem_ipsum"),
    F("low_readability", "Hard-to-read text", "Content", "Low",
      "Pages scoring below 15 on the Flesch-Kincaid readability test.",
      "The text may be hard for many visitors to read.",
      lambda p: chk(p, "low_readability_rate"), None, "low_readability_rate"),
    F("misspelling", "Spelling mistakes", "Content", "Low",
      "Pages where the crawler found spelling mistakes.",
      "Visible errors can reduce visitors' trust.",
      lambda p: chk(p, "has_misspelling"),
      lambda p: ", ".join(w.get("word", "") for w in ((meta(p).get("spell") or {}).get("misspelled") or [])[:8]),
      "has_misspelling"),
    F("broken_links", "Pages with broken links", "Links", "High",
      "Pages that link to URLs returning an error.",
      "Visitors hit dead ends, and link value flows to pages that don't exist.",
      lambda p: bool(p.get("broken_links")), None),
    F("https_to_http_links", "Secure pages linking to http URLs", "Links", "Medium",
      "https pages that link to non-secure http addresses.",
      "Visitors can be moved off the secure version, and browsers may show warnings.",
      lambda p: chk(p, "https_to_http_links"), None, "https_to_http_links"),
    F("no_image_alt", "Images without alt text", "Images", "Medium",
      "Pages with at least one image missing alt text.",
      "Screen reader users miss the image content, and search engines get less context for image search.",
      lambda p: chk(p, "no_image_alt"), lambda p: f"{core.fmt_int(meta(p).get('images_count'))} images on the page",
      "no_image_alt"),
    F("broken_resources", "Broken images, scripts or stylesheets", "Images", "Medium",
      "Pages where an image, script or stylesheet failed to load.",
      "Parts of the page fail to display or work for visitors.",
      lambda p: bool(p.get("broken_resources")), None),
    F("high_loading_time", "Slow pages (over 3 seconds)", "Performance", "High",
      "Pages that took more than 3 seconds to load.",
      "Slow pages lose visitors, and page experience is part of how Google ranks pages.",
      lambda p: chk(p, "high_loading_time"),
      lambda p: f"Loaded in {ms((p.get('page_timing') or {}).get('duration_time'))}", "high_loading_time"),
    F("high_waiting_time", "Slow server response (over 1.5 seconds)", "Performance", "Medium",
      "Pages where the server took more than 1.5 seconds to start responding.",
      "A slow first byte delays everything else on the page.",
      lambda p: chk(p, "high_waiting_time"),
      lambda p: f"First byte after {ms((p.get('page_timing') or {}).get('waiting_time'))}", "high_waiting_time"),
    F("huge_page", "Pages over 3 MB", "Performance", "High",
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
      lambda p: chk(p, "no_content_encoding"), None, "no_content_encoding"),
    F("is_http", "Pages served over http", "Security", "Critical",
      "Pages that load over insecure http instead of https.",
      "Browsers mark these pages as not secure, and Google favours https pages.",
      lambda p: chk(p, "is_http"), None, "is_http"),
    F("flash", "Flash content", "HTML and URLs", "Medium",
      "Pages with Flash elements.",
      "Modern browsers no longer run Flash, so this content doesn't display.",
      lambda p: chk(p, "flash"), None, "flash"),
    F("no_doctype", "Missing DOCTYPE", "HTML and URLs", "Low",
      "Pages without a DOCTYPE declaration.",
      "Browsers may render the page in quirks mode, which can change how it displays.",
      lambda p: chk(p, "no_doctype"), None, "no_doctype"),
    F("deprecated_html", "Deprecated HTML tags", "HTML and URLs", "Low",
      "Pages that use HTML tags that are no longer part of the standard.",
      "Old tags may display inconsistently across browsers.",
      lambda p: chk(p, "deprecated_html_tags"), lambda p: ", ".join(meta(p).get("deprecated_tags") or []),
      "deprecated_html_tags"),
    F("frames", "Frames or iframes", "HTML and URLs", "Low",
      "Pages that use frame, frameset or iframe tags.",
      "Content inside frames may not be credited to the page by search engines.",
      lambda p: chk(p, "frame"), None, "frame"),
    F("no_favicon", "Missing favicon", "HTML and URLs", "Low",
      "Pages without a favicon.",
      "Browser tabs and some search results show a generic icon instead of the brand.",
      lambda p: chk(p, "no_favicon"), None, "no_favicon"),
    F("no_encoding", "Missing character encoding", "HTML and URLs", "Low",
      "Pages that don't declare a character encoding.",
      "Some characters may display incorrectly.",
      lambda p: chk(p, "no_encoding_meta_tag"), None, "no_encoding_meta_tag"),
    F("url_not_friendly", "Unfriendly URLs", "HTML and URLs", "Low",
      "URLs that are over 120 characters, use parameters or special characters, or don't match the title.",
      "These URLs are harder to read and share, and say less about the page.",
      lambda p: has(p, "seo_friendly_url") and is_html_ok(p) and not chk(p, "seo_friendly_url"),
      lambda p: f"{p.get('url_length') or len(p.get('url') or '')} characters", "seo_friendly_url"),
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
            status != "no_errors", f"Crawler status: {str(status).replace('_', ' ')}")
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
        add("lh_performance", f"Home page mobile performance score is {perf}", "High" if perf < 50 else "Medium",
            "Google Lighthouse rated the home page's mobile performance below 90 out of 100.",
            "Lighthouse rates 0 to 49 as poor and 50 to 89 as needing improvement.", f"Score {perf} out of 100")
    lcp = lh_sum.get("lcp")
    if lcp and lcp > 2500:
        add("lh_lcp", "Home page Largest Contentful Paint is slow on mobile", "High" if lcp > 4000 else "Medium",
            "The home page's main content took more than 2.5 seconds to appear on a simulated mobile connection.",
            "Core Web Vitals rate LCP above 2.5 seconds as needing improvement, and above 4 seconds as poor.",
            f"LCP {lcp / 1000:.1f} s")
    cls = lh_sum.get("cls")
    if cls is not None and cls > 0.1:
        add("lh_cls", "Home page layout shifts while loading", "High" if cls > 0.25 else "Medium",
            "Content on the home page moved around while it loaded.",
            "Core Web Vitals rate CLS above 0.1 as needing improvement, and above 0.25 as poor.", f"CLS {cls:.2f}")
    tbt = lh_sum.get("tbt")
    if tbt and tbt > 200:
        add("lh_tbt", "Home page is slow to respond to taps on mobile", "High" if tbt > 600 else "Medium",
            "The main thread was blocked long enough to delay responses to taps and clicks.",
            "Total Blocking Time is Lighthouse's lab stand-in for Interaction to Next Paint, a Core Web Vital.",
            f"Total Blocking Time {tbt:,.0f} ms")
    return out


def build_findings(record):
    """Every finding with its affected URLs and evidence, plus the checks that passed."""
    report = record.get("report") or {}
    settings = (record.get("extra") or {}).get("settings") or {}
    pages = [p for p in (report.get("pages") or []) if p]
    findings, passed = [], []
    resources_loaded = bool(CRAWL_MODES.get(settings.get("mode"), CRAWL_MODES["Standard"])["params"].get("load_resources"))
    for spec in PAGE_FINDINGS:
        if spec["id"] == "broken_resources" and not resources_loaded:
            continue
        if spec["id"] in ("slow_lcp", "high_cls") and settings.get("mode") != "Browser rendering":
            continue
        if spec["id"] == "misspelling" and not settings.get("spell"):
            continue
        if spec["requires"] and not any(has(p, spec["requires"]) for p in pages):
            continue
        affected = []
        for p in pages:
            try:
                if spec["test"](p):
                    affected.append({"URL": p.get("url"), "Evidence": spec["evidence"](p) or ""})
            except (TypeError, ValueError, AttributeError):
                continue
        entry = {k: spec[k] for k in ("id", "title", "category", "severity", "what", "impact")}
        entry["affected"] = affected
        (findings if affected else passed).append(entry)
    home = core.url_for((record.get("extra") or {}).get("domain", ""))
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
    Site-wide Critical or High findings list the home page, so they count against it."""
    urls = {p.get("url") for p in pages if p and p.get("url")}
    hurt = {a["URL"] for f in findings if f["severity"] in ("Critical", "High") for a in f["affected"]} & urls
    return len(urls) - len(hurt), len(urls)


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
GRADE_STYLE = {"A": ("#D1FAE5", "#065F46"), "B": ("#DCFCE7", "#166534"), "C": ("#FEF3C7", "#92400E"),
               "D": ("#FFEDD5", "#9A3412"), "F": ("#FEE2E2", "#991B1B")}


def grade_style(letter):
    background, text = GRADE_STYLE[letter]
    return f"background:{background};color:{text}"


CATEGORIES = ["Site-wide setup", "Status codes and redirects", "Indexing and canonicals", "Titles and metadata",
              "Content", "Links", "Images", "Performance", "Security", "HTML and URLs"]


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
    if report.get("non_indexable"):
        items.append(("Pages blocked from indexing",
                      f"{len(report['non_indexable'])} URLs are blocked by robots.txt, a noindex tag or a header. "
                      "These are often intentional (thank-you pages, filters, admin areas). The list is in the "
                      "Indexing tab."))
    if settings.get("mode") != "Browser rendering" and not settings.get("lighthouse"):
        items.append(("Core Web Vitals not measured",
                      "LCP and CLS need Browser rendering mode or the Lighthouse option."))
    if not CRAWL_MODES.get(settings.get("mode"), CRAWL_MODES["Standard"])["params"].get("load_resources"):
        items.append(("Images, scripts and stylesheets not loaded",
                      "Broken images and heavy files are only checked in With resources or Browser rendering mode."))
    if not settings.get("schema"):
        items.append(("Structured data not validated", "Turn on Check structured data to include schema markup."))
    if not settings.get("sitemap"):
        items.append(("Orphan pages", "Orphan detection is most complete when the crawl also reads the sitemap."))
    for note in report.get("notes") or []:
        items.append(("Data that didn't load", note))
    return items
