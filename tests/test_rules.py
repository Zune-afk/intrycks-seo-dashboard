"""The dashboard's calculations and house rules, checked against answers worked out by hand.

No app screens here: each piece of logic is called directly, so a wrong number fails with a clear message.
"""
import json
import os
import re
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(ROOT))
os.environ.setdefault("INTRYCKS_DATA_DIR", tempfile.mkdtemp(prefix="intrycks-test-"))

import harness  # replaces requests with simulated DataForSEO and Teamwork replies
import pandas as pd
import requests

import core
import keyword_engine as ke
import localgrid as lg
import site_audit as sa
import tech_audit as ta
import teamwork as tw
import ui
import fixtures as F
import fixtures2 as F2
import fixtures_audit as FA
from checks import same, near, has, identifies_only, geodesic_km

HTTPS = "https:" + "/" * 2
SITE = HTTPS + "client.com"
core.RETRY_WAIT = 0
core.get_credentials = lambda: ("test-login", "test-password")  # never read the real secrets.toml


def result_of(reply):
    return reply["tasks"][0]["result"]


def items_of(reply):
    return result_of(reply)[0]["items"]


# ---------------------------------------------------------------------------
# 1. Intrycks severity scoring: 100, minus 15/8/3/1 per finding, floor 0
# ---------------------------------------------------------------------------

def finding(severity, category="Content", pages=1):
    return {"severity": severity, "category": category, "affected": [{"URL": f"{SITE}/{n}/"} for n in range(pages)]}


same("score with no findings", ta.score([]), 100)
same("score with one finding of each severity", ta.score([finding(s) for s in ("Critical", "High", "Medium", "Low")]), 73)
same("a finding counts once, however many pages it affects", ta.score([finding("Critical", pages=50)]), 85)
same("score never goes below 0", ta.score([finding("Critical")] * 7), 0)
for value, letter in ((100, "A"), (90, "A"), (89, "B"), (80, "B"), (79, "C"), (70, "C"), (69, "D"), (60, "D"),
                      (59, "F"), (0, "F")):
    same(f"grade for {value}", ta.grade(value), letter)
cats = ta.category_scores([finding("High", "Links"), finding("Low", "Links"), finding("Medium", "Content")],
                          [{"category": "Security"}, {"category": "Links"}])
same("category grades use the same rule; a category with only passed checks scores 100",
     [(c["Category"], c["Score"], c["Grade"], c["Findings"]) for c in cats],
     [("Content", 97, "A", 1), ("Links", 91, "A", 2), ("Security", 100, "A", 0)])
print("Scoring: OK")

# ---------------------------------------------------------------------------
# 2. Technical audit findings on the sample crawl (tests/fixtures_audit.py)
# ---------------------------------------------------------------------------

crawl = {"key": "crawl-test", "mode": "live", "extra": {"domain": "client.com", "settings": {
    "pages": 100, "mode": "With resources", "lighthouse": True, "schema": True, "sitemap": True, "spell": False}},
    "report": {"summary": result_of(FA.summary("finished", 30))[0], "pages": items_of(FA.ON_PAGES),
               "dup_titles": items_of(FA.DUP_TITLES), "dup_desc": items_of(FA.DUP_DESC),
               "redirects": items_of(FA.REDIRECTS), "non_indexable": items_of(FA.NON_INDEX),
               "broken_links": items_of(FA.BROKEN), "lighthouse": result_of(FA.LIGHTHOUSE)[0], "notes": []}}
findings, passed = ta.build_findings(crawl)
by_id = {f["id"]: f for f in findings}


def urls(fid):
    return sorted(a["URL"] for a in by_id[fid]["affected"])


same("pages returning 4xx", urls("http_4xx"), [SITE + "/old-offer/"])
same("an empty title counts as missing", urls("no_title"), [SITE + "/faq/"])
# /specials/ has no canonical either, but it's a redirect, so only pages that load (200) count
same("missing canonical", urls("missing_canonical"), [SITE + "/faq/"])
same("more than one H1", urls("multiple_h1"), [SITE + "/teeth-whitening/"])
same("duplicate titles", urls("duplicate_title"), sorted([SITE + "/about/", SITE + "/contact/"]))
same("pages with broken links", urls("broken_links"), sorted([SITE + "/blog/", SITE + "/insurance/", SITE + "/services/"]))
same("slow pages", urls("high_loading_time"), sorted([SITE + "/", SITE + "/gallery/"]))
same("unfriendly URL", urls("url_not_friendly"), [SITE + "/blog/page/2/"])
same("site-wide findings point at the home page", urls("soft_404"), [SITE + "/"])
same("Lighthouse findings (score 58, LCP 3.9 s, TBT 420 ms; CLS 0.04 passes)",
     sorted((f["id"], f["severity"]) for f in findings if f["id"].startswith("lh_")),
     [("lh_lcp", "Medium"), ("lh_performance", "Medium"), ("lh_tbt", "Medium")])
# Left out of the content checks: /thank-you/ (noindex) and /blog/page/2/ (a paginated list), so /blog/page/2/'s
# duplicate content (High), missing description and short title no longer count, and /thank-you/ isn't thin
same("pages left out of the content checks", ta.context(crawl)["skip"],
     {SITE + "/thank-you/": "Kept out of search: noindex tag", SITE + "/blog/page/2/": "Paginated list"})
same("thin pages, without the noindex thank-you page", urls("thin_content"), sorted([SITE + "/contact/", SITE + "/gallery/"]))
same("missing descriptions, without the paginated list", urls("no_description"),
     sorted([SITE + "/faq/", SITE + "/gallery/", SITE + "/team/dr-lee/"]))
same("duplicate content on a paginated list isn't a finding", "duplicate_content" in by_id, False)
same("Open Graph: /faq/ has none, /gallery/ no image", [(a["URL"], a["Evidence"]) for a in by_id["og_tags"]["affected"]],
     [(SITE + "/gallery/", "No og:image"), (SITE + "/faq/", "No og:title, og:description, og:image")])
same("structured data errors on the home page and Crowns", urls("schema_errors"), [SITE + "/", SITE + "/services/crowns/"])
same("no structured data: /contact/, /gallery/, /privacy-policy/ (/thank-you/ is left out)", urls("no_schema"),
     sorted([SITE + "/contact/", SITE + "/gallery/", SITE + "/privacy-policy/"]))
# Duplicate titles and slow pages are Medium, as in Ahrefs (warnings that don't lower the health score)
same("findings per severity", {s: len([f for f in findings if f["severity"] == s]) for s in ta.SEVERITY_ORDER},
     {"Critical": 2, "High": 4, "Medium": 16, "Low": 14})
same("Ahrefs' warnings are Medium here: duplicate titles, slow pages", (by_id["duplicate_title"]["severity"],
     by_id["high_loading_time"]["severity"]), ("Medium", "Medium"))
# 31 as before, plus duplicate content and the broken links in the site template (none on the sample site)
same("checks that ran and passed", len(passed), 33)
same("category scores and finding counts", {c["Category"]: (c["Score"], c["Findings"])
                                            for c in ta.category_scores(findings, passed)}, {
    "Site-wide setup": (99, 1),             # site loads on its bare IP address (Low)
    "Status codes and redirects": (80, 4),  # 4xx (Critical), soft 404 (Medium), redirecting URL and links to it (Low)
    "Indexing and canonicals": (88, 3),     # canonical to a redirect (High), orphan (Medium), missing canonical (Low)
    "Titles and metadata": (68, 10),        # 15 + 3 (duplicate titles) + 3 + 3 + 3 + 1 + 1 + 1 + 1 + 1 = 32 points
    "Content": (89, 2),                     # lorem ipsum (High), thin pages (Medium)
    "Links": (89, 2),                       # broken links (High), https pages linking to http (Medium)
    "Images": (97, 1),                      # images without alt text (Medium)
    "Structured data": (96, 2),             # validator errors (Medium), pages without markup (Low)
    "Performance": (81, 7),                 # slow pages and 5 more Medium (6 x 3), render-blocking files (Low)
    "Security": (91, 2),                    # SSL expiring within 30 days (High), server software visible (Low)
    "HTML and URLs": (98, 2),               # frames, unfriendly URL (Low)
})
same("category points still follow the Intrycks rule: 124 deducted, floored at 0", ta.score(findings), 0)
# Pages with a Critical or High finding: /old-offer/ (4xx), /faq/ (no title), /blog/, /services/ and /insurance/
# (broken links), /gallery/ (canonical to a redirect), /services/veneers/ (lorem ipsum) and / (the site-wide SSL
# expiring within 30 days counts against the home page): 8 of 30. /about/ and /contact/ only shared a title, and
# being slow no longer counts, so 22 of 30 are clean
crawled_pages = crawl["report"]["pages"]
same("health score: share of pages with no Critical or High finding",
     (ta.page_health(findings, crawled_pages), ta.health(findings, crawled_pages)), ((22, 30), 73))
home, a, b = ({"url": f"{SITE}{path}"} for path in ("/", "/a/", "/b/"))
same("only Medium and Low findings: full health", ta.health([finding("Medium"), finding("Low")], [home, a]), 100)
same("a site-wide High finding counts against the home page",
     ta.health([{"severity": "High", "affected": [{"URL": SITE + "/"}], "site": True}], [home, a, b]), 67)
same("a finding on a page that wasn't crawled doesn't count",
     ta.health([{"severity": "Critical", "affected": [{"URL": SITE + "/elsewhere/"}]}], [home, a]), 100)
same("nothing crawled: no score", ta.health([], []), None)
same("needs confirmation", [t for t, _ in ta.needs_confirmation(crawl)],
     ["Pages kept out of search", "Pages left out of the content checks", "Evidence details not loaded"])
has("the blocked list's place is named right", dict(ta.needs_confirmation(crawl))["Pages kept out of search"],
    "3 URLs are blocked by robots.txt, a noindex tag or a header. These are often intentional (thank-you pages, filters, "
    "admin areas). The list is in the Indexing and links tab.")
has("and what's left out of the content checks is counted", dict(ta.needs_confirmation(crawl))[
    "Pages left out of the content checks"], "2 pages aren't checked for titles, descriptions, headings, thin or "
    "duplicate content: 1 kept out of search, 1 paginated list.")

standard = {**crawl, "extra": {**crawl["extra"], "settings": {**crawl["extra"]["settings"], "mode": "Standard",
                                                              "lighthouse": False}}}
checked = {f["id"] for f in sum(ta.build_findings(standard), [])}
same("broken images only checked when resources are loaded", "broken_resources" in checked, False)
same("LCP and CLS only checked in Browser rendering mode", {"slow_lcp", "high_cls"} & checked, set())
same("spelling only checked when turned on", "misspelling" in checked, False)
same("needs confirmation, Standard crawl without Lighthouse", [t for t, _ in ta.needs_confirmation(standard)],
     ["Pages kept out of search", "Pages left out of the content checks", "Core Web Vitals not measured",
      "Images, scripts and stylesheets not loaded", "Evidence details not loaded"])
near("estimate: 200 pages with resources plus Lighthouse", ta.estimate(200, "With resources", True), 0.095, 1e-9)
near("estimate: 100 pages, Standard", ta.estimate(100, "Standard", False), 0.015, 1e-9)

for spec in ta.PAGE_FINDINGS:
    identifies_only(spec["id"], " ".join((spec["title"], spec["what"], spec["impact"])))
for f in findings + passed:
    identifies_only(f["id"], " ".join((f["title"], f["what"], f["impact"])))

# ---- Evidence from the crawl's link lists
same("broken links: where each points, its status and anchor text", [(a["URL"], a["Evidence"]) for a in
                                                                     by_id["broken_links"]["affected"]],
     [(SITE + "/blog/", SITE + "/old-offer/ (404), “Spring offer”"),
      (SITE + "/services/", SITE + "/old-offer/ (404), “Spring offer”"),
      (SITE + "/insurance/", HTTPS + "partner-insurer.com/plans (410), “Partner plans”, nofollow")])
same("duplicate titles name the page they share it with", [a["Evidence"] for a in by_id["duplicate_title"]["affected"]],
     ['"Contact" (7 chars); shared with ' + SITE + "/about/", '"Contact" (7 chars); shared with ' + SITE + "/contact/"])
same("orphan evidence", by_id["orphan"]["affected"][0]["Evidence"],
     "No internal links point here; found without a link from a crawled page")
same("without the image lists, alt text evidence says what it knows",
     [a["Evidence"] for a in by_id["no_image_alt"]["affected"] if a["URL"] == SITE + "/gallery/"],
     ["At least one of the 14 images has no alt text (the crawl didn't list which)"])
details = {**crawl, "report": {**crawl["report"], "page_details": {
    SITE + "/gallery/": {"resources": {"images": 14, "missing_alt": [SITE + "/g1.jpg", SITE + "/g2.jpg", SITE + "/g3.jpg",
                                                                     SITE + "/g4.jpg"], "missing_alt_count": 4}},
    SITE + "/contact/": {"frames": [HTTPS + "www.google.com/maps/embed?pb=1"]}}}}
dby = {f["id"]: f for f in ta.build_findings(details)[0]}
same("with them, it counts the images without alt", [a["Evidence"] for a in dby["no_image_alt"]["affected"]
                                                     if a["URL"] == SITE + "/gallery/"],
     [f"4 of 14 images have no alt text: {SITE}/g1.jpg, {SITE}/g2.jpg, {SITE}/g3.jpg and 1 more"])
same("frames are named from the page's code", dby["frames"]["affected"][0]["Evidence"],
     "Frame: " + HTTPS + "www.google.com/maps/embed?pb=1")

# ---- Broken links in the site template count once. Ten pages all link to /pages/compare (404), /p3/ also links
# to an unpublished post, and /p10/ is flagged by DataForSEO but its links weren't in the (cut) list.


def tpage(path, depth=1, **extra):
    return {"resource_type": "html", "status_code": 200, "url": SITE + path, "click_depth": depth, "checks": {},
            "meta": {}, **extra}


paths = ["/"] + [f"/p{n}/" for n in range(1, 10)]
template_crawl = {"key": "t", "mode": "sandbox", "extra": {"domain": "client.com", "settings": {"pages": 20, "mode": "Standard"}},
                  "report": {"summary": {}, "pages": [tpage(p, 0 if p == "/" else 1, broken_links=True)
                                                      for p in paths + ["/p10/"]],
                             "broken_links": [{"type": "anchor", "link_from": SITE + p, "link_to": SITE + "/pages/compare",
                                               "page_to_status_code": 404, "text": "View compare"} for p in paths]
                             + [{"type": "anchor", "link_from": SITE + "/p3/", "link_to": SITE + "/?p=1007",
                                 "page_to_status_code": 404, "text": "Smile Makeover"}]}}
tf, tp = ta.build_findings(template_crawl)
tby = {f["id"]: f for f in tf}
same("a broken link on 10 of 11 pages is one site-wide finding", [(a["URL"], a["Evidence"]) for a in
                                                                  tby["template_broken_links"]["affected"]],
     [(SITE + "/pages/compare", "Status 404, “View compare”, linked from 10 of 11 crawled pages")])
same("each page lists only its own broken links", [(a["URL"], a["Evidence"]) for a in tby["broken_links"]["affected"]],
     [(SITE + "/p3/", SITE + "/?p=1007 (404), “Smile Makeover” (a WordPress link by post id, usually to an "
                       "unpublished or deleted post)"),
      (SITE + "/p10/", "The crawl's broken link list didn't include this page's links")])
# Unhealthy: the home page (the template finding), /p3/ and /p10/: 8 of 11
same("the template issue counts against the home page only", ta.page_health(tf, ta.report_pages(template_crawl)), (8, 11))
identifies_only("template_broken_links", " ".join(tby["template_broken_links"][k] for k in ("title", "what", "impact")))

# ---- Page types, exclude patterns and the crawler's robots rules
same("page types from the address", [ta.page_type(SITE + p) for p in [
    "/", "/author/zun/", "/category/news/", "/blog/tag/whitening/", "/product-category/beef/", "/collections/all/",
    "/collections/all/products/beef-box", "/blog/page/3/", "/2024/05/", "/?s=teeth", "/feed/", "/blogs/news/spring",
    "/about/"]],
     ["Home page", "Author archive", "Category archive", "Tag archive", "Shop category", "Shop category", "Product",
      "Paginated list", "Date archive", "Search results", "Feed", "Blog post", "Page"])
same("exclude patterns with wildcards", [ta.excluded(SITE + u, ["/author/*", "*?replytocom=*"])
                                         for u in ("/author/zun/", "/blog/x/?replytocom=5", "/about/")], [True, True, False])
same("patterns typed one per line or with commas", ta.clean_patterns(" /author/*\n\n/tag/, /author/* "), ["/author/*", "/tag/"])
same("path patterns become robots.txt rules, so the crawler skips them",
     ta.robots_rules(["/author/*", "*?replytocom=*", SITE + "/tag/"]), "User-agent: *\nDisallow: /author/*\nDisallow: /tag/")
blogless = {**crawl, "view": {"exclude": ["/blog/*"]}}
bf, _ = ta.build_findings(blogless)
# 25 pages without the five under /blog/; unhealthy: /old-offer/, /faq/, /services/, /insurance/, /, /gallery/ and
# /services/veneers/ (/about/ and /contact/ only share a title, now Medium): 18 of 25
same("excluded pages leave the whole report", (len(ta.report_pages(blogless)), ta.page_health(bf, ta.report_pages(blogless))),
     (25, (18, 25)))
same("and their links", sorted(a["URL"] for a in {f["id"]: f for f in bf}["broken_links"]["affected"]),
     [SITE + "/insurance/", SITE + "/services/"])

# ---- What a crawl was charged, and crawls that came back empty
older = {"mode": "sandbox", "cost": 0.38, "extra": {"settings": {"pages": 250, "mode": "JavaScript", "lighthouse": True}},
         "report": {"summary": {"crawl_status": {"pages_crawled": 75}}, "pages": [], "lighthouse": {"finalUrl": SITE}}}
same("charged: 75 JavaScript pages at $0.0015, plus $0.005 for Lighthouse", ta.charged(older), 0.1175)
same("an older record keeps what was reserved beside what was charged", (ta.settle(older), older["reserved"], older["cost"]),
     (True, 0.38, 0.1175))
same("and is settled once", ta.settle(older), False)
empty = {"status": "finished", "extra": {"settings": {"pages": 100, "mode": "With resources"}},
         "report": {"summary": {"domain_info": {"extended_crawl_status": "forbidden_http_header"},
                                "crawl_status": {"pages_crawled": 0}}, "pages": []}}
same("a crawl without a single page failed", ta.failed(empty), True)
has("and says why in plain words", ta.failure_text(empty),
    "The start page sent an X-Robots-Tag noindex header, so the crawler stopped there.")
same("pages that weren't crawled are refunded, so it cost nothing", ta.charged(empty), 0.0)
same("first byte 0 on every page means it wasn't measured", ta.timings_unmeasured(
    [{"resource_type": "html", "status_code": 200, "page_timing": {"waiting_time": 0}}] * 3), True)
same("the sample crawl measured it", ta.timings_unmeasured(crawl["report"]["pages"]), False)
unmeasured = json.loads(json.dumps(crawl))
for page in unmeasured["report"]["pages"]:
    page["page_timing"]["waiting_time"] = 0
same("not measured: the slow page and slow server checks don't run (so a comparison shows them as not checked)",
     {"high_loading_time", "high_waiting_time"} & {f["id"] for f in sum(ta.build_findings(unmeasured), [])}, set())

# ---- Sitemap against the crawl (tests/fixtures_audit.py: 27 addresses in two sitemaps)
sitemap = ta.read_sitemap({"extra": {"domain": "client.com"}})
same("the sitemap is found through robots.txt, index first", (sitemap["files"], len(sitemap["urls"]), sitemap["problem"]),
     ([SITE + "/sitemap_index.xml", SITE + "/page-sitemap.xml", SITE + "/post-sitemap.xml"], 27, None))
mapped = {**crawl, "report": {**crawl["report"], "sitemap": sitemap}}
mby = {f["id"]: f for f in ta.build_findings(mapped)[0]}


def rows(found, fid):
    return [(a["URL"], a["Evidence"]) for a in found[fid]["affected"]]


same("sitemap URLs that don't return 200", rows(mby, "sitemap_errors"),
     [(SITE + "/old-offer/", "Status 404"), (SITE + "/specials/", f"Status 301, redirects to {SITE}/")])
same("sitemap URLs kept out of search", rows(mby, "sitemap_noindex"), [(SITE + "/thank-you/", "In the sitemap, noindex tag")])
same("indexable pages missing from it (the paginated list is left out)", rows(mby, "not_in_sitemap"),
     [(SITE + p, "Found through links only") for p in ("/careers/", "/privacy-policy/", "/sitemap/")])
same("and listed pages the crawl never reached", rows(mby, "sitemap_not_crawled"),
     [(SITE + "/sedation-dentistry/", "Listed in the sitemap, not reached")])

# ---- hreflang: / names /fr/ (which doesn't name it back) and /uk/ (an invalid code, and a redirect)
hreflang_crawl = {"extra": {"domain": "client.com", "settings": {"pages": 10, "mode": "Standard"}},
                  "report": {"summary": {}, "pages": [tpage("/", 0), tpage("/fr/")], "hreflang_links": [
                      {"type": "alternate", "link_from": SITE + "/", "link_to": SITE + "/fr/", "hreflang": "fr",
                       "is_valid_hreflang": True, "page_to_status_code": 200},
                      {"type": "alternate", "link_from": SITE + "/", "link_to": SITE + "/uk/", "hreflang": "en-uk",
                       "is_valid_hreflang": False, "page_to_status_code": 301}]}}
hby = {f["id"]: f for f in ta.build_findings(hreflang_crawl)[0]}
same("hreflang findings", (rows(hby, "hreflang_invalid"), rows(hby, "hreflang_broken"), rows(hby, "hreflang_no_return")),
     ([(SITE + "/", f"“en-uk” for {SITE}/uk/")], [(SITE + "/", f"{SITE}/uk/ (301, en-uk)")],
      [(SITE + "/", f"{SITE}/fr/ (fr) doesn't link back")]))
for f in list(mby.values()) + list(hby.values()):
    identifies_only(f["id"], " ".join((f["title"], f["what"], f["impact"])))

# ---- Comparing crawls: in the newer one /faq/ has a title and /reviews/ returns 404
newer = json.loads(json.dumps(crawl))
for page in newer["report"]["pages"]:
    if page["url"] == SITE + "/faq/":
        page["meta"].update(title="Frequently Asked Questions | Client Dental", title_length=42)
        page["checks"]["no_title"] = False
    if page["url"] == SITE + "/reviews/":
        page["status_code"] = 404
        page["checks"]["is_4xx_code"] = True
diff = ta.compare(crawl, newer)
changed = [(r["Change"], r["Finding"], r["URL"]) for r in diff["rows"] if r["Change"] != "Still open"]
same("new and fixed issues by URL", changed, [("New", "Pages returning 4xx errors", SITE + "/reviews/"),
                                              ("Fixed", "Missing title tags", SITE + "/faq/")])
same("counted by finding", [(s["Finding"], s["New"], s["Fixed"], s["Still open"]) for s in diff["by_finding"]
                            if s["Severity"] == "Critical"],
     [("Missing title tags", 0, 1, 0), ("Pages returning 4xx errors", 1, 0, 1)])
# /faq/ is healthy now and /reviews/ isn't: still 22 of 30
same("health before and after", diff["health"], (73, 73))
no_lighthouse = {**standard, "report": {**crawl["report"], "lighthouse": None}}
lh_rows = {r["Change"] for r in ta.compare(crawl, no_lighthouse)["rows"] if r["Finding"].startswith("Home page")}
same("Lighthouse findings a newer crawl didn't run are 'not checked', not fixed", lh_rows, {"Not checked"})

rendered = json.loads(json.dumps(crawl))
rendered["extra"]["settings"]["mode"] = "JavaScript"
for page in rendered["report"]["pages"]:
    if page["url"] == SITE + "/about/":
        page["meta"]["content"]["plain_text_word_count"] = 900
        page["meta"]["internal_links_count"] = 52
    if page["url"] == SITE + "/pricing/":
        page["meta"]["canonical"] = SITE + "/prices/"
rendered["report"]["pages"].append(tpage("/book-online/"))
same("which crawl ran JavaScript", (ta.renders_js(crawl), ta.renders_js(rendered)), (False, True))
js = ta.render_diff(crawl, rendered)
same("only after JavaScript: text and links on /about/, a new canonical on /pricing/",
     [(r["URL"], r["What differs"], r["Without JavaScript"], r["With JavaScript"]) for r in js["rows"]],
     [(SITE + "/about/", "Text only after JavaScript", "640 words", "900 words"),
      (SITE + "/about/", "Links only after JavaScript", "40 internal links", "52 internal links"),
      (SITE + "/pricing/", "Canonical changes with JavaScript", SITE + "/pricing/", SITE + "/prices/")])
same("and a page found only with JavaScript", js["only_rendered"], [SITE + "/book-online/"])

# ---- The client PDF: what it says, then the file itself
import tech_pdf  # noqa: E402
told = tech_pdf.outline(crawl)
same("the PDF's cover: health 73 (22 of 30 pages) and the findings by severity",
     (told["domain"], told["health"], told["healthy"], told["crawled"], told["counts"]),
     ("client.com", 73, 22, 30, {"Critical": 2, "High": 4, "Medium": 16, "Low": 14}))
# render-blocking files are flagged on all 30 pages, so it lists the first 8 and says how many more
same("every finding, each with up to 8 of its URLs", (len(told["findings"]), max(len(f["examples"]) for f in told["findings"])),
     (36, 8))
same("the first finding as the client reads it", told["findings"][0]["title"], "Pages returning 4xx errors")
same("notes meant for the team are left out", [t for t, _ in told["confirm"]],
     ["Pages kept out of search", "Pages left out of the content checks"])
# 30 pages: /specials/ answers 301, /old-offer/ 404, and only /wp-admin/ is blocked by robots.txt
same("the page counts beside the health ring", told["pages"], {"crawled": 30, "redirects": 1, "broken": 1, "blocked": 1})
page = tech_pdf.report(crawl).html()
words = re.sub(r"<[^>]+>", " ", re.sub(r"<style.*?</style>", " ", page, flags=re.S))
has("the health ring shows 73", page, "--p:73;")
has("with the grade for 73 (70 to 79 is C)", page, f'style="{ta.grade_style("C")}">C</span>')
same("a grade card for each of the 11 categories", page.count('<div class="cat">'), 11)
same("a card for each of the 36 findings", page.count('class="r-card tf-card'), 36)
has("render-blocking files: 8 of the 30 pages listed, then the other 22", words, "And 22 more, listed in the affected")
has("Where lists full URLs", page, f'<a href="{SITE}/old-offer/">{SITE}/old-offer/</a>')
has("broken links grouped by where they point", words, "Broken links, by where they point (3 links)")
has("the pages kept out of search, which To confirm points to", words, "Pages kept out of search (3)")
same("no costs, owners or Teamwork, and no em dashes",
     [w for w in ("Charged", "$", "Owner", "Teamwork", "\u2014") if w in words], [])
identifies_only("the PDF's own wording", words)
if tech_pdf.available():  # Edge prints the page; on a PC without Edge the button says why instead
    same("and the file is a PDF", tech_pdf.build(crawl)[:5], b"%PDF-")
print("Technical audit: OK")

# ---------------------------------------------------------------------------
# 3. Site audit: "What stands out"
# ---------------------------------------------------------------------------

def audit(domain="client.com", **parts):
    return {"extra": {"domain": domain, "country": "United States"}, "parts": parts}


def overview(count, top10, new=0, lost=0):
    organic = {"count": count, "pos_1": top10, "pos_2_3": 0, "pos_4_10": 0, "pos_11_20": 0, "is_new": new,
               "is_lost": lost}
    return {"main": [{"items": [{"metrics": {"organic": organic}}]}]}


def history(first, last):
    # Newest month first, to check the dashboard sorts by date itself.
    return {"main": [{"items": [{"year": 2026, "month": 10, "metrics": {"organic": {"etv": last, "count": 10}}},
                                {"year": 2025, "month": 10, "metrics": {"organic": {"etv": first, "count": 10}}}]}]}


def whois(days):
    return {"whois": [{"items": [{"expiration_datetime": FA.days_from_today(days)}]}]}


def backlinks(rds=200, spam=0, broken=0, nofollow=0):
    return {"main": [{"referring_domains": rds, "backlinks_spam_score": spam, "broken_backlinks": broken,
                      "broken_pages": 1, "referring_domains_nofollow": nofollow}]}


def signals(record):
    return [(s["kind"], s["title"]) for s in sa.compute_signals(record)]


same("most keywords on page one", signals(audit(overview=overview(100, 60))),
     [("Strength", "60% of ranking keywords are on page one")])
same("few keywords on page one", signals(audit(overview=overview(100, 10))),
     [("Watch", "Only 10% of ranking keywords are on page one")])
same("no rankings at all", signals(audit(overview=overview(0, 0))),
     [("Risk", "No ranking keywords found in United States")])
same("more keywords lost than gained", signals(audit(overview=overview(100, 30, new=1, lost=3))),
     [("Watch", "More keywords lost (3) than gained (1)")])
same("traffic up", signals(audit(history=history(100, 150))),
     [("Strength", "Estimated organic traffic is up 50% since Oct 2025")])
same("traffic down", signals(audit(history=history(100, 80))),
     [("Watch", "Estimated organic traffic is down 20% since Oct 2025")])
same("traffic flat", signals(audit(history=history(100, 105))),
     [("Note", "Estimated organic traffic is roughly flat since Oct 2025")])
same("domain expiring in 60 days", signals(audit(tech=whois(60))),
     [("Risk", "The domain registration expires in 60 days")])
same("domain expiring in 61 days isn't flagged", signals(audit(tech=whois(61))), [])
same("domain already expired", signals(audit(tech=whois(-1))), [("Risk", "The domain registration shows as expired")])
same("spam score 30 is a risk", signals(audit(backlinks=backlinks(spam=30))),
     [("Risk", "Backlink spam score is 30 out of 100")])
same("spam score 29 isn't flagged", signals(audit(backlinks=backlinks(spam=29))), [])
same("few referring domains", signals(audit(backlinks=backlinks(rds=9))), [("Watch", "Only 9 referring domains")])
same("half the linking domains are nofollow only", signals(audit(backlinks=backlinks(nofollow=100))),
     [("Note", "50% of referring domains link with nofollow only")])
# Brand terms: whole words, written with or without spaces, plural allowed
same("a brand term in a keyword, however it's spaced",
     [sa.is_branded(k, ["kc farm stand", "kc farm"]) for k in
      ("kcfarm", "k c farm", "k c farms", "kc farm", "kc farms", "kcfarmstand.com", "kc farm stand hours",
       "kc farmers market", "kc farming", "farm stand kc", "lamb near me")],
     [True, True, True, True, True, True, True, False, False, False, False])
same("the brand in a page title is the part matching the domain",
     [sa.title_brand("Grass-Finished Beef, Lamb & Farm Fresh Flowers | KC Farm Stand", "kcfarmstand.com"),
      sa.title_brand("Client Dental - Family Dentist in St Louis Park", "clientdental.com"),
      sa.title_brand("Welcome", "clientdental.com")], ["KC Farm Stand", "Client Dental", None])
farm_kw = {"items": [{"keyword_data": {"keyword": k}} for k in ("kcfarm", "where can i buy beef in bulk", "k c farms",
                                                                    "kc blooms", "kc farmers market")]}
farm = audit(domain="kcfarmstand.com", keywords={"main": [farm_kw]},
             tech={"tech": [{"title": "Grass-Finished Beef | KC Farm Stand"}]})
same("suggested from the title (its first two words too), each covered once: the domain and kcfarm are already in",
     sa.brand_terms(farm), (["kc farm stand", "kc farm"], False))
same("without a title: the domain, and searches that are its first half or more (kcfarm; k c farms is covered)",
     sa.suggested_brand_terms(audit(domain="kcfarmstand.com"), ["kcfarm", "k c farms", "kc blooms", "kc"]),
     ["kcfarmstand", "kcfarm"])
same("a short brand isn't cut down", sa.suggested_brand_terms(audit(domain="ab.com"), ["a"]), ["ab"])
sa.save_brand_terms("kcfarmstand.com", ["KC Farm Stand", " kcf ", ""])
same("typed terms are kept, tidied, and win", sa.brand_terms(farm), (["kc farm stand", "kcf"], True))
sa.save_brand_terms("kcfarmstand.com", [])
same("an empty list goes back to the suggested ones", sa.brand_terms(farm)[1], False)


def ranked(rows):
    return {"main": [{"items": [{"keyword_data": {"keyword": k, "search_intent_info": {"main_intent": "commercial"}},
                                 "ranked_serp_element": {"serp_item": {"etv": v, "rank_group": 5}}} for k, v in rows]}]}


# Branded share on unrounded traffic: 0.4 + 0.4 of 0.4 + 0.4 + 0.1 = 89% (rounded, all would be 0 visits)
same("branded share from unrounded traffic", signals(audit(domain="kcfarmstand.com", keywords=ranked(
    [("kcfarm", 0.4), ("kc farms", 0.4), ("lamb near me", 0.1)])))[0], ("Watch", "89% of keyword traffic comes from branded searches"))
same("not branded at all: 100% non-branded", signals(audit(domain="kcfarmstand.com", keywords=ranked(
    [("lamb near me", 3.0), ("beef in bulk", 1.0)])))[0], ("Note", "100% of keyword traffic comes from non-branded searches"))

# Spam: the link network seen on kcfarmstand.com (spam score 44, one anchor on 2,679 of 2,706 linking domains)
def growth(rows):
    return {"main": [{"items": [{"date": f"2026-{m:02d}-28 00:00:00 +00:00", "new_referring_domains": n,
                                 "lost_referring_domains": l, "referring_domains": t} for m, n, l, t in rows]}]}


def refdomains(total, anchors):
    return {"domains": [{"total_count": total, "items": []}],
            "anchors": [{"items": [{"anchor": a, "referring_domains": n} for a, n in anchors]}]}


months = [(2, 0, 0, 0), (3, 1, 0, 1), (8, 9, 0, 12), (9, 183, 0, 196)]
same("links gained with nothing odd: a strength, since the month the data starts (March, not 12 months)",
     signals(audit(growth_test=None, linkgrowth=growth(months))),
     [("Strength", "Gained more linking domains (193) than lost (0) since Mar 2026")])
spammy = audit(domain="kcfarmstand.com", backlinks=backlinks(rds=2051, spam=44),
               refdomains=refdomains(2706, [("Premium Backlinks to Strengthen SEO Authority kcfarmstand.com", 2679),
                                             ("kcfarmstand.com", 2)]), linkgrowth=growth(months))
same("the same gains with spam signs: a risk, and the anchor is named; 2,679 / 2,706 = 99%", signals(spammy), [
    ("Risk", "Backlink spam score is 44 out of 100"), ("Risk", "One anchor text is on 99% of linking domains"),
    ("Risk", "Gained 193 linking domains since Mar 2026, with signs of a link network")])
same("and says why", sa.compute_signals(spammy)[2]["detail"],
     "Backlink spam score 44 out of 100; one anchor text on 99% of linking domains.")
same("the site's own address as the main anchor isn't a sign", signals(audit(
    domain="kcfarmstand.com", refdomains=refdomains(100, [("kcfarmstand.com", 80), ("https:" + "/" * 2 + "kcfarmstand.com", 5)]))), [])
same("nor a long address on the site, nor an empty anchor (an image link)", [signals(audit(
    domain="kcfarmstand.com", refdomains=refdomains(100, [(text, 80)]))) for text in (
        "https:" + "/" * 2 + "kcfarmstand.com/collections/grass-fed-beef-quarter-share", "")], [[], []])
clean = audit(domain="kcfarmstand.com", backlinks={**backlinks(rds=2051, spam=20),
                                                    "clean": [{"total_count": 6, "items": []}]})
clean["parts"]["backlinks"]["main"][0]["referring_main_domains"] = 2049
same("few linking domains left once spam is out: 6 of 2,049", signals(clean),
     [("Watch", "Only 6 referring domains once spam is left out")])
same("the spam check reads the count", (sa.link_health(clean)["clean"], sa.link_health(clean)["why"]),
     (6, ["Only 6 of 2,049 linking domains score under 30"]))

# Labels people read
same("shares never round to 100% or 0% unless they are",
     [sa.share_text(2048, 2051), sa.share_text(2051, 2051), sa.share_text(50, 100), sa.share_text(99994, 100000),
      sa.share_text(1, 1000), sa.share_text(0, 5)], ["99.9%", "100%", "50%", ">99.9%", "0.1%", "0%"])
same("how long ago, in months under two years",
     [sa.age_text(date(2026, 2, 9), today=date(2026, 10, 27)), sa.age_text(date(2026, 10, 20), today=date(2026, 10, 27)),
      sa.age_text(date(2025, 10, 27), today=date(2026, 10, 27)), sa.age_text(date(2009, 5, 14), today=date(2026, 10, 27))],
     ["8 months ago", "less than a month ago", "12 months ago", "17 years ago"])
same("each tool once, in its first group, with every category",
     sa.tech_groups({"marketing": {"marketing_automation": ["HighLevel"], "crm": ["HighLevel"]},
                     "business_tools": {"crm": ["HighLevel"]}, "sales": {"ecommerce": ["Shopify"]}}),
     {"Marketing": {"HighLevel": ["marketing automation", "crm"]}, "Sales": {"Shopify": ["ecommerce"]}})
young = sa.history_frame(audit(history={"main": [{"items": [
    {"year": 2026, "month": m, "metrics": {"organic": {"etv": v, "count": c}}}
    for m, v, c in ((6, 0, 0), (7, 0.3, 1), (8, 11.8, 15), (10, 18.6, 93))]}]}))
same("changes start from the first month with data, named by it; small starts in numbers",
     (sa.change_text(young, "Traffic"), sa.change_text(young, "Keywords")), ("+18 since Jul 2026", "+92 since Jul 2026"))
same("a young site's traffic change in visits, not a percentage of almost nothing",
     signals(audit(history={"main": [{"items": [{"year": 2026, "month": m, "metrics": {"organic": {"etv": v}}}
                                                for m, v in ((7, 0.3), (10, 18.6))]}]})),
     [("Note", "Estimated organic traffic went from 0.3 to 19 visits a month since Jul 2026")])

# The estimate counts only what's still to fetch, request by request
saved_dir = core.SAVE_DIR
mkt = {"loc_code": 2840, "lang_code": "en"}
reqs = sa.requests_for("backlinks", "estimate-test.com", mkt)
near("nothing saved: both backlink requests", sa.unfetched_estimate("estimate-test.com", ["backlinks"], mkt), 0.048, 1e-9)
core.save_record({"key": core.request_key(*reqs["main"]), "module": "sa_backlinks", "result": []})
near("the summary saved: only the spam count is left", sa.unfetched_estimate("estimate-test.com", ["backlinks"], mkt),
     0.024, 1e-9)
same("so the section isn't fully saved yet", sa.saved_sections("estimate-test.com", ["backlinks"], mkt), [])
core.save_record({"key": core.request_key(*reqs["clean"]), "module": "sa_backlinks", "result": []})
same("both saved: free, and listed as saved", (sa.unfetched_estimate("estimate-test.com", ["backlinks"], mkt),
                                              sa.saved_sections("estimate-test.com", ["backlinks"], mkt)), (0.0, ["backlinks"]))
same("the spam count asks for one row, spam score under 30", reqs["clean"][1][0]["filters"],
     [["backlinks_spam_score", "<", 30]])
same("sections from saved copies of earlier days are named with their day", sa.older_sections(
    {"created": "2026-10-27T18:37:15", "fetched": {"overview": {"main": "2026-10-20T22:44:38"},
                                                   "refdomains": {"domains": "2026-10-27T18:37:09"}}}),
     [("Visibility snapshot", "2026-10-20")])
# An audit saved before sections kept their fetch time: worked out from the saved sections' labels and times
for label, when in (("Backlink profile for older.com", "2026-10-20T22:44:59"),
                    ("Top linking sites and anchors for older.com", "2026-10-27T18:37:09"),
                    ("Top linking sites and anchors for older.com", "2026-10-27T18:37:10"),
                    ("Backlink profile for older.com", "2026-10-28T09:00:00")):  # after the audit: not it
    core.save_record({"key": f"older-{when[:10]}-{when[11:13]}{when[14:16]}{when[17:19]}", "module": "sa_x",
                      "label": label, "created": when})
older_audit = {"mode": "live", "created": "2026-10-27T18:37:15", "extra": {"domain": "older.com"},
               "parts": {"backlinks": {"main": []}, "refdomains": {"domains": [], "anchors": []}}}
same("older audits: each section's day from its saved copy", sa.fetch_days(older_audit),
     {"backlinks": "2026-10-20", "refdomains": "2026-10-27"})
same("and the reused one is named", sa.older_sections(older_audit), [("Backlink profile", "2026-10-20")])
same("Sandbox audits aren't looked up", sa.fetch_days({**older_audit, "mode": "sandbox"}), {})

full = audit(overview={"main": result_of(F.OVERVIEW)}, history={"main": result_of(FA.HISTORY)},
             pages={"main": result_of(FA.PAGES)}, keywords={"main": result_of(FA.RANKED_RICH)},
             competitors={"main": result_of(F.COMP)}, backlinks={"main": result_of(FA.BL_SUMMARY)},
             linkgrowth={"main": result_of(FA.LINK_HISTORY)},
             tech={"tech": result_of(FA.TECH), "whois": result_of(FA.WHOIS)})
for s in sa.compute_signals(full):
    identifies_only(s["title"], f"{s['title']} {s['detail']}")
print("Site audit: OK")

# ---------------------------------------------------------------------------
# 4. Keyword filters, on the 8 sample keywords in tests/fixtures2.py
# ---------------------------------------------------------------------------

rows = pd.DataFrame([ke.keyword_row(i) for i in F2.ITEMS])


def keep(**changes):
    df, _ = ke.apply_spec(rows, {**ke.current_spec_defaults(), **changes})
    return sorted(df["Keyword"])


same("Quick wins: KD up to 29 and 100+ searches", keep(kd_max=29, vol_min=100), sorted([
    "how to whiten teeth at home", "does teeth whitening hurt", "teeth whitening cost", "teeth whitening kit price",
    "blanqueamiento dental"]))
same("buyer intent, main intent only", keep(intents=["Commercial", "Transactional"]), sorted([
    "teeth whitening", "teeth whitening near me", "teeth whitening cost", "teeth whitening kit price",
    "blanqueamiento dental"]))
same("buyer intent, counting secondary intent", keep(intents=["Commercial", "Transactional"], secondary=True), sorted([
    "teeth whitening", "teeth whitening near me", "teeth whitening cost", "teeth whitening kit price",
    "blanqueamiento dental", "does teeth whitening hurt"]))
same("include matches whole words only", keep(include=["whiten"]), ["how to whiten teeth at home"])
same("include a phrase", keep(include=["near me"]), ["teeth whitening near me"])
same("include all words", keep(include=["teeth", "cost"], include_mode="All words"), ["teeth whitening cost"])
same("exclude", keep(exclude=["teeth"]), ["blanqueamiento dental", "crest whitening strips"])
same("growing year over year", keep(trend="Growing"), sorted([
    "teeth whitening", "teeth whitening near me", "does teeth whitening hurt", "teeth whitening kit price",
    "crest whitening strips"]))
same("declining year over year", keep(trend="Declining"), ["how to whiten teeth at home", "teeth whitening cost"])
same("SERP has any of local pack, videos", keep(serp=["local_pack", "video"], serp_mode="Has any"), sorted([
    "teeth whitening", "teeth whitening near me", "how to whiten teeth at home"]))
same("SERP has all of local pack, people also ask", keep(serp=["local_pack", "people_also_ask"], serp_mode="Has all"),
     ["teeth whitening"])
same("SERP has no local pack", keep(serp=["local_pack"], serp_mode="Has none"), sorted([
    "how to whiten teeth at home", "does teeth whitening hurt", "teeth whitening cost", "teeth whitening kit price",
    "blanqueamiento dental", "crest whitening strips"]))
same("hide other-language keywords", "blanqueamiento dental" in keep(hide_lang=True), False)
same("low competition", keep(competition=["LOW"]), sorted([
    "how to whiten teeth at home", "does teeth whitening hurt", "blanqueamiento dental"]))
same("top pages' referring domains at most 10", keep(rd_max=10), sorted([
    "teeth whitening near me", "does teeth whitening hurt", "teeth whitening kit price", "blanqueamiento dental"]))
same("4 or more words", keep(words_min=4), sorted([
    "teeth whitening near me", "how to whiten teeth at home", "does teeth whitening hurt", "teeth whitening kit price"]))
same("CPC $1 to $3", keep(cpc_min=1.0, cpc_max=3.0), sorted([
    "teeth whitening cost", "teeth whitening kit price", "blanqueamiento dental", "crest whitening strips"]))
same("volume 1,001 to 10,000", keep(vol_min=1001, vol_max=10000), sorted([
    "teeth whitening near me", "how to whiten teeth at home", "does teeth whitening hurt", "teeth whitening cost"]))
same("a reversed range is swapped", ke.ordered(5000, 100), (100, 5000))


def conditions(node):
    if isinstance(node, list) and node and isinstance(node[0], str):
        return 1
    return sum(conditions(x) for x in node if isinstance(x, list))


spec = {**ke.current_spec_defaults(), "intents": ["Commercial", "Transactional"], "secondary": True, "vol_min": 100}
filters, sent, local = ke.build_server_filters(spec, "suggestions")
same("filters in DataForSEO's format: intent group, then volume", filters, [
    [["search_intent_info.main_intent", "in", ["commercial", "transactional"]], "or",
     ["search_intent_info.foreign_intent", "has", "commercial"], "or",
     ["search_intent_info.foreign_intent", "has", "transactional"]],
    "and", ["keyword_info.search_volume", ">=", 100]])
spec = {**ke.current_spec_defaults(), "intents": ["Commercial", "Transactional"], "secondary": True,  # 3 conditions
        "vol_min": 100, "vol_max": 5000, "kd_min": 10, "kd_max": 40,  # 4 more
        "cpc_min": 1.0, "cpc_max": 3.0}  # 2 more would make 9, over DataForSEO's limit of 8
filters, sent, local = ke.build_server_filters(spec, "suggestions")
same("rules sent to DataForSEO", sent, ["Intent", "Volume", "Keyword difficulty"])
same("rules applied after download instead", local, ["CPC"])
same("conditions sent", conditions(filters), 7)
filters, sent, local = ke.build_server_filters({**ke.current_spec_defaults(), "vol_min": 100, "words_min": 3}, "related")
same("Related searches fields start with keyword_data", filters, [["keyword_data.keyword_info.search_volume", ">=", 100]])
same("word count can't be sent for Related searches", local, ["Word count"])

market = {"loc_code": 2840, "lang_code": "en"}
settings = {"rows": 50, "hide_variants": False, "serp_info": False, "sort": "Highest volume"}
blank = ke.current_spec_defaults()
_, task, _, _ = ke.build_task("Topic ideas", [f"seed {n}" for n in range(25)], settings, blank, market)
same("Topic ideas sends at most 20 seeds", len(task["keywords"]), 20)
_, task, _, _ = ke.build_task("Exact match", ["teeth whitening"], settings, blank, market)
same("Exact match", (task["keyword"], task["exact_match"], task["limit"]), ("teeth whitening", True, 50))
_, task, _, _ = ke.build_task("Related searches", ["teeth whitening"], settings, blank, market)
same("Related searches sort field", task["order_by"], ["keyword_data.keyword_info.search_volume,desc"])
_, task, _, _ = ke.build_task("Matching terms", ["teeth whitening"], settings, {**blank, "serp": ["local_pack"]}, market)
same("a SERP features filter loads SERP data", task.get("include_serp_info"), True)
same("without split volumes nothing extra is asked for", "include_clickstream_data" in task, False)

# Split volumes (tests/fixtures2.py SPLIT_ITEMS, real numbers from a Live search)
split_on = {**settings, "split": True}
_, task, _, _ = ke.build_task("Matching terms", ["interior painting"], split_on, {**blank, "vol_min": 100}, market)
same("split volumes asked for, sorted and filtered by them",
     (task["include_clickstream_data"], task["order_by"], task["filters"]),
     (True, ["keyword_info_normalized_with_clickstream.search_volume,desc"],
      [["keyword_info_normalized_with_clickstream.search_volume", ">=", 100]]))
same("other sorts: difficulty first, then the split volume; growth stays Google's yearly change",
     [ke.build_task("Matching terms", ["x"], {**split_on, "sort": s}, blank, market)[1]["order_by"]
      for s in ("Lowest difficulty", "Fastest growing", "Highest CPC")],
     [["keyword_properties.keyword_difficulty,asc", "keyword_info_normalized_with_clickstream.search_volume,desc"],
      ["keyword_info.search_volume_trend.yearly,desc"], ["keyword_info.cpc,desc"]])
_, task, _, _ = ke.build_task("Related searches", ["x"], split_on, {**blank, "vol_min": 100}, market)
same("Related searches: the same fields under keyword_data", (task["order_by"], task["filters"]),
     (["keyword_data.keyword_info_normalized_with_clickstream.search_volume,desc"],
      [["keyword_data.keyword_info_normalized_with_clickstream.search_volume", ">=", 100]]))
split_rows = {r["Keyword"]: r for r in (ke.keyword_row(i) for i in F2.SPLIT_ITEMS)}
same("Volume is the keyword's own share, with Google's grouped figure beside it",
     [(k, split_rows[k]["Volume"], split_rows[k]["Google volume"]) for k in ("interior painting", "painting interior")],
     [("interior painting", 39950, 90500), ("painting interior", 49, 90500)])
same("the trend follows the split volume, September 2025 to August 2026", split_rows["interior painting"]["Trend"],
     [17219, 12529, 48803, 11709, 11635, 7052, 44785, 64079, 97871, 10736, 13081, 11963])
plain = ke.keyword_row(F2.ITEMS[0])
same("loaded without split volumes: Google's figure, no second column", (plain["Volume"], plain["Google volume"]), (40500, None))
nulls = ke.keyword_row({**F2.ITEMS[0], "keyword_info_normalized_with_clickstream": {"search_volume": None}})
same("a keyword with no split figure keeps Google's", (nulls["Volume"], nulls["Google volume"]), (40500, None))
kept, _ = ke.apply_spec(pd.DataFrame(split_rows.values()), {**ke.current_spec_defaults(), "vol_min": 100})
same("volume filter on the loaded keywords uses the split volume (painting interior's 49 is out, its 90,500 "
     "grouped figure doesn't count)", sorted(kept["Keyword"]), ["interior painting", "interior painting contract",
                                                                 "interior painting near me"])
print("Keyword filters: OK")

# Competitors and keyword gap: Google's organic results only. DataForSEO's default also counts Google Ads.
import renderers

rows_gap, ads = renderers.gap_rows({"result": result_of(F.GAP)})
same("gap: the organic keyword kept, the ad-only one left out (tests/fixtures.py)",
     ([(r["Keyword"], r["Their position"], r["Their traffic"]) for r in rows_gap], ads),
     ([("dentist open saturday", 4, 88)], 1))
same("which requests asked for organic results only", [renderers.organic_only(r) for r in (
    {"payload": [{"target": "client.com", "item_types": ["organic"]}]},  # asked for organic only
    {"payload": [{"target": "client.com"}]},                             # saved before the change
    {"result": []})],                                                    # a site audit section: request not kept
     [True, False, None])
same("site audit competitors section, organic only",
     sa.requests_for("competitors", "client.com", {"loc_code": 2840, "lang_code": "en"})["main"][1][0]["item_types"],
     ["organic"])
print("Competitors and gap: OK")

# ---------------------------------------------------------------------------
# 5. Local rank grid
# ---------------------------------------------------------------------------

points = lg.grid_points(44.9483, -93.3480, 3, 1.0)
ranks = [1, 2, 3, 5, 12, None, None, 1, "error"]  # None: not in the top 20. "error": no data for that point.
grid = {"scan_id": "t", "extra": {"points": points}, "results": {}}
for p, rank in zip(points, ranks):
    grid["results"][lg.tag_for("t", 0, p["row"], p["col"])] = (
        {"rank": None, "items": [], "error": "No data"} if rank == "error" else {"rank": rank, "items": []})
m = lg.metrics(grid, 0)
same("points, measured (errors left out), found", (m["points"], m["measured"], m["found"]), (9, 8, 6))
same("SoLV: 4 of 8 measured points in the top 3", m["solv"], 50.0)
same("ARP: average of 1, 2, 3, 5, 12 and 1", m["arp"], 4.0)
same("ATRP: misses count as 21, so 66 / 8", m["atrp"], 8.25)
same("top 3 and top 10", (m["top3"], m["top10"]), (4, 5))
near("cost, 5x5, 1 keyword, Standard", lg.estimate(5, 1, "Standard"), 0.015, 1e-9)
near("cost, 9x9, 2 keywords, Standard", lg.estimate(9, 2, "Standard"), 0.0972, 1e-9)
near("cost, 9x9, 2 keywords, Priority", lg.estimate(9, 2, "Priority"), 0.1944, 1e-9)
same("pin colour bands", [lg.band(r)[0] for r in (1, 3, 4, 6, 7, 10, 11, 20, None)], [
    "1 to 3", "1 to 3", "4 to 6", "4 to 6", "7 to 10", "7 to 10", "11 to 20", "11 to 20", "Not in top 20"])

for lat in (44.9483, -33.8688, 64.1466):  # Minneapolis area, Sydney, Reykjavik
    for size, spacing in ((5, 1.609344), (9, 2.5)):
        pts = lg.grid_points(lat, -93.348, size, spacing)
        mid = pts[int(len(pts) / 2)]
        same(f"centre point sits on the business ({lat})", (mid["lat"], mid["lng"]), (lat, -93.348))
        for a, b in ((pts[0], pts[1]), (pts[0], pts[size]), (pts[-2], pts[-1]), (pts[-1 - size], pts[-1])):
            near(f"spacing on the real shape of the Earth, latitude {lat}, {size}x{size}", geodesic_km(a, b),
                 spacing, spacing * 0.0001)

ours = {"cid": "111", "name": "Client Dental"}
match, how = lg.find_match([{"name": "Client Dental", "cid": "999", "rank": 1},
                            {"name": "Client Dental Studio", "cid": "111", "rank": 4}], ours)
same("listing id beats a look-alike name", (match["rank"], how), (4, "Google listing id"))
match, how = lg.find_match([{"name": "CD", "domain": "www.clientdental.com", "rank": 3}],
                           {"domain": "clientdental.com", "name": "Client Dental"})
same("website match when there's no listing id", (match["rank"], how), (3, "website"))
match, how = lg.find_match([{"name": "Client  Dental!", "rank": 2}], {"name": "client dental"})
same("exact name is the last resort (case and punctuation ignored)", (match["rank"], how), (2, "exact name"))
same("no match", lg.find_match([{"name": "Other Dental", "rank": 1}], ours), (None, None))
dr = {"name": "Dr. Jane Smith DDS", "cid": "222", "domain": "clientdental.com", "rank": 1}
branch = {"name": "Client Dental", "cid": "333", "domain": "www.clientdental.com", "rank": 2}
practice = {"cid": "111", "name": "Client Dental", "domain": "clientdental.com"}
same("with the client's listing id known, a dentist's own listing or a branch with its website and name isn't the client",
     lg.find_match([dr, branch], practice), (None, None))
same("and the client's own listing is found below them", lg.find_match([dr, branch, {**branch, "cid": "111", "rank": 7}], practice)[0]["rank"], 7)
no_id = {"name": "Client Dental", "domain": "clientdental.com"}
same("without a listing id, the listing with the website and the name comes first",
     (lg.find_match([dr, {**branch, "cid": None}], no_id)[0]["rank"], lg.find_match([dr, {**branch, "cid": None}], no_id)[1]),
     (2, "website and name"))
same("a shared host like a Facebook page isn't a shared website",
     ([lg.same_website({"domain": d}, {"domain": "facebook.com"}) for d in ("facebook.com", "m.facebook.com")],
      lg.same_website({"domain": "www.facebook.com"}, {"domain": "m.facebook.com"}),
      lg.find_match([{"name": "Corner Bakery", "domain": "facebook.com", "rank": 1}], {"name": "Client Cakes", "domain": "facebook.com"})),
     ([False, False], False, (None, None)))
same("the client's own site and its subdomains are", [lg.same_website({"domain": d}, {"domain": "clientdental.com"})
                                                     for d in ("www.clientdental.com", "smile.clientdental.com", "notclientdental.com")],
     [True, True, False])


def maps_point(*rows):
    return [{"items": [{"type": "maps_search", "rank_group": n, "title": t, "cid": c, "domain": d}
                       for n, (t, c, d) in enumerate(rows, 1)]}]


only_dr = lg.parse_point(maps_point(("Dr. Jane Smith DDS", "222", "clientdental.com"), ("Lakeside", "9", "lakeside.com")), practice)
same("a grid point showing only the dentist's own listing: the practice isn't in the top 20 there",
     (only_dr["rank"], only_dr["matched_by"]), (None, None))
both = lg.parse_point(maps_point(("Dr. Jane Smith DDS", "222", "clientdental.com"), ("Client Dental", "111", "clientdental.com")),
                      practice)
same("with the practice below it: the practice's own rank", (both["rank"], both["matched_by"]), (2, "Google listing id"))
scan = {"scan_id": "s1", "results": {lg.tag_for("s1", 0, 0, 0): both, lg.tag_for("s1", 0, 0, 1): only_dr},
        "extra": {"business": practice, "points": [{"row": 0, "col": 0, "lat": 1, "lng": 1}, {"row": 0, "col": 1, "lat": 1, "lng": 2}]}}
same("grid competitors: only the practice's own listing is marked as the client's",
     dict(zip(lg.competitors(scan, 0)["Business"], lg.competitors(scan, 0)["Yours"])),
     {"Dr. Jane Smith DDS": False, "Client Dental": True, "Lakeside": False})
import lg_report
same("map pin hover card: only the practice in bold",
     re.findall(r"<b>([^<]+)</b>", lg_report.tip_html({"shown": 2, "label": "", "row": 0, "col": 0}, both, practice)),
     ["Rank 2", "Client Dental"])
same("a point's results table: only the practice marked", lg_report.point_table(both, practice)["Yours"].tolist(), [False, True])

cid = "4527791366812345678"
link = (HTTPS + "www.google.com/maps/place/Client+Dental/@44.95,-93.35,17z/data=!4m6!3m5!1s0x52b3aa:0x"
        + format(int(cid), "x") + "!8m2!3d44.9483!4d-93.348")
biz, problem = lg.business_from_link(link)
same("Maps link: name, listing id, and the pin (not the map view)", (biz["name"], biz["cid"], biz["lat"], biz["lng"]),
     ("Client Dental", cid, 44.9483, -93.348))
has("a map view isn't a business", lg.business_from_link(HTTPS + "www.google.com/maps/@44.95,-93.35,15z")[1],
    "not a business listing")
has("text that isn't a link", lg.business_from_link("not a link")[1], "no map position")
print("Local rank grid: OK")

# ---------------------------------------------------------------------------
# 6. DataForSEO connection: helpers, and one retry for DataForSEO's temporary faults
# ---------------------------------------------------------------------------

same("clean domain", core.clean_domain(HTTPS + "www.Client.com/page?x=1"), "client.com")
same("a subdomain counts as the client", core.domain_matches("blog.client.com", "client.com"), True)
same("a look-alike domain doesn't", core.domain_matches("notclient.com", "client.com"), False)
same("full address for a domain", core.url_for("client.com"), SITE + "/")

PATH = "/v3/dataforseo_labs/google/domain_rank_overview/live"
BATCH = "/v3/serp/google/maps/tasks_ready"


def fault(code, message="Internal Error."):
    return harness.Resp({"status_code": code, "status_message": message, "cost": 0, "tasks": []})


def task_fault(code, message):
    return harness.Resp({"status_code": 20000, "cost": 0, "tasks": [{"status_code": code, "status_message": message,
                                                                     "result": None}]})


def attempt(path, replies, call):
    """Queue the replies, run the call, and return (requests sent, "answer" or "error <code>", the error if any)."""
    harness.QUEUE[path] = list(replies)
    before = len([c for c in harness.CALLS if c[0].endswith(path)])
    try:
        out, err = call(), None
        outcome = "empty answer" if isinstance(out, dict) and out.get("result") == [] else "answer"
    except core.DataForSEOError as error:
        err = error
        outcome = f"error {err.code}"
    harness.QUEUE.pop(path, None)
    return len([c for c in harness.CALLS if c[0].endswith(path)]) - before, outcome, err


def overview_call():
    return core.call_api(PATH, [{"target": "client.com"}])


sent, outcome, _ = attempt(PATH, [fault(50000)], overview_call)
same("a temporary fault is tried once more, then works", (sent, outcome), (2, "answer"))
sent, outcome, _ = attempt(PATH, [task_fault(50301, "Internal Error.")], overview_call)
same("a temporary fault inside the task is retried too", (sent, outcome), (2, "answer"))
sent, outcome, err = attempt(PATH, [fault(50000), fault(50301)], overview_call)
same("two temporary faults in a row: two tries, then an error", (sent, outcome), (2, "error 50301"))
has("the error says it isn't charged", str(err), "aren't charged")
sent, outcome, _ = attempt(PATH, [fault(40210, "Not enough funds.")], overview_call)
same("low balance isn't retried", (sent, outcome), (1, "error 40210"))
sent, outcome, _ = attempt(PATH, [task_fault(40101, "Internal SE Server Error.")], overview_call)
same("a Google error isn't retried here (DataForSEO already retried it)", (sent, outcome), (1, "error 40101"))
sent, outcome, _ = attempt(PATH, [requests.exceptions.Timeout()], overview_call)
same("a timeout isn't retried, as it may already have been charged", (sent, outcome), (1, "error timeout"))
sent, outcome, _ = attempt(PATH, [task_fault(40102, "No Search Results.")], overview_call)
same("no results (40102) is an empty answer, not an error", (sent, outcome), (1, "empty answer"))
sent, outcome, _ = attempt(BATCH, [fault(50000)], lambda: core.call_api_batch(BATCH, method="GET"))
same("batched requests are retried too", (sent, outcome), (2, "answer"))
print("DataForSEO connection: OK")

# ---------------------------------------------------------------------------
# 7. Teamwork task text
# ---------------------------------------------------------------------------

same("Teamwork priorities", tw.PRIORITY, {"Critical": "high", "High": "high", "Medium": "medium", "Low": "low"})
sample = {"what": "Pages with an empty or missing title tag.", "impact": "Google writes its own title.",
          "severity": "Critical", "category": "Titles and metadata",
          "affected": [{"URL": f"{SITE}/page-{n}/", "Evidence": "No title"} for n in range(30)]}
text = tw.task_text(sample, "client.com", "12 Oct 2026, 10:00")
lines = text.splitlines()
same("task text opens with What", lines[0], "What: Pages with an empty or missing title tag.")
has("then Impact", text, "Impact: Google writes its own title.")
has("then Where, with the count", text, "Where (30 affected):")
same("25 full URLs with evidence, then how many more", (lines.count(f"- {SITE}/page-0/  (No title)"),
                                                         len([x for x in lines if x.startswith("- " + SITE)]),
                                                         "- and 5 more in the dashboard's affected URLs download" in lines),
     (1, 25, True))
identifies_only("task text", text)
print("Teamwork: OK")

# ---------------------------------------------------------------------------
# 8. Cost estimates and the balance check
# ---------------------------------------------------------------------------

near("50 keywords from DataForSEO Labs (a real saved Live search cost $0.0180)", core.labs_estimate(50), 0.018, 1e-9)
near("11 competitors", core.labs_estimate(11), 0.01332, 1e-9)
near("100 Google results on Live: 10 pages of 10", core.SERP_LIVE_PAGE * 10, 0.02, 1e-9)
same("enough balance", core.funds_problem(0.018, 0.24, True), None)
same("exactly enough", core.funds_problem(0.24, 0.24, True), None)
same("Sandbox never blocks", core.funds_problem(5.0, 0.24, False), None)
same("unknown balance never blocks", core.funds_problem(5.0, None, True), None)
same("nothing to pay", core.funds_problem(0, 0.0, True), None)
has("not enough: says the cost and the balance", core.funds_problem(0.102, 0.05, True),
    "This would cost about $0.1020, which is more than the credit left on the DataForSEO account.")
same("the amount left isn't shown, however small", "0.0012" in core.funds_problem(0.002, 0.0012, True), False)
print("Cost estimates: OK")

# ---------------------------------------------------------------------------
# 9. Keyword lists
# ---------------------------------------------------------------------------

import numpy as np
import keyword_lists as kl

pick = [{"Keyword": "teeth whitening", "Intent": ["Commercial"], "Volume": np.int64(40500), "KD": np.float64(55),
         "CPC": 3.5, "Competition": "High", "Words": 2, "YoY %": float("nan"), "Trend": [1, 2, 3]},
        {"Keyword": "teeth whitening cost", "Intent": [], "Volume": 6600, "KD": None, "CPC": 2.8, "Competition": None,
         "Words": 3, "YoY %": -8}]
same("new list: both added", kl.add("  Client   Dental ", pick, "United States", "English", "Live", "Matching terms"),
     (2, 0))
saved = kl.load()
same("list name tidied", list(saved), ["Client Dental"])
row = saved["Client Dental"]["keywords"][0]
same("numbers saved as plain values, blanks as empty", (row["Volume"], row["KD"], row["YoY %"], "Trend" in row),
     (40500, 55.0, None, False))
same("where it came from", (row["Country"], row["Data"], row["Source"]), ("United States", "Live", "Matching terms"))
same("no split volume loaded: no Google figure kept", row["Google volume"], None)
kl.add("Painting", [{**split_rows["painting interior"], "Volume": np.int64(49), "Google volume": np.int64(90500)}],
       "United States", "English", "Live", "Matching terms")
same("a split volume is kept with Google's grouped figure", [(k["Volume"], k["Google volume"]) for k in kl.load()["Painting"]["keywords"]],
     [(49, 90500)])
kl.delete("Painting")
newer = [{**pick[0], "Volume": 41000}]
same("same keyword again: updated, not doubled", kl.add("Client Dental", newer, "United States", "English", "Live", "x"),
     (0, 1))
same("updated numbers kept", kl.load()["Client Dental"]["keywords"][0]["Volume"], 41000)
same("same keyword, another country: a separate entry", kl.add("Client Dental", newer, "Canada", "English", "Live", "x"),
     (1, 0))
same("removing by keyword and country", kl.remove("Client Dental", [{"Keyword": "teeth whitening", "Country": "Canada"}]), 1)
same("what's left", [(k["Keyword"], k["Country"]) for k in kl.load()["Client Dental"]["keywords"]],
     [("teeth whitening", "United States"), ("teeth whitening cost", "United States")])
try:
    kl.add("   ", pick, "United States", "English", "Live", "x")
    raise AssertionError("a list with no name was accepted")
except ValueError as err:
    has("a new list needs a name", str(err), "name")
kl.add("Other client", pick[:1], "United States", "English", "Sandbox", "x")
try:
    kl.rename("Client Dental", "Other client")
    raise AssertionError("renaming onto an existing list was accepted")
except ValueError as err:
    has("rename can't overwrite another list", str(err), "already a list")
same("rename", kl.rename("Client Dental", "Client Dental SEO"), "Client Dental SEO")
kl.delete("Other client")
same("lists after rename and delete", kl.names(), ["Client Dental SEO"])
print("Keyword lists: OK")

# ---------------------------------------------------------------------------
# 10. Business Profile audit, on the sample profile in tests/fixtures_gbp.py
# ---------------------------------------------------------------------------

import copy
import statistics
import fixtures_gbp as FG
import fixtures_lg as FL
import gbp_audit as gbp
import nap_check as nap

near("audit cost, 50 reviews: profile 0.0054, Maps 0.002, reviews 5 x 0.0015, posts 0.003 + 0.0015, "
     "NAP search 2 x 0.002 + 8 pages x 0.00015", gbp.estimate(50), 0.0246, 1e-9)
near("audit cost without the NAP check", gbp.estimate(50, check_nap=False), 0.0194, 1e-9)
near("audit cost, 20 reviews", gbp.estimate(20), 0.0201, 1e-9)
same("Maps link for a listing", gbp.maps_url("123"), HTTPS + "www.google.com/maps?cid=123")
same("listing targeted by its Google id", gbp.target_of({"cid": "123", "name": "X"}), "cid:123")

maps_items = items_of(FL.point_result(44.9483, -93.348, "Dentist"))
harness.CALLS.clear()
nap_part, nap_cost, nap_notes = nap.run(FG.PROFILE, {"loc_code": 2840, "lang_code": "en"}, core.LIVE_HOST)
base = {"extra": {"business": {"cid": FL.CLIENT["cid"], "name": "Client Dental"}, "keyword": "Dentist", "nap": True},
        "parts": {"profile": FG.PROFILE, "maps": maps_items, "reviews": {"items": FG.REVIEWS, "count": 512},
                  "posts": {"items": FG.POSTS, "count": None}, "nap": nap_part}, "notes": []}


def audit_of(**changes):
    rec = copy.deepcopy(base)
    for key, value in changes.items():
        part, field = key.split("__") if "__" in key else ("profile", key)
        if part == "profile":
            rec["parts"]["profile"][field] = value
        else:
            rec["parts"][part] = value
    return rec


def found(rec):
    return sorted((f["id"], f["severity"]) for f in gbp.build_findings(rec)[0])


rs = gbp.review_stats(base)
same("reviews: 3 of 10 have a reply", rs["reply_rate"], 30.0)
same("reply time is no longer measured", "median_reply_days" in rs, False)
same("reviews: newest 3 days ago, 6 in the last 90 days", (rs["newest_days"], rs["last_90"]), (3, 6))
same("reviews: the 1 star and the 2 star have no reply", [gbp.stars(r) for r in rs["unanswered_negative"]], [1, 2])
ps = gbp.post_stats(base)
same("posts: 2, latest 45 days ago", (ps["count"], ps["latest_days"], ps["last_90"]), (2, 45, 2))
position, rivals = gbp.comparison(base)
same("the client's own map position", position, next(i["rank_group"] for i in maps_items if i["cid"] == FL.CLIENT["cid"]))
same("the top 5 competitors, in map order, without the client", [r["Business"] for r in rivals],
     [i["title"] for i in maps_items if i["cid"] != FL.CLIENT["cid"]][:5])

findings, passed = gbp.build_findings(base)
same("sample profile findings", sorted((f["id"], f["severity"]) for f in findings), sorted([
    ("unanswered_negative", "High"), ("nap_listings", "High"), ("few_photos", "Medium"), ("single_category", "Medium"),
    ("low_reply_rate", "Medium"), ("short_description", "Low"), ("no_logo", "Low"), ("stale_posts", "Low")]))
same("profile score: 100 - 8 x 2 - 3 x 3 - 1 x 3", (ta.score(findings), ta.grade(ta.score(findings))), (72, "C"))
same("checks that passed (26 ran)", len(passed), 18)
same("the reply time check is gone", "slow_replies" in {f["id"] for f in findings + passed}, False)
same("category grades", [(c["Category"], c["Score"], c["Findings"]) for c in gbp.category_scores(findings, passed)],
     [("Profile basics", 95, 3), ("Reviews", 89, 2), ("Photos and posts", 96, 2), ("Local competition", 100, 0),
      ("Name, address and phone", 92, 1)])
by_id = {f["id"]: f for f in findings}
same("unanswered low ratings point at the reviews themselves", [a["URL"] for a in by_id["unanswered_negative"]["affected"]],
     [HTTPS + "www.google.com/maps/reviews/client-dental-review-3", HTTPS + "www.google.com/maps/reviews/client-dental-review-6"])
has("with the stars, age and text", by_id["unanswered_negative"]["affected"][0]["Evidence"],
    '1 star, 20 days ago: "Waited an hour past my appointment time."')
same("profile findings point at the full Maps link", by_id["few_photos"]["affected"][0]["URL"],
     HTTPS + "www.google.com/maps?cid=" + FL.CLIENT["cid"])
has("photos compared with the competitors", by_id["few_photos"]["affected"][0]["Evidence"],
    f"6 photos; the competitors' median is {core.fmt_int(statistics.median(r['Photos'] for r in rivals))}")
has("reply rate evidence", by_id["low_reply_rate"]["affected"][0]["Evidence"], "3 of the newest 10 reviews have a reply (30%)")

same("unclaimed", ("unclaimed", "Critical") in found(audit_of(is_claimed=False)), True)
closed = {"work_hours": {"current_status": "closed_forever", "timetable": FG.PROFILE["work_time"]["work_hours"]["timetable"]}}
same("permanently closed", ("closed", "Critical") in found(audit_of(work_time=closed)), True)
closed["work_hours"]["current_status"] = "temporarily_closed"
same("temporarily closed", ("closed", "High") in found(audit_of(work_time=closed)), True)
same("no hours, website or phone", {("no_hours", "High"), ("no_website", "High"), ("no_phone", "High")} <=
     set(found(audit_of(work_time=None, url=None, domain=None, phone=None))), True)
rival_rating = statistics.median(r["Rating"] for r in rivals)
behind = audit_of(rating={"value": round(rival_rating - 0.5, 1), "votes_count": 512})
same("0.5 stars behind the competitors", ("rating_below_competitors", "Medium") in found(behind), True)
close = audit_of(rating={"value": round(rival_rating - 0.2, 1), "votes_count": 512})
same("0.2 stars behind isn't flagged", ("rating_below_competitors", "Medium") in found(close), False)
outside = [{**i, "rank_group": 5} if i["cid"] == FL.CLIENT["cid"] else i for i in maps_items]
same("position 5: outside the top 3", ("map_position", "Medium") in found(audit_of(maps__maps=outside)), True)
missing = [i for i in maps_items if i["cid"] != FL.CLIENT["cid"]]
same("not in the top 20", ("map_position", "High") in found(audit_of(maps__maps=missing)), True)
other = [{**i, "category": "Cosmetic dentist"} if i["cid"] != FL.CLIENT["cid"] else i for i in maps_items]
same("top results use another primary category", ("category_mismatch", "Low") in found(audit_of(maps__maps=other)), True)


# Other listings with the client's website. Hand-built map: 1 a dentist's own listing and 3 another branch, both
# linking to clientdental.com (one with www.), 2 and 5 competitors, the client at 4.
def listing_on_map(title, cid, domain, rank):
    return FL.item({**FL.COMPETITORS[0], "title": title, "cid": cid, "place_id": "ChIJ" + cid, "domain": domain}, rank)


shared_map = [listing_on_map("Dr. Jane Smith DDS", "7001", "clientdental.com", 1), FL.item(FL.COMPETITORS[0], 2),
              listing_on_map("Client Dental Edina", "7003", "www.clientdental.com", 3), FL.item(FL.CLIENT, 4),
              FL.item(FL.COMPETITORS[1], 5)]
listed = gbp.map_listings(audit_of(maps__maps=shared_map))
same("the client's position comes from its own listing id, not from a listing with its website",
     (listed["position"], [r["Business"] for r in listed["rivals"]],
      [(r["Position"], r["Business"], r["Website"]) for r in listed["related"]]),
     (4, ["Lakeside Family Dentistry", "Park Dental Excelsior"],
      [(1, "Dr. Jane Smith DDS", "clientdental.com"), (3, "Client Dental Edina", "clientdental.com")]))
shared_audit = {f["id"]: f for f in gbp.build_findings(audit_of(maps__maps=shared_map))[0]}
same("outside the top 3, and the listings above it with the same website named",
     (shared_audit["map_position"]["severity"], shared_audit["map_position"]["affected"][0]["Evidence"]),
     ("Medium", "Position 4; Dr. Jane Smith DDS, a separate listing with the same website, is at position 1; "
                "Client Dental Edina, a separate listing with the same website, is at position 3"))
below = [listing_on_map("Dr. Jane Smith DDS", "7001", "clientdental.com", 1), FL.item(FL.COMPETITORS[0], 2),
         FL.item(FL.COMPETITORS[1], 3), FL.item(FL.CLIENT, 4), listing_on_map("Client Dental Edina", "7003", "clientdental.com", 5)]
same("only the listings above the client are named (the branch at 5 isn't)",
     {f["id"]: f for f in gbp.build_findings(audit_of(maps__maps=below))[0]}["map_position"]["affected"][0]["Evidence"],
     "Position 4; Dr. Jane Smith DDS, a separate listing with the same website, is at position 1")
gone = {f["id"]: f for f in gbp.build_findings(audit_of(maps__maps=[i for i in shared_map if i["cid"] != FL.CLIENT["cid"]]))[0]}
same("the client missing: not in the top 20, even with a listing with its website at 1",
     (gone["map_position"]["severity"], gone["map_position"]["affected"][0]["Evidence"].split(";")[0]),
     ("High", "Not in the top 20"))
first = [FL.item(FL.CLIENT, 1), listing_on_map("Dr. Jane Smith DDS", "7001", "clientdental.com", 2)]
same("the client at 1, its dentist's listing at 2: top 3, the check passes",
     (gbp.map_listings(audit_of(maps__maps=first))["position"],
      "map_position" in {f["id"] for f in gbp.build_findings(audit_of(maps__maps=first))[1]}), (1, True))
on_facebook = audit_of(maps__maps=[FL.item(FL.CLIENT, 2), listing_on_map("Corner Bakery", "7009", "www.facebook.com", 1)],
                       domain="facebook.com")
same("a Facebook page as the website isn't shared with every other Facebook page", (
    [r["Business"] for r in gbp.map_listings(on_facebook)["rivals"]], gbp.map_listings(on_facebook)["related"]),
     (["Corner Bakery"], []))
no_reviews = gbp.build_findings(audit_of(reviews__reviews=None))
same("reviews that didn't load: their checks are left out, not passed",
     {"unanswered_negative", "low_reply_rate", "no_recent_reviews"} & {f["id"] for f in sum(no_reviews, [])}, set())

# The city and the service in reviews (tests/fixtures_gbp.py: reviews 1 and 10 name the city, 1, 5 and 10 the service,
# review 7 has no text)
rm = gbp.review_mentions(base)
same("words looked for: the city, and the main keyword or categories", (rm["places"], rm["services"]),
     (["St Louis Park"], ["dentist"]))
same("reviews with text, naming the city, naming the service", (rm["written"], rm["place"], rm["service"]), (9, 2, 3))
same("which reviews name what", [i + 1 for i, f in enumerate(rm["found"]) if f], [1, 5, 10])
same("Saint is read as St, and plurals count", rm["found"][9], ["St Louis Park", "dentist"])
same("whole words only: dentistry isn't dentist", (gbp.mentions("Great dentistry", "dentist"),
                                                   gbp.mentions("two dentists", "dentist")), (False, True))
same("place names written either way", (gbp.mentions("Best dentist in St. Paul", "Saint Paul"),
                                        gbp.mentions("A great office in West Nyack", "West Nyack")), (True, True))
long_kw = audit_of()
long_kw["extra"]["keyword"] = "best emergency dentist St. Louis Park MN"
same("keyword turned into the service: the city, state code and filler words dropped", gbp.mention_terms(long_kw),
     (["St Louis Park"], ["emergency dentist", "Dentist"]))
no_city = audit_of(reviews__reviews={"items": [{**r, "review_text": (r["review_text"] or "").replace("Saint Louis Park", "town")
                                                                 .replace("St Louis Park", "town") or None} for r in FG.REVIEWS]})
same("no review names the city", ("reviews_no_place", "Low") in found(no_city), True)
has("with the count", {f["id"]: f for f in gbp.build_findings(no_city)[0]}["reviews_no_place"]["affected"][0]["Evidence"],
    "0 of 9 reviews with text mention St Louis Park")
one_in_ten = audit_of(reviews__reviews={"items": [{**r, "review_text": "Nice visit."} for r in FG.REVIEWS[:9]]
                                                 + [{**FG.REVIEWS[0], "review_text": "Best dentist in St Louis Park."}]})
same("1 in 10 isn't under 1 in 10", {"reviews_no_place", "reviews_no_service"} & {f["id"] for f in gbp.build_findings(one_in_ten)[0]}, set())
same("2 in 10 pass in the sample", {"reviews_no_place", "reviews_no_service"} <= {p["id"] for p in passed}, True)
few = audit_of(reviews__reviews={"items": FG.REVIEWS[:4], "count": 512})
same("under 5 reviews with text: not judged", {"reviews_no_place", "reviews_no_service"} & {f["id"] for f in sum(gbp.build_findings(few), [])}, set())

# The top 4 competitors' categories, on four hand-made listings
cat_maps = [{**maps_items[0], "rank_group": 1, "cid": FL.CLIENT["cid"], "title": "Client Dental"}] + [
    {**maps_items[1], "rank_group": n, "cid": str(700 + n), "place_id": f"cat{n}", "title": title, "domain": f"cat{n}.com",
     "category": primary, "additional_categories": extra}
    for n, title, primary, extra in [(2, "A Dental", "Dentist", ["Cosmetic dentist", "Emergency dental service"]),
                                     (3, "B Smiles", "Cosmetic dentist", ["Dentist"]),
                                     (4, "C Dental", "Dentist", ["Emergency dental service"]),
                                     (5, "D Ortho", "Orthodontist", None),
                                     (6, "E Dental", "Dentist", ["Cosmetic dentist"])]]
cat_rec = audit_of(maps__maps=cat_maps)
rows, shared = gbp.competitor_categories(cat_rec)
same("the top 4 competitors only, in map order", [r["Business"] for r in rows], ["A Dental", "B Smiles", "C Dental", "D Ortho"])
same("categories each lists that this profile (Dentist) doesn't", [r["Not on this profile"] for r in rows],
     [["Cosmetic dentist", "Emergency dental service"], ["Cosmetic dentist"], ["Emergency dental service"], ["Orthodontist"]])
same("listed by 2 or more of them: Cosmetic (A, B), Emergency (A, C); Orthodontist only by D", shared,
     [("Cosmetic dentist", 2), ("Emergency dental service", 2)])
cat_finding = {f["id"]: f for f in gbp.build_findings(cat_rec)[0]}.get("missing_categories")
same("flagged, Low", cat_finding and cat_finding["severity"], "Low")
has("with each category and how many", cat_finding["affected"][0]["Evidence"],
    "Cosmetic dentist (2 of the top 4); Emergency dental service (2 of the top 4)")
has_both = audit_of(maps__maps=cat_maps, additional_categories=["Cosmetic dentist", "Emergency dental service"])
same("not flagged once the profile lists them", ("missing_categories", "Low") in found(has_both), False)
same("sample: only 1 of the top 4 lists Cosmetic dentist, so it passes", "missing_categories" in {p["id"] for p in passed}, True)

# Name, address and phone: the pieces, then the sample (tests/fixtures_gbp.py)
same("plain text for comparing", nap.plain("4930 Excelsior Boulevard, Saint Louis Park & Co."),
     "4930 excelsior blvd st louis park and co")
same("same phone, written differently", [nap.same_phone("+1 952-555-0100", x) for x in
                                         ("(952) 555-0100", "952.555.0100", "+19525550100", "(952) 555-0199")],
     [True, True, True, False])
same("UK numbers with and without the country code", nap.same_phone("+44 20 3034 0421", "020 3034 0421"), True)
same("street from the profile: number and first street word", nap.street_of(FG.PROFILE), ("4930", "excelsior"))
same("suite and direction left out", nap.street_of({"address": "250 W Nyack Rd #200, West Nyack, NY 10994"}), ("250", "nyack"))
same("street found however it's written", [nap.street_shown(("4930", "excelsior"), x) for x in
                                          ("4930 Excelsior Boulevard", "4930 W. Excelsior Blvd", "5000 Excelsior Blvd")],
     [True, True, False])
same("number after the street name, as in Europe", nap.street_shown(("50", "vesivärava"), "Vesivärava tn 50-201, Tallinn"), True)
same("directory names, subdomains included", [nap.directory_of(d) for d in ("m.yelp.com", "www.bbb.org", "clientdental.com")],
     ["Yelp", "BBB", None])
listings = nap.find_listings(FG.NAP_ITEMS, FG.PROFILE)
same("listings found: Google's Find results on box first, one per site, own site, news, category pages left out, "
     "6 at most", [(x["source"], x["url"]) for x in listings],
     [("Yelp", FG.YELP), ("Facebook", FG.FACEBOOK), ("Yellow Pages", FG.YP), ("Healthgrades", FG.HEALTHGRADES),
      ("BBB", FG.BBB), ("MapQuest", FG.MAPQUEST)])
same("a directory page without the business name isn't its listing", [x["source"] for x in nap.find_listings(
    [FG.NAP_ITEMS[-1], FG.NAP_ITEMS[-2]], FG.PROFILE)], ["Zocdoc"])
same("the client's own site in Google's box isn't a listing", nap.find_listings([{"type": "find_results_on", "items": [
    FG.found_on("Client Dental | Home", "clientdental.com", FG.SITE, "clientdental.com")]}], FG.PROFILE), [])
facts = nap.page_facts(FG.PAGES[FG.SITE])
same("contact page found from the home page links", nap.contact_page(FG.SITE, facts["links"]), FG.CONTACT)
same("phones on a page: listed, linked and written, each once", facts["phones"], ["+19525550100"])
same("one search: the business name and city, top 20", [c[1][0] for c in harness.CALLS if "organic/live" in c[0]],
     [{"keyword": "Client Dental St Louis Park", "location_code": 2840, "language_code": "en", "depth": 20}])
same("pages read: home, contact, then the 6 listings", sorted(c[1][0]["url"] for c in harness.CALLS if "content_parsing" in c[0]),
     sorted([FG.SITE, FG.CONTACT, FG.YELP, FG.FACEBOOK, FG.YP, FG.HEALTHGRADES, FG.BBB, FG.MAPQUEST]))
near("NAP cost: search 0.004 + 8 pages x 0.00015", nap_cost, 0.0052, 1e-9)
same("each page compared with the profile: (source, address, phone)",
     [(x["source"], x.get("address"), x.get("phone")) for x in nap_part["pages"]],
     [("Website", "Matches", "Matches"), ("Website", "Matches", "Matches"), ("Yelp", "Matches", "Matches"),
      ("Facebook", None, None), ("Yellow Pages", "Matches", "Differs"), ("Healthgrades", "Differs", "Matches"),
      ("BBB", "Not found", "Not found"), ("MapQuest", "Matches", "Matches")])
same("the page that blocked the reader, even though it sent an error page", (nap_part["pages"][3]["read"],
     nap_part["pages"][3]["why"]), (False, "The site answered with HTTP 403"))
same("an address in another city isn't taken for the business's", (nap_part["pages"][6]["address"],
     nap_part["pages"][6]["address_seen"]), ("Not found", ""))
same("listings with a different phone or address", [a["URL"] for a in by_id["nap_listings"]["affected"]], [FG.YP, FG.HEALTHGRADES])
same("with what each shows and what the profile has", [a["Evidence"] for a in by_id["nap_listings"]["affected"]],
     ["Yellow Pages: phone shown (952) 555-0199; the profile has +1 952-555-0100",
      'Healthgrades: address shown "5000 Excelsior Blvd, St Louis Park, MN 55416"; the profile has 4930 Excelsior Blvd'])
same("the website shows both, so it passes", "nap_website" in {p["id"] for p in passed}, True)
tracked = copy.deepcopy(nap_part)
for page_row in tracked["pages"][:2]:
    page_row.update({"phone": "Differs", "phones": ["(952) 555-0177"]})
site_finding = {f["id"]: f for f in gbp.build_findings(audit_of(nap__nap=tracked))[0]}.get("nap_website")
same("website with another phone number: Medium", (site_finding["severity"], site_finding["title"]),
     ("Medium", "The website doesn't show the profile's phone number"))
same("pointing at the home page, with the number it shows", site_finding["affected"][0],
     {"URL": FG.SITE, "Evidence": "Phone +1 952-555-0100 not found; numbers on the site: (952) 555-0177"})
off = audit_of(nap__nap=None)
off["extra"]["nap"] = False
same("check switched off: no NAP findings, no NAP grade", ({f["id"] for f in sum(gbp.build_findings(off), [])} & {"nap_website", "nap_listings"},
     "Name, address and phone" in [c["Category"] for c in gbp.category_scores(*gbp.build_findings(off))]), (set(), False))
all_unread = copy.deepcopy(nap_part)
for page_row in all_unread["pages"]:
    page_row.update({"read": False})
same("nothing read: left out, not passed", {f["id"] for f in sum(gbp.build_findings(audit_of(nap__nap=all_unread)), [])}
     & {"nap_website", "nap_listings"}, set())

for f in (sum(gbp.build_findings(audit_of(is_claimed=False, work_time=closed, url=None, phone=None, logo=None)), [])
          + findings + gbp.build_findings(no_city)[0] + gbp.build_findings(cat_rec)[0]
          + gbp.build_findings(audit_of(nap__nap=tracked))[0]):
    identifies_only(f["id"], " ".join((f["title"], f["what"], f["impact"])))
print("Business Profile audit: OK")

# ---------------------------------------------------------------------------
# 11. Rank tracker, on the 5 keywords in tests/fixtures_rank.py
# ---------------------------------------------------------------------------

import fixtures_rank as FRK
import rank_tracker as rt

near("check cost: 20 keywords x 2 pages of 10 x $0.0006", rt.estimate(20, 20, "Standard"), 0.024, 1e-9)
near("check cost: 5 keywords x 10 pages x $0.0012", rt.estimate(5, 100, "Priority"), 0.06, 1e-9)
same("keywords tidied: lower case, single spaces, no repeats",
     rt.clean_keywords("Dentist  Near Me\n dentist near me, Teeth whitening\n\n"), ["dentist near me", "teeth whitening"])
same("movement", [rt.movement(5, 3), rt.movement(3, 9), rt.movement(2, 2), rt.movement(None, 18), rt.movement(7, None),
                  rt.movement(None, None)],
     [("Up", 2), ("Down", -6), ("Same", 0), ("New", None), ("Lost", None), ("", None)])
res = rt.parse_serp(result_of(FRK.serp("dentist st louis park", 2)), "clientdental.com")
same("position, ranking page, map pack and page features (www. counts as the client)",
     (res["position"], res["url"], res["in_local_pack"], res["features"]),
     (3, HTTPS + "www.clientdental.com/dentist-st-louis-park/", True, ["local_pack"]))
same("the top 10 skips nobody", [t["domain"] for t in res["top"]][:4], ["rival1.com", "rival2.com", "clientdental.com", "rival4.com"])
same("not in the results", rt.parse_serp(result_of(FRK.serp("dental implants", 2)), "clientdental.com")["position"], None)
same("listings numbered as Google counts them: the featured snippet is 1, organic results after it move down one",
     [(pos, i["domain"]) for pos, i in core.web_listings([
         {"type": "local_pack", "rank_group": 1, "domain": "map.com"},
         {"type": "featured_snippet", "rank_group": 1, "domain": "a.com"},
         {"type": "organic", "rank_group": 1, "domain": "b.com"}, {"type": "organic", "rank_group": 2, "domain": "c.com"},
         {"type": "people_also_ask", "rank_group": 1},
         {"type": "organic", "rank_group": 3, "domain": "d.com"}])],
     [(1, "a.com"), (2, "b.com"), (3, "c.com"), (4, "d.com")])
same("no featured snippet: DataForSEO's organic numbering as it is",
     [pos for pos, _ in core.web_listings([{"type": "organic", "rank_group": n} for n in (1, 2, 3)])], [1, 2, 3])
snip = rt.parse_serp(result_of(FRK.serp("invisalign", 2)), "clientdental.com")
same("the client holds the featured snippet: position 1, marked as the snippet, its page as the URL",
     (snip["position"], snip["snippet"], snip["url"], snip["features"]),
     (1, True, HTTPS + "www.clientdental.com/invisalign/", ["featured_snippet"]))
same("and the top 10 is the client, then rival1 to rival9", [(t["domain"], t["position"]) for t in snip["top"]],
     [("clientdental.com", 1)] + [(f"rival{n}.com", n + 1) for n in range(1, 10)])
same("a normal organic ranking isn't marked as the snippet", res["snippet"], False)
# Results that come back as Google redirects (google.com/goto?url=..., domain google.com): the site is read from the
# breadcrumb, a social page from its name, and a map pack listing has none
goto = HTTPS + "google.com/goto?url=CAES1"
redirected = [{"type": "local_pack", "rank_group": 1, "domain": "google.com", "url": goto, "title": "Cleveland Dental Care"},
              {"type": "organic", "rank_group": 1, "domain": "google.com", "url": goto,
               "breadcrumb": HTTPS + "www.martinmylnedental.com.au › about-us"},
              {"type": "organic", "rank_group": 2, "domain": "google.com", "url": goto, "breadcrumb": "80+ followers",
               "website_name": "Facebook · Cleveland House Dental"},
              {"type": "organic", "rank_group": 3, "domain": "google.com", "url": goto,
               "breadcrumb": HTTPS + "gwhdental.com.au › other-services › inlays-onlays"},
              {"type": "organic", "rank_group": 4, "domain": "support.google.com", "url": HTTPS + "support.google.com/a"},
              {"type": "related_searches", "items": ["capalaba dentist"]}]
same("each result's real site", [i.get("domain") for i in core.fix_listings(redirected)],
     [None, "martinmylnedental.com.au", "facebook.com", "gwhdental.com.au", "support.google.com", None])
same("related searches stay as they are", core.fix_listings(redirected)[-1]["items"], ["capalaba dentist"])
same("so the client is found at #3, not left out", rt.parse_serp([{"items": redirected}], "gwhdental.com.au")["position"], 3)
same("no results at all (40102)", (rt.parse_serp([], "clientdental.com")["position"], rt.parse_serp([], "x.com")["top"]),
     (None, []))


def fake_check(n):
    return {"key": f"check-{n}", "status": "finished", "created": f"2026-10-0{n}T10:00:00", "finished": f"2026-10-0{n}T10:05:00",
            "extra": {"domain": "clientdental.com", "keywords": list(FRK.PLAN), "settings": {"depth": 20}},
            "results": {kw: rt.parse_serp(result_of(FRK.serp(kw, n)), "clientdental.com") for kw in FRK.PLAN}}


first, second = fake_check(1), fake_check(2)
tracked = {"keywords": list(FRK.PLAN) + ["dental crowns"]}
rows = {r["Keyword"]: r for r in rt.keyword_rows(tracked, [first, second])}
same("each keyword: now, movement, places gained, best", {k: (r["Position"], r["Status"], r["Change"], r.get("Best"))
                                                          for k, r in rows.items()}, {
    "dentist st louis park": (3, "Up", 2, 3), "emergency dentist": (9, "Up", 3, 9), "teeth whitening": (18, "New", None, 18),
    "dental implants": (None, "Lost", None, 7), "invisalign": (1, "Up", 1, 1),
    "dental crowns": (None, "Not checked yet", None, None)})
same("trend: 21 minus the position, 0 when not found (up is better)",
     (rows["dentist st louis park"]["Trend"], rows["dental implants"]["Trend"]), ([16, 18], [14, 0]))
same("map pack and page features", (rows["dentist st louis park"]["Local pack"], rows["teeth whitening"]["Features"]),
     ("Yes", ["AI overview"]))
same("featured snippet held, and shown", (rows["invisalign"]["Snippet"], rows["invisalign"]["Features"],
                                          rows["dentist st louis park"]["Snippet"]), ("Yes", ["Featured snippet"], ""))
# Average position counts a keyword not in the top 20 as 21, so every keyword checked is in it
same("first check: 5, 12, 7 and 2 found, teeth whitening not; (5 + 12 + 21 + 7 + 2) / 5 = 9.4, found only 26 / 4 = 6.5",
     rt.check_summary(first), {"checked": 5, "found": 4, "top3": 1, "top10": 3, "average": 9.4, "average_found": 6.5})
same("second check: 3, 9, 18 and 1 (the featured snippet), dental implants dropped out; 52 / 5 = 10.4, found 31 / 4",
     rt.check_summary(second), {"checked": 5, "found": 4, "top3": 2, "top10": 3, "average": 10.4, "average_found": 7.75})


def mini(positions, keywords=None, error=()):
    """A check of keywords a, b, c... at these positions (None: not in the top 20), some failed."""
    keywords = keywords or [chr(97 + n) for n in range(len(positions))]
    return {"extra": {"keywords": keywords, "settings": {"depth": 20}},
            "results": {kw: ({"position": None, "error": "timeout"} if kw in error else {"position": p})
                        for kw, p in zip(keywords, positions)}}


before, after = mini([3, 5]), mini([3, None])
same("a keyword dropping out: (3 + 5) / 2 = 4.0 becomes (3 + 21) / 2 = 12.0, worse, not better",
     (rt.check_summary(before)["average"], rt.check_summary(after)["average"]), (4.0, 12.0))
same("though counting found keywords only it would look better: 3.0, down from 4.0",
     (rt.check_summary(before)["average_found"], rt.check_summary(after)["average_found"]), (4.0, 3.0))
grown = mini([3, 5, None])
same("a keyword added between checks isn't compared", rt.common_keywords(grown, before), ["a", "b"])
same("so like with like nothing changed", (rt.check_summary(grown, ["a", "b"])["average"],
                                           rt.check_summary(before, ["a", "b"])["average"]), (4.0, 4.0))
failed = mini([3, 5, 9], error=("b",))
same("a keyword that couldn't be checked is left out, not counted as not found",
     (rt.check_summary(failed)["checked"], rt.check_summary(failed)["average"]), (2, 6.0))
same("and left out of the comparison", rt.common_keywords(failed, mini([3, 5, 9])), ["a", "c"])
same("nothing checked: no average", rt.check_summary(mini([], error=()))["average"], None)
same("movement counts", rt.movement_counts(list(rows.values())), {"Up": 3, "Down": 0, "New": 1, "Lost": 1, "Same": 0})
same("only one check: no movement yet", {r["Status"] for r in rt.keyword_rows(tracked, [first])}, {"", "Not checked yet"})
# Second check: the client holds organic positions 3 and 9, so rival3 and rival9 each miss one keyword. For invisalign
# the client holds the featured snippet (position 1), so every rivalN there is at N + 1 and rival10 falls to 11.
# rival1: 1+1+1+1+2 = 6 / 5 = 1.2; rival3: 3+3+3+4 = 13 / 4 = 3.25, shown 3.2; rival9: 9+9+9+10 = 37 / 4 = 9.25, shown 9.2.
same("competing domains in the top 10", [(r["Domain"], r["Keywords in top 10"], r["Average position"])
                                         for r in rt.competitors(second, "clientdental.com")],
     [("rival1.com", 5, 1.2), ("rival2.com", 5, 2.2), ("rival4.com", 5, 4.2), ("rival5.com", 5, 5.2), ("rival6.com", 5, 6.2),
      ("rival7.com", 5, 7.2), ("rival8.com", 5, 8.2), ("rival3.com", 4, 3.2), ("rival9.com", 4, 9.2), ("rival10.com", 4, 10.0)])

city = {"name": "Saint Louis Park,Minnesota,United States", "code": 1022762}
pid = rt.create_project(" Client  Dental ", HTTPS + "www.ClientDental.com/", "Invisalign\ninvisalign\nteeth whitening",
                        "United States", "English", city, "mobile", 20, "Standard")
made = rt.load_projects()[pid]
same("project saved tidied", (made["name"], made["domain"], made["keywords"]), ("Client Dental", "clientdental.com",
                                                                                ["invisalign", "teeth whitening"]))
same("searched from the city", rt.request_location(made), {"location_code": 1022762, "language_code": "en"})
same("or from the whole country", rt.request_location({**made, "location": None}), {"location_code": 2840, "language_code": "en"})
same("where", (rt.where(made), rt.where({**made, "location": None})), (city["name"], "United States"))
same("keywords edited", rt.set_keywords(pid, "dental crowns\ninvisalign"), ["dental crowns", "invisalign"])
for bad, why in (({"name": ""}, "name"), ({"domain": "nope"}, "domain"), ({"keywords": ""}, "keyword"),
                 ({"keywords": "\n".join(f"kw {n}" for n in range(101))}, "up to 100")):
    args = {"name": "X", "domain": "x.com", "keywords": "a", **bad}
    try:
        rt.create_project(args["name"], args["domain"], args["keywords"], "United States", "English", None, "desktop", 20,
                          "Standard")
        raise AssertionError(f"a project with a bad {why} was accepted")
    except ValueError as err:
        has(f"a bad {why} is refused", str(err), why)
rt.delete_project(pid)
same("project deleted", pid in rt.load_projects(), False)
same("checked today", (rt.checked_today([{"created": date.today().isoformat() + "T09:00:00"}]),
                       rt.checked_today([{"created": "2020-01-01T09:00:00"}])), (True, False))
print("Rank tracker: OK")

# ---------------------------------------------------------------------------
# 12. Schema checker, on the sample page in tests/fixtures_schema.py (expected findings listed at its top)
# ---------------------------------------------------------------------------

import fixtures_schema as FS
import schema_check as sc

SCHEMA_ORG = HTTPS + "schema.org"
same("vocabulary: schema.org 30.1, built from schema.org's own files", sc.vocab()["version"], "30.1")
same("a Dentist is a LocalBusiness, an Organization, a Place and a Thing",
     {"LocalBusiness", "Organization", "Place", "Thing"} <= sc.lineage("Dentist"), True)
same("names written any way schema.org allows", [sc.term(x) for x in (
    SCHEMA_ORG + "/LocalBusiness", "http:" + "/" * 2 + "schema.org/LocalBusiness", "schema:LocalBusiness", "LocalBusiness")],
     [("LocalBusiness", False)] * 4)
same("another vocabulary's term is left alone", sc.term("http:" + "/" * 2 + "purl.org/dc/terms/title")[1], True)
same("@context read", [sc.context_of(c) for c in (SCHEMA_ORG, "http:" + "/" * 2 + "schema.org/", {"@vocab": SCHEMA_ORG + "/"},
                                                  [SCHEMA_ORG, {"x": "y"}], HTTPS + "example.org/terms/", None)],
     ["schema", "schema", "schema", "schema", "other", None])
same("misspelt and wrongly capitalised names found", (sc.known_as("postalcode", sc.vocab()["properties"]),
                                                     sc.known_as("LocalBuisness", sc.vocab()["types"]),
                                                     sc.known_as("phone", sc.vocab()["properties"])),
     ("postalCode", "LocalBusiness", None))
same("values that fit what schema.org expects", [sc.literal_problem(v, r) for v, r in [
    ("2026-10-13", ["Date"]), ("2026-10", ["Date"]), ("2026-10-13T09:30:00+01:00", ["Date", "DateTime"]),
    ("2026-10-13T09:30Z", ["DateTime"]), ("08:00", ["Time"]), ("Monday", ["DayOfWeek"]),
    (SCHEMA_ORG + "/Monday", ["DayOfWeek"]), ("InStock", ["ItemAvailability"]), ("15", ["Integer"]),
    ("4.5", ["Number"]), (12, ["Integer"]), ("true", ["Boolean"]), (False, ["Boolean"]),
    ("Dr. Lee", ["Organization", "Person"]), (55416, ["Text"]), ("anything", ["Text", "Date"])]], [None] * 16)
same("values that don't", [sc.literal_problem(v, r) for v, r in [
    ("March 2010", ["Date"]), ("2026-02-30", ["Date"]), ("2026-10-13 09:30", ["DateTime"]), ("Mondays", ["DayOfWeek"]),
    ("InStock", ["DayOfWeek"]), ("15 reviews", ["Integer"]), (4.5, ["Integer"]), ("yes", ["Boolean"]),
    (2010, ["Date"]), (True, ["Number"])]],
     ['"March 2010" isn\'t a date like 2026-10-13', '"2026-02-30" isn\'t a date like 2026-10-13',
      '"2026-10-13 09:30" isn\'t a date and time like 2026-10-13T09:30',
      '"Mondays" isn\'t one of schema.org\'s DayOfWeek values (like Friday, Monday, PublicHolidays)',
      "InStock is one of schema.org's ItemAvailability values, not a DayOfWeek value",
      '"15 reviews" isn\'t a whole number', "4.5 isn't a whole number, which schema.org expects (Integer)",
      '"yes" isn\'t true or false', "a number where schema.org expects Date", "true or false where schema.org expects Number"])

sample = sc.check_code(FS.PAGE, url=FS.SITE + "schema-sample")
s = sc.summary(sample)
same("items found: 5 JSON-LD (3 in one @graph, the broken block gives none), 1 Microdata, 1 RDFa",
     (s["items"], s["formats"]), (7, {"JSON-LD": 5, "Microdata": 1, "RDFa": 1}))
same("items in page order, with their types and lines",
     [(i["format"], i["types"], i["line"]) for i in sample["items"]],
     [("JSON-LD", ["Dentist"], 6), ("JSON-LD", ["WebSite"], 30), ("JSON-LD", ["BreadcrumbList"], 30),
      ("JSON-LD", ["LocalBuisness"], 30), ("JSON-LD", ["Thing"], 43), ("Microdata", ["Product"], 48),
      ("RDFa", ["Person"], 60)])
same("the other vocabulary's item is listed, not checked", (sample["items"][4]["vocab"], sample["items"][4]["issues"]),
     ("other", []))
same("types on the page, and with nested items", (s["types"], s["all_types"]), (
    ["BreadcrumbList", "Dentist", "LocalBuisness", "Person", "Product", "WebSite"],
    ["AggregateRating", "BreadcrumbList", "City", "Dentist", "ListItem", "LocalBuisness", "Offer",
     "OpeningHoursSpecification", "Person", "PostalAddress", "Product", "WebSite"]))
found_issues = [(i["Severity"], i["Where"]) for it in sample["items"] for i in it["issues"]] + \
               [(i["Severity"], i["Where"]) for i in sample["page_issues"]]
same("every error and warning, and where: the item's type and the line it starts on, as the code panel numbers them",
     sorted(found_issues), sorted([
    ("Error", "Dentist on line 6 › phone"), ("Error", "Dentist on line 6 › address › postalcode"),
    ("Error", "Dentist on line 6 › author"), ("Error", "LocalBuisness on line 30"), ("Error", "JSON-LD block on line 38"),
    ("Error", "Product on line 48 › reviewCount"), ("Error", "Microdata on line 59"),
    ("Warning", "Dentist on line 6 › foundingDate"),
    ("Warning", "Dentist on line 6 › openingHoursSpecification (2) › dayOfWeek"),
    ("Warning", "Dentist on line 6 › serviceArea"), ("Warning", "Product on line 48 › offers › priceValidUntil"),
    ("Warning", "Product on line 48 › brand"), ("Warning", "Person on line 60 › birthDate")]))
same("7 errors, 6 warnings", (s["errors"], s["warnings"]), (7, 6))
msgs = {i["Where"]: i["Message"] for it in sample["items"] for i in it["issues"]}
msgs.update({i["Where"]: i["Message"] for i in sample["page_issues"]})
same("the messages", [msgs[w] for w in ("Dentist on line 6 › address › postalcode", "Dentist on line 6 › author",
                                        "LocalBuisness on line 30", "Product on line 48 › brand",
                                        "Dentist on line 6 › serviceArea", "JSON-LD block on line 38")], [
    "postalcode isn't a schema.org property. Schema.org has postalCode.",
    "author isn't a property of Dentist in schema.org. It belongs to CreativeWork or Rating.",
    "LocalBuisness isn't a schema.org type. Schema.org has LocalBusiness.",
    "brand holds a Person, but schema.org expects Brand or Organization.",
    "serviceArea has been replaced in schema.org by areaServed.",
    "The block isn't valid JSON, so none of it can be read: Expecting ',' delimiter at line 41, character 20."])
def tree_values(item): return {r["path"]: r["value"] for r in item["tree"] if r["path"]}
def tree_shape(item): return [(r["depth"], r["name"], r["value"]) for r in item["tree"]]


dentist = sample["items"][0]
same("an item laid out as schema.org's validator does: a nested item's @type one step in, under its property",
     tree_shape(dentist)[:10], [
         (0, "@type", "Dentist"), (0, "name", "Client Dental"), (0, "telephone", "+1 952-555-0100"),
         (0, "phone", "+1 952-555-0100"), (0, "address", ""), (1, "@type", "PostalAddress"),
         (1, "streetAddress", "4930 Excelsior Blvd"), (1, "addressLocality", "St Louis Park"), (1, "postalcode", "55416"),
         (0, "foundingDate", "March 2010")])
same("repeated properties numbered, nested values reached by their path",
     (tree_values(dentist)["openingHoursSpecification (1) › dayOfWeek"], tree_values(dentist)["address › postalcode"]),
     (SCHEMA_ORG + "/Monday", "55416"))
same("every issue sits on a row of its item's tree, so it can be shown there",
     [i["Where"] for it in sample["items"] for i in it["issues"] if i["Path"] not in {r["path"] for r in it["tree"]}], [])
product = tree_values(sample["items"][5])
same("Microdata values from the right attribute: meta content, link href, text",
     (product["offers › price"], product["offers › availability"], product["name"], product["brand › name"]),
     ("49.00", SCHEMA_ORG + "/InStock", "Teeth whitening kit", "Dr. Lee"))
person = tree_values(sample["items"][6])
same("RDFa values: text and link", (person["name"], person["url"]), ("Dr. Ann Lee", FS.SITE + "team/ann-lee"))
same("each item's first and last line in the page's code (the Dentist's script runs from 6 to 29, the Product's "
     "Microdata from 48 to 58)", [(i["line"], i["end"]) for i in sample["items"]],
     [(6, 29), (30, 37), (30, 37), (30, 37), (43, 45), (48, 58), (60, 65)])
same("the page's code is kept for the code panel", sample["code"], FS.PAGE)

referenced = sc.check_code(f'<div itemscope itemtype="{SCHEMA_ORG}/LocalBusiness" itemref="contact">'
                           '<span itemprop="name">Clean Co</span></div>'
                           '<p id="contact"><span itemprop="telephone">555 0100</span></p>')
same("itemref pulls properties in from elsewhere, and they aren't stray",
     ([r["name"] for r in referenced["items"][0]["tree"]], referenced["page_issues"]), (["@type", "name", "telephone"], []))

# Linked items (tests/fixtures_schema.py GRAPH, expected results worked out at its top)
graph = sc.check_code(FS.GRAPH, url=FS.SITE + "whitening/")
W = FS.SITE + "whitening/"
same("nodes another node links to show inside it: 3 items, as validator.schema.org lists them",
     [(i["types"], i["id"], i["line"], i["end"]) for i in graph["items"]],
     [(["Product"], W + "#schema-1", 3, 6), (["Product"], W + "#product", 7, 21), (["BreadcrumbList"], W + "#breadcrumb", 7, 21)])
ORG = [(3, "@type", "Organization"), (3, "@id", FS.SITE + "#organization"), (3, "name", "Client Dental"),
       (3, "telphone", "+1 952-555-0100"), (3, "logo", ""), (4, "@type", "ImageObject"), (4, "@id", FS.SITE + "#logo"),
       (4, "url", FS.SITE + "logo.png")]
same("the chain of links as a tree: Product, its page, the website, its publisher and logo; a link to something the "
     "page doesn't describe stays a link; the block that adds a sku is merged in", tree_shape(graph["items"][1]), [
         (0, "@type", "Product"), (0, "@id", W + "#product"), (0, "name", "Whitening kit"), (0, "mainEntityOfPage", ""),
         (1, "@type", "ItemPage"), (1, "@id", W + "#webpage"), (1, "name", "Whitening kit"), (1, "isPartOf", ""),
         (2, "@type", "WebSite"), (2, "@id", FS.SITE + "#website"), (2, "url", FS.SITE), (2, "publisher", "")] + ORG + [
         (1, "primaryImageOfPage", ""), (2, "@id", W + "#image"),
         (0, "offers", ""), (1, "@type", "Offer"), (1, "price", "49.00"), (1, "priceCurrency", "USD"), (1, "seller", "")]
     + [(d - 1, n, v) for d, n, v in ORG] + [(0, "sku", "WK-1")])
same("a mistake in a node linked from two places is found once, on the first",
     [(i["Severity"], i["Where"], i["Message"]) for it in graph["items"] for i in it["issues"]],
     [("Error", "Product on line 7 › mainEntityOfPage › isPartOf › publisher › telphone",
       "telphone isn't a schema.org property. Schema.org has telephone.")])
same("nested types counted through links", sc.summary(graph)["all_types"],
     ["BreadcrumbList", "ImageObject", "ItemPage", "ListItem", "Offer", "Organization", "Product", "WebSite"])
loop = sc.check_code('{"@context": "' + SCHEMA_ORG + '", "@graph": [{"@type": "WebPage", "@id": "#a", "about": {"@id": "#b"}}, '
                     '{"@type": "Organization", "@id": "#b", "subjectOf": {"@id": "#a"}}]}')
same("two nodes linking to each other: listed once, from the first, and the loop stops at the @id",
     ([i["types"] for i in loop["items"]], tree_shape(loop["items"][0]), loop["items"][0]["issues"]),
     ([["WebPage"]], [(0, "@type", "WebPage"), (0, "@id", "#a"), (0, "about", ""), (1, "@type", "Organization"),
                      (1, "@id", "#b"), (1, "subjectOf", ""), (2, "@id", "#a")], []))
twice = sc.check_code(f'<script type="application/ld+json">{{"@context": "{SCHEMA_ORG}", "@type": "Organization", '
                      '"@id": "#o", "name": "A"}</script>\n<script type="application/ld+json">{"@context": '
                      f'"{SCHEMA_ORG}", "@type": "LocalBusiness", "@id": "#o", "name": "A", "telephone": "1"}}</script>')
same("the same @id twice is one item: types and properties combined, repeated values once",
     [(i["types"], tree_shape(i)) for i in twice["items"]],
     [(["Organization", "LocalBusiness"], [(0, "@type", "Organization, LocalBusiness"), (0, "@id", "#o"),
                                           (0, "name", "A"), (0, "telephone", "1")])])
chain = [{"@type": "Person", "@id": f"#p{k}", "knows": [{"@id": f"#p{k + 1}"}, {"@id": f"#p{k + 1}"}]} for k in range(40)]
chain = sc.check_code(json.dumps({"@context": SCHEMA_ORG, "@graph": chain + [{"@type": "Person", "@id": "#p40", "name": "End"}]}))
rows = chain["items"][0]["tree"]
same("nodes linked twice over, 40 deep (2 to the 40th paths): the tree stops repeating them, every node still shown, "
     "nothing flagged", ([i["id"] for i in chain["items"]], len(rows) < sc.TREE_LIMIT + 200,
                         {r["value"] for r in rows if r["name"] == "@id"} >= {f"#p{k}" for k in range(41)},
                         ("name", "End") in [(r["name"], r["value"]) for r in rows], chain["items"][0]["issues"]),
     (["#p0"], True, True, True, []))

# The screens' pieces (schema_report.py)
import schema_report as sr

marked = re.findall(r'<tr class="sv-(error|warning)"><td class="sv-k"[^>]*>([^<]+)</td>', sr.tree_html(dentist))
same("issues shown on their rows, in the tree's order", marked, [
    ("error", "phone"), ("error", "postalcode"), ("warning", "foundingDate"), ("warning", "dayOfWeek"),
    ("error", "author"), ("warning", "serviceArea")])
same("no issue left over without a row", '<td class="sv-k">' in sr.tree_html(dentist), False)
multi = sr.tree_html(sc.check_code('{"@context": "' + SCHEMA_ORG + '", "@type": "Product", '
                                   '"description": "Kit\\n\\n    13 inch   arm <b>"}')["items"][0])
same("a value with blank lines and indents (Rank Math writes descriptions this way) shown on one line, as text, so "
     "Streamlit doesn't read the rest as Markdown", ("\n" in multi, "Kit 13 inch arm &lt;b&gt;" in multi), (False, True))
same("the linked node's mistake shown once, four steps in (12 + 22 x 3 = 78px)",
     re.findall(r'<tr class="sv-error"><td class="sv-k" style="padding-left:(\d+)px">([^<]+)', sr.tree_html(graph["items"][1])),
     [("78", "telphone")])
code_page = sr.code_html('a\n<b class="x">\nc', {2})
same("code panel: every line numbered, the item's lines marked and scrolled to, the code shown as text",
     (re.findall(r'<tr id="L(\d)"( class=hl)?>', code_page), "&lt;b class=&quot;x&quot;&gt;" in code_page,
      "getElementById('L2')" in code_page, "<b class" in code_page), ([("1", ""), ("2", " class=hl"), ("3", "")], True, True, False))
same("nothing marked, nothing scrolled", "getElementById" in sr.code_html("a", set()), False)
same("Windows line ends: one row per line, as the checker counts them, and no extra row after the last",
     re.findall(r'<td class="c">([^<]*)</td>', sr.code_html("<a>\r\n<b>\r\n", set())), ["&lt;a&gt;", "&lt;b&gt;"])
same("and the checker numbers those lines the same way", [(i["line"], i["end"]) for i in sc.check_code(
    '<p>x</p>\r\n<script type="application/ld+json">\r\n{"@context": "' + SCHEMA_ORG + '", "@type": "Thing"}\r\n</script>\r\n')["items"]],
     [(2, 4)])
same("an item's lines, first to last", sr.item_lines(graph["items"][:1] + [{"line": 30, "end": 30}]), {3, 4, 5, 6, 30})
same("short handles for @ids", [sr.short_id(x) for x in (W + "#product", FS.SITE + "team/ann-lee/", "#a", "urn:x")],
     ["#product", "ann-lee", "#a", "urn:x"])
old = {"types": ["Dentist"], "vocab": "schema",
       "rows": [{"Property": "name", "Value": "Client Dental"}, {"Property": "address", "Value": "(PostalAddress)"},
                {"Property": "address › postalcode", "Value": "55416"}],
       "issues": [{"Severity": "Error", "Where": "1. Dentist › address › postalcode", "Message": "x"}]}
same("checks saved before the tree layout still show, indented, with their issues on the right row",
     ([(r["depth"], r["name"], r["value"]) for r in sr.tree_rows(old)],
      re.findall(r'<tr class="sv-error"><td class="sv-k"[^>]*>([^<]+)', sr.tree_html(old))),
     ([(0, "@type", "Dentist"), (0, "name", "Client Dental"), (0, "address", "(PostalAddress)"), (1, "postalcode", "55416")],
      ["postalcode"]))
saved = sc.save(sc.check_code(FS.CLEAN, source="code"))
same("saving moves the code to a file of its own, and the panel reads it back",
     ("code" in saved, sc.page_code(saved), "code" in core.load_saved(saved["key"])), (False, FS.CLEAN, False))
same("checks saved before the code panel have no code to show", sc.page_code({"key": "schema-none"}), None)
pasted = sc.check_code('{"@context": "' + SCHEMA_ORG + '", "@type": "LocalBusiness", "telphone": "X"}', source="code")
same("pasted JSON-LD on its own is read", (pasted["items"][0]["types"], [i["Message"] for i in pasted["items"][0]["issues"]]),
     (["LocalBusiness"], ["telphone isn't a schema.org property. Schema.org has telephone."]))
no_context = sc.check_code('{"@type": "LocalBusiness", "name": "X"}')
same("no @context: not read as schema.org", [i["Message"] for i in no_context["items"][0]["issues"]],
     ["No @context, so the types and properties can't be read as schema.org."])
same("a plain value where an item is expected is accepted, as schema.org allows (Yoast writes image widths this way)",
     [sc.literal_problem(v, ["Distance", "QuantitativeValue"]) for v in (1200, "1200 px", True)], [None, None, None])
action = sc.check_code('{"@context": "' + SCHEMA_ORG + '", "@type": "WebSite", "potentialAction": {"@type": "SearchAction", '
                       '"target": "x", "query-input": "required name=q", "nonsense-input": "y", "result-output": '
                       '{"@type": "PropertyValueSpecification", "valueName": "r"}, "object-input": {"@type": "Place"}}}')
same("action annotations like query-input follow their property; made-up ones don't",
     [(i["Where"], i["Message"]) for i in action["items"][0]["issues"]],
     [("WebSite on line 1 › potentialAction › nonsense-input", "nonsense-input isn't a schema.org property."),
      ("WebSite on line 1 › potentialAction › object-input",
       "object-input holds a Place, but schema.org expects PropertyValueSpecification.")])
wiki_like = sc.check_code('<p><span typeof="mw:File"><a href="x">x</a></span><span typeof="mw:Extension/ref">1</span></p>'
                         f'<div vocab="{SCHEMA_ORG}/" typeof="Person"><span property="name">A</span></div>')
same("RDFa from other vocabularies is counted, not listed", ([i["types"] for i in wiki_like["items"]],
     wiki_like["extra"]["other_rdfa"]), ([["Person"]], 2))
same("decimal text where a whole number is expected", sc.literal_problem("4.5", ["Integer"]), '"4.5" isn\'t a whole number')
same("capitalisation alone is matched", sc.known_as("localbusiness", sc.vocab()["types"]), "LocalBusiness")
mixed = sc.check_code(f'<body><div itemscope itemtype="{SCHEMA_ORG}/Person"><span itemprop="name">A</span></div>\n'
                      f'<script type="application/ld+json">{{"@context": "{SCHEMA_ORG}", "@type": "Thing"}}</script></body>')
same("items listed in page order, whatever the format", [i["format"] for i in mixed["items"]], ["Microdata", "JSON-LD"])
untyped = sc.check_code('{"@context": "' + SCHEMA_ORG + '", "name": "X"}')
same("an item with no type", [i["Message"] for i in untyped["items"][0]["issues"]],
     ["No type is given, so schema.org can't say what this item is."])
same("a clean page has no issues", (sc.summary(sc.check_code(FS.CLEAN))["errors"], sc.summary(sc.check_code(FS.CLEAN))["warnings"]), (0, 0))
same("a page without structured data", sc.summary(sc.check_code(FS.NONE))["items"], 0)
same("pending and retired terms pointed out", sorted(i["Message"] for i in sc.check_code(
    '{"@context": "' + SCHEMA_ORG + '", "@type": "ConferenceEvent", "name": "X", "stupidProperty": "y"}')["items"][0]["issues"]),
     ["ConferenceEvent is a pending schema.org type: proposed, and may still change.",
      "stupidProperty is a retired schema.org property.",
      "stupidProperty isn't a property of ConferenceEvent in schema.org. It belongs to StupidType or Vehicle."])

# Reading pages (simulated web in tests/harness.py)
final, code = sc.fetch("clientdental.com/old-schema-page")
same("https added, redirect followed", (final, "Dentist" in code), (FS.SITE + "schema-sample", True))
page_record = sc.check_page(FS.SITE + "old-schema-page")
same("the record keeps both addresses", (page_record["extra"]["url"], page_record["extra"]["requested"], page_record["cost"]),
     (FS.SITE + "schema-sample", FS.SITE + "old-schema-page", 0.0))
for address, why in ((FS.SITE + "blocked", "The site answered with HTTP 403. Some sites turn away automated visits"),
                     (FS.SITE + "file.pdf", "That address isn't a web page (it's application/pdf)."),
                     ("", "Paste the page's address first.")):
    try:
        sc.fetch(address)
        same(f"{address} refused", "read", "refused")
    except sc.FetchError as err:
        has(f"refused: {address or 'empty'}", str(err), why)
harness.QUEUE["/slow"] = [requests.exceptions.Timeout()]
try:
    sc.fetch(FS.SITE + "slow")
    same("timeout refused", "read", "refused")
except sc.FetchError as err:
    has("a slow page", str(err), "The page took more than 30 seconds to answer.")
same("text decoded in the page's character set", (sc.decode("café".encode("utf-8"), "text/html"),
                                                  sc.decode("café".encode("latin-1"), "text/html; charset=ISO-8859-1"),
                                                  sc.decode(b'<meta charset="windows-1252">caf\xe9', "")[-4:]),
     ("café", "café", "café"))
for i in [i for it in sample["items"] for i in it["issues"]] + sample["page_issues"]:
    identifies_only("schema " + i["Where"], i["Message"])
print("Schema checker: OK")

# ---------------------------------------------------------------------------
# 12b. Projects (client cards), on the rank samples in tests/fixtures_rank.py, the sample crawl in
#      tests/fixtures_audit.py and the bulk replies in tests/fixtures_projects.py
# ---------------------------------------------------------------------------

import clients as cl
import clients_report as cr
import daily_update as du
import fixtures_projects as FP
import scheduler

TODAY = date(2026, 10, 20)
snaps = [{"date": "2026-09-01", "refdomains": 100, "competitors": {"rival.com": {"refdomains": 300}}},
         {"date": "2026-09-20", "refdomains": 110},
         {"date": "2026-10-10", "refdomains": 125, "competitors": {"rival.com": {"refdomains": 320}}},
         {"date": "2026-10-19", "refdomains": 132, "competitors": {"rival.com": {"refdomains": 335}}}]
same("30 days: against the last numbers on or before 20 September (110), with the line from there",
     cl.trend(snaps, "refdomains", 30, TODAY), (132, 22, [110, 125, 132]))
same("7 days: against 10 October (125)", cl.trend(snaps, "refdomains", 7, TODAY), (132, 7, [125, 132]))
same("3 months, longer than the history: against the earliest numbers (100)", cl.trend(snaps, "refdomains", 91, TODAY),
     (132, 32, [100, 110, 125, 132]))
same("one refresh so far: no change yet", cl.trend(snaps[:1], "refdomains", 30, TODAY), (100, None, [100]))
same("never measured", cl.trend([], "refdomains", 30, TODAY), (None, None, []))
same("a competitor's numbers, from the refreshes that have them: 300 on 1 September (before the period), then 320, 335",
     cl.trend(snaps, "refdomains", 30, TODAY, who="rival.com"), (335, 35, [300, 320, 335]))
kept = cl.save_snapshot({"p": [{"date": "2026-10-19", "rank": 30}]}, "p", {"rank": 31}, day="2026-10-19")
kept = cl.save_snapshot(kept, "p", {"rank": 29}, day="2026-10-01")
same("one snapshot a day (a second the same day replaces it), kept in date order",
     [(s["date"], s["rank"]) for s in kept["p"]], [("2026-10-01", 29), ("2026-10-19", 31)])


def rank_check(n, day, keywords=tuple(FRK.PLAN)):
    return {"key": f"rank-{n}", "status": "finished", "created": f"{day}T07:00:00", "finished": f"{day}T07:05:00",
            "extra": {"keywords": list(keywords), "settings": {"depth": 20}},
            "results": {kw: rt.parse_serp(result_of(FRK.serp(kw, n)), FRK.DOMAIN) for kw in keywords}}


project = {"keywords": list(FRK.PLAN)}
first_check, second_check = rank_check(1, "2026-09-15"), rank_check(2, "2026-10-19")
# Check 1: invisalign 2 | dentist 5, implants 7 | emergency 12 | teeth whitening not found
# Check 2: invisalign 1 (snippet), dentist 3 | emergency 9 | teeth whitening 18 | implants not found
moved = cl.tracked(project, [first_check, second_check], 7, TODAY)
same("tracked keywords in position groups, against the check before the period (15 September)",
     ([(b["label"], b["count"], b["change"]) for b in moved["buckets"]], moved["tracked"], moved["compared"]),
     ([("#1-3", 2, 1), ("#4-10", 1, -1), ("#11-20", 1, 0), ("#21+", 0, 0)], 5, date(2026, 9, 15)))
same("4 up (dentist, emergency, invisalign, and teeth whitening newly ranking), 1 down (implants lost)",
     (moved["up"], moved["down"]), (4, 1))
alone = cl.tracked(project, [second_check], 30, TODAY)
same("one check: the groups, no changes yet", ([b["change"] for b in alone["buckets"]], alone["up"]),
     ([None, None, None, None], None))
same("no check yet", cl.tracked(project, [], 30, TODAY), None)
same("position 21 and later are #21+", [cl.bucket_of(p) for p in (1, 3, 4, 10, 11, 20, 21, 87, None)],
     ["#1-3", "#1-3", "#4-10", "#4-10", "#11-20", "#11-20", "#21+", "#21+", None])

standard_crawl = {**standard, "module": "technical", "key": "crawl-a", "created": "2026-10-06T07:00:00"}
same("crawl summary as Ahrefs counts it: 30 crawled, /specials/ redirects, /old-offer/ is broken (404), /wp-admin/ "
     "is blocked by robots.txt (the noindex and header pages aren't), health 73 (22 of 30 pages clean)",
     {k: v for k, v in cl.crawl_summary(standard_crawl).items() if k in ("score", "crawled", "redirects", "broken", "blocked")},
     {"score": 73, "crawled": 30, "redirects": 1, "broken": 1, "blocked": 1})
clean = {**standard_crawl, "key": "crawl-b", "created": "2026-10-13T07:00:00",
         "report": {**standard_crawl["report"], "fetched": "later",
                    "pages": [p for p in standard_crawl["report"]["pages"] if p["status_code"] == 200][:10]}}
both = [{**standard_crawl, "extra": {**standard_crawl["extra"], "domain": "client.com"}},
        {**clean, "extra": {**clean["extra"], "domain": "www.client.com"}}]
latest_health = cl.health("client.com", both)
same("health: the latest crawl (its first 10 pages; / (SSL expiring, site-wide) and /blog/ (broken links) have a "
     "Critical or High finding, /about/ and /contact/ only share a title, so 8 of 10 are clean), up 7 points from 73",
     (latest_health["score"], latest_health["change"], latest_health["crawled"]), (80, 7, 10))
same("no crawl yet", cl.health("other.com", both), None)

client_a = {"id": "a", "name": "Client Dental", "domain": "clientdental.com", "country": "United States",
            "language": "English", "keywords": list(FRK.PLAN), "depth": 20, "queue": "Standard", "daily": True,
            "crawl_pages": 100, "competitors": ["brightsmiles.com", "parkdental.com"]}
client_b = {**client_a, "id": "b", "name": "Other", "domain": "other.com.au", "country": "Australia", "competitors": [],
            "daily": False}
same("a refresh: one overview per client, links for every client and competitor in one bulk request each, the "
     "competitors' traffic in one more", [(n, p.rsplit("/", 2)[-2], len(payload[0].get("targets") or [1]))
                                          for n, p, payload in cl.refresh_requests([client_a, client_b])],
     [("overview|a", "domain_rank_overview", 1), ("overview|b", "domain_rank_overview", 1),
      ("ranks", "bulk_ranks", 4), ("refdomains", "bulk_referring_domains", 4), ("traffic", "bulk_traffic_estimation", 2)])
near("its cost: 2 x $0.01212 + 2 x ($0.024 + 4 x $0.000036) + $0.012 + 2 x $0.00012",
     cl.refresh_estimate([client_a, client_b]), 0.084768, 1e-9)
replies = {"overview|a": result_of(F.OVERVIEW), "ranks": result_of(FP.ranks(["clientdental.com", "brightsmiles.com", "parkdental.com"])),
           "refdomains": result_of(FP.refdomains(["clientdental.com", "brightsmiles.com", "parkdental.com"])),
           "traffic": result_of(FP.traffic(["brightsmiles.com", "parkdental.com"]))}
got = cl.snapshots_from([client_a, client_b], replies)
same("the client's numbers: rank 31, 132 main referring domains, traffic 1,235 (1234.5 rounded up), 189 keywords, "
     "value $5,679, and the competitors' (2310.6 traffic is 2,311)", got["a"], {
         "country": "United States", "rank": 31, "refdomains": 132, "traffic": 1235, "keywords": 189, "value": 5679,
         "competitors": {"brightsmiles.com": {"rank": 44, "refdomains": 380, "traffic": 2311, "keywords": 880},
                         "parkdental.com": {"rank": 27, "refdomains": 90, "traffic": 640, "keywords": 210}}})
same("a client whose requests didn't come back has nothing but its country (and isn't saved)", got["b"],
     {"country": "Australia"})


def failing_links(path, payload, host=None):
    if "bulk_ranks" in path:
        raise core.DataForSEOError("Temporary fault", code=50000)
    if "overview" in path:
        reply = F.OVERVIEW
    elif "referring" in path:
        reply = FP.refdomains(payload[0]["targets"])
    else:
        reply = FP.traffic(payload[0]["targets"])
    return {"result": result_of(reply), "cost": 0.01}


kept_history = {}
cost, problems = cl.refresh([client_a], core.SANDBOX_HOST, call=failing_links, history=kept_history)
same("a request that fails leaves its numbers out and says so; the rest are kept (in the dict given, not the file)",
     (problems, "rank" in kept_history["a"][0], kept_history["a"][0]["refdomains"], cost, cl.HISTORY_FILE.exists()),
     (["ranks: Temporary fault"], False, 132, 0.03, False))

same("health colours, Ahrefs' bands: 91 excellent, 71 good, 31 fair, under that weak",
     [cr.health_band(s)[1] for s in (100, 91, 90, 71, 70, 31, 30, 0, None)],
     ["Excellent", "Excellent", "Good", "Good", "Fair", "Fair", "Weak", "Weak", "Not crawled"])
same("changes: up in green, down in red, none shown for no change", [cr.change_html(v) for v in (303, -18, 0, None)],
     ['<small class="pj-up">+303</small>', '<small class="pj-down">-18</small>', "", ""])
# Both snapshots on the same side of DataForSEO's 1 November 2026 traffic estimate switch (yesterday and today),
# so the traffic change is shown (across the switch it isn't, as checked in section 12d)
card = cr.card_html({**client_a}, cl.crawl_summary(standard_crawl), [
    {"date": (date.today() - timedelta(days=1)).isoformat(), "rank": 30, "refdomains": 120, "traffic": 1000,
     "keywords": 150, "value": 4000},
    {"date": date.today().isoformat(), "rank": 31, "refdomains": 132, "traffic": 1235, "keywords": 189, "value": 5679,
     "country": "United States"}], moved, 3650)
same("the card: health 73 with its page counts, rank 31 (+1), 132 referring domains (+12), traffic 1.2K (+235) worth "
     "$5,679, 189 keywords (+39), 5 tracked (4 up, 1 down) in their groups",
     re.findall(r'pj-big">(?:<span class="pj-badge"[^>]*>)?([^<]+)(?:</span>)?(?:<small class="pj-(?:up|down)">([^<]+)</small>)*',
                card), [("73", ""), ("31", "+1"), ("132", "+12"), ("1.2K", "+235"), ("189", "+39"), ("5", "&#9660;1")])
has("the value under the traffic", card, '<div class="pj-sub">Value: $5,679</div>')
has("up and down arrows on tracked keywords", card, '<small class="pj-up">&#9650;4</small><small class="pj-down">&#9660;1</small>')

records_today = [{**first_check, "module": "rank_check", "project": "a", "mode": "live"}]
plan = du.plan({"a": client_a, "b": client_b}, records_today, {}, TODAY)
same("today's plan for a new client: a rank check, the domain numbers and a crawl (the other client is off)",
     {k: plan[k] for k in ("rank", "metrics", "crawl")}, {"rank": ["a"], "metrics": ["a"], "crawl": ["a"]})
near("and its cost: 5 keywords x 2 pages x $0.0006 + numbers $0.072576 + 100 pages x $0.00015", plan["cost"],
     0.006 + 0.072576 + 0.015, 1e-9)
done_today = du.plan({"a": client_a}, [{**second_check, "module": "rank_check", "project": "a", "mode": "live",
                                        "created": f"{TODAY}T07:00:00", "finished": f"{TODAY}T07:05:00"},
                                       {**standard_crawl, "mode": "live", "created": "2026-10-15T07:00:00",
                                        "extra": {**standard_crawl["extra"], "domain": "clientdental.com"}}],
                     {"a": [{"date": "2026-10-16", "rank": 31}]}, TODAY)
same("checked today, numbers 4 days old, crawled 5 days ago: nothing to do", done_today,
     {"rank": [], "metrics": [], "crawl": [], "cost": 0.0})
month = du.monthly_cost({"a": client_a, "b": client_b})
near("a month for the one client on the daily update: $0.006 x 30 + $0.072576 x 30 / 7 + $0.015 x 30 / 7",
     month["total"], 0.18 + 0.072576 * 30 / 7 + 0.015 * 30 / 7, 1e-9)

# Scheduled crawls: how often and in which mode, per client. The last crawl was 10 days before TODAY (10 October).
crawled_before = [{**standard_crawl, "mode": "live", "created": "2026-10-10T07:00:00",
                   "extra": {**standard_crawl["extra"], "domain": "clientdental.com"}}]
fortnightly = {**client_a, "crawl_every": 14, "crawl_mode": "JavaScript", "crawl_pages": 200}
same("every 2 weeks: not due 10 days after the last crawl", du.plan({"a": fortnightly}, crawled_before, {}, TODAY)["crawl"], [])
same("every week: due", du.plan({"a": client_a}, crawled_before, {}, TODAY)["crawl"], ["a"])
same("off: never", du.plan({"a": {**client_a, "crawl_every": 0}}, [], {}, TODAY)["crawl"], [])
empty_crawl = [{**crawled_before[0], "created": f"{TODAY}T06:00:00", "report": {"summary": {}, "pages": []}}]
same("a crawl that came back empty today doesn't count as the latest", du.plan({"a": client_a}, empty_crawl, {}, TODAY)["crawl"],
     ["a"])
same("the scheduled crawl's settings: the client's pages and mode, with structured data and the sitemap",
     du.crawl_settings(fortnightly), {"pages": 200, "mode": "JavaScript", "lighthouse": False, "schema": True,
                                      "sitemap": True, "spell": False})
near("a month of it: 200 pages x $0.0015 = $0.30 a crawl, 30 / 14 crawls",
     du.monthly_cost({"a": fortnightly})["crawls"], 0.30 * 30 / 14, 1e-9)
same("no crawls a month when they're off", du.monthly_cost({"a": {**client_a, "crawl_every": 0}})["crawls"], 0)

xml = scheduler.task_xml("06:30", python="C:\\Windows\\pyw.exe", user="PC\\me")
same("the scheduled task: daily at 06:30 from tomorrow, run late if the computer was off, never twice at once, "
     "running daily_update.py with the dashboard's Python", [part in xml for part in (
         f"<StartBoundary>{date.today() + timedelta(days=1)}T06:30:00</StartBoundary>", "<DaysInterval>1</DaysInterval>",
         "<StartWhenAvailable>true</StartWhenAvailable>", "<MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>",
         "<Command>C:\\Windows\\pyw.exe</Command>", str(scheduler.SCRIPT), "<UserId>PC\\me</UserId>",
         "<LogonType>InteractiveToken</LogonType>")], [True] * 8)
sent_to_windows = []
real_schtasks = scheduler._schtasks
scheduler._schtasks = lambda *args: (sent_to_windows.append(args), (True, "SUCCESS"))[1]
ok_on, message_on = scheduler.turn_on("07:15")
ok_off, _ = scheduler.turn_off()
scheduler._schtasks = lambda *args: (True, "Folder: \\\nTaskName: \\Intrycks SEO daily update\n"
                                           "Next Run Time: 21/10/2026 07:15:00\nLast Run Time: 20/10/2026 07:15:01\n"
                                           "Last Result: 0\n")
same("turning it on and off asks Windows to create (from a file it then deletes) and delete the task; its status read back",
     ([a[:4] + a[5:] for a in sent_to_windows[:1]] + sent_to_windows[1:], ok_on, ok_off, message_on,
      os.path.exists(sent_to_windows[0][4]), scheduler.status()),
     ([("/Create", "/TN", scheduler.TASK_NAME, "/XML", "/F"), ("/Delete", "/TN", scheduler.TASK_NAME, "/F")], True, True,
      "Daily update on, every day at 07:15.", False,
      {"next": "21/10/2026 07:15:00", "last": "20/10/2026 07:15:01", "result": "0"}))
scheduler._schtasks = lambda *args: (False, "ERROR: The system cannot find the file specified.")
same("not set up: no status", scheduler.status(), None)
scheduler._schtasks = real_schtasks
print("Projects: OK")

# ---------------------------------------------------------------------------
# 12c. Competitors: real competitors first, giant sites and directories apart, with the reason
#      (every expected number is worked out in tests/fixtures_comp.py)
# ---------------------------------------------------------------------------
import competitor_engine as ce
import fixtures_comp as FC

same("directories, social sites and public sites are recognised, subdomains too",
     [ce.platform_kind(d) for d in ("m.yelp.com", "www.facebook.com", "city.gov", "parks.vic.gov.au", "meatfarm.com",
                                    "box.com")],
     ["Directory or review site", "Social network or forum", "Government or education site",
      "Government or education site", None, None])
same("visibility per position: first 1, tenth 0.1, page two 0.05, then nothing",
     [ce.weight(p) for p in (1, 5, 10, 11, 20, 21, None)], [1.0, 0.6, 0.1, 0.05, 0.05, 0.0, 0.0])
same("one country's search: 100 candidates, organic only, DataForSEO's 17 biggest sites left out",
     ce.overlap_task("www.farm.com", 2840, "en"),
     {"target": "farm.com", "location_code": 2840, "language_code": "en", "limit": 100, "exclude_top_domains": True,
      "item_types": ["organic"]})
same("worldwide: each of the five markets, 50 candidates each, in English",
     [(t["location_code"], t["language_code"], t["limit"]) for t in ce.world_tasks(ce.overlap_task, FC.CLIENT)],
     [(2840, "en", 50), (2036, "en", 50), (2826, "en", 50), (2124, "en", 50), (2554, "en", 50)])
for (scope, basis, n, queue), want in [(("Local", "topics", 10, "Standard"), 10 * 0.0006),
                                       (("Local", "topics", 10, "Priority"), 10 * 0.0012),
                                       (("Country", "client", 0, "Standard"), 0.012 + 100 * 0.00012),
                                       (("Worldwide", "client", 0, "Standard"), 5 * (0.012 + 50 * 0.00012)),
                                       (("Country", "topics", 4, "Standard"), 0.012 + 100 * 0.00012),
                                       (("Worldwide", "topics", 4, "Standard"), 5 * (0.012 + 50 * 0.00012))]:
    near(f"cost of a {scope} search on {basis}", ce.estimate(scope, basis, n, queue), want, 1e-9)

us = {"result": result_of(FC.overlap({"target": FC.CLIENT, "location_code": 2840})), "extra": {"target": FC.CLIENT}}
found = ce.overlap(us)
same("the client's own keyword count comes from the reply", (found["client_keywords"], found["estimated"]), (90, False))
same("kept, closest match first (www. dropped)", [r["domain"] for r in found["kept"]],
     ["cairnfarm.com", "meatfarm.com", "grassbeef.com"])
for domain, want in (("cairnfarm.com", 4.333), ("meatfarm.com", 4.108), ("grassbeef.com", 1.212)):
    near(f"match of {domain}", next(r for r in found["kept"] if r["domain"] == domain)["match"], want, 0.001)
meat = next(r for r in found["kept"] if r["domain"] == "meatfarm.com")
same("meatfarm.com: shared, their keywords, share of the client's, their top 20",
     (meat["shared"], meat["theirs"], round(meat["share_of_client"]), meat["top20"]), (27, 4800, 30, 16))
same("left out, most shared first, each with its reason", [(r["domain"], r["why"]) for r in found["left"]], [
    ("bigrecipes.com", "Giant site: 2M keywords, and only 1 in 66,667 is one of the client's"),
    ("beefclub.com", "Not in the top 20 for any shared keyword"),
    ("mapquest.com", "Directory or review site"),
    ("city.gov", "Government or education site"),
    ("tinyblog.com", "Only 2 shared keywords (2% of the client's)")])
world = {"result": [r for t in ce.world_tasks(ce.overlap_task, FC.CLIENT) for r in result_of(FC.overlap(t))],
         "extra": {"target": FC.CLIENT}}
found = ce.overlap(world)
same("worldwide: the client's keywords added up over the markets", found["client_keywords"], 100)
same("worldwide order", [r["domain"] for r in found["kept"]],
     ["meatfarm.com", "cairnfarm.com", "newfarm.com.au", "grassbeef.com"])
for domain, want in (("meatfarm.com", 4.525), ("cairnfarm.com", 4.111), ("newfarm.com.au", 4.0), ("grassbeef.com", 1.15)):
    near(f"worldwide match of {domain}", next(r for r in found["kept"] if r["domain"] == domain)["match"], want, 0.001)
# Without the client's own row (as in DataForSEO's sample replies) the largest shared count stands in for its keywords
guess = ce.overlap({"result": [{"items": [FC.item("a.com", 40, 400, 3), FC.item("b.com", 12, 100, 2)]}],
                    "extra": {"target": "x.com"}})
same("client count estimated", (guess["client_keywords"], guess["estimated"]), (40, True))
near("a.com: 40 / sqrt(40 x 400)", guess["kept"][0]["match"], 31.623, 0.001)

vis = ce.analyse({"module": "competitors_topics", "result": result_of(FC.topics({"location_code": 2840})),
                  "extra": {"target": "client.com"}})
same("chosen keywords: kept, most visible first", [r["domain"] for r in vis["kept"]], ["rivaldental.com", "smiles.com"])
near("rivaldental.com visibility", vis["kept"][0]["visibility"], 62.5, 1e-9)
near("smiles.com visibility (15 counts, 30 doesn't)", vis["kept"][1]["visibility"], 26.25, 1e-9)
same("rivaldental.com: top 10, top 20, average, best", (vis["kept"][0]["top10"], vis["kept"][0]["top20"],
                                                        round(vis["kept"][0]["avg_position"], 1), vis["kept"][0]["best"]),
     (3, 3, 2.7, 1))
same("chosen keywords: left out", [(r["domain"], r["why"]) for r in vis["left"]],
     [("yelp.com", "Directory or review site"), ("oneoff.com", "Shows up in only 1 of the 4 searches")])
same("the client's own line", (round(vis["client"]["visibility"], 6), vis["client"]["top10"], vis["client"]["top20"]),
     (21.25, 1, 2))

# Local, from the rank check fixture's second check: the client at 3, 9, 18, not found, and 1 (featured snippet);
# rivalN at position N, one lower where the client is above it, and one lower again after the snippet
local = ce.analyse({**fake_check(2), "module": "rank_check"})
same("local: the client's line", (round(local["client"]["visibility"], 6), local["client"]["top10"],
                                  local["client"]["top20"], local["client"]["pack"]), (41.0, 3, 4, 1))
same("local: kept, most visible first", [r["domain"] for r in local["kept"]],
     ["rival1.com", "rival2.com", "rival4.com", "rival3.com", "rival5.com", "rival6.com", "rival7.com", "rival8.com",
      "rival9.com", "rival10.com"])
same("local: visibility", [round(r["visibility"], 6) for r in local["kept"]], [98, 88, 68, 62, 58, 48, 38, 28, 14, 8])
same("local: a map pack business seen once is left out", [(r["domain"], r["pack"], r["why"]) for r in local["left"]],
     [("smileco.com", 1, "Shows up in only 1 of the 5 searches")])
PLACES = [{"name": "St. Louis Park,Minnesota,United States"}, {"name": "Saint Paul,Minnesota,United States"},
          {"name": "Stamford,Connecticut,United States"}]
same("city search: St, St. and Saint are the same word, and a comma's spacing doesn't matter",
     [[p["name"].split(",")[0] for p in core.match_locations(PLACES, q)]
      for q in ("Saint Louis Park", "st louis park", "St Paul", "stamford", "paul,minnesota")],
     [["St. Louis Park"], ["St. Louis Park"], ["Saint Paul"], ["Stamford"], ["Saint Paul"]])
print("Competitors: OK")

# ---------------------------------------------------------------------------
# 12d. Prices and labels people read before paying
# ---------------------------------------------------------------------------
# What DataForSEO charged in the user's saved site audits: history $0.12 + 13 months x $0.0012 = $0.1356; whois
# $0.12 + $0.0012 = $0.1212, plus technologies at the higher listed price, $0.012 + $0.0012 = $0.0132
assert sa.MODULES["history"]["est"] >= 0.12 + 13 * 0.0012, "the traffic history estimate is under what it costs"
assert sa.MODULES["tech"]["est"] >= 0.1212 + 0.0132, "the technology and domain facts estimate is under what it costs"
near("Standard audit: 0.012 + 0.136 + 0.015 + 0.024 + 0.016 + 0.048 (backlink summary and its spam count)",
     sum(sa.MODULES[m]["est"] for m in sa.PRESETS["Standard"]), 0.251, 1e-9)
near("Full audit: Standard + 0.05 + 0.025 + 0.135", sum(sa.MODULES[m]["est"] for m in sa.PRESETS["Full audit"]),
     0.461, 1e-9)
for mod, parts_est in sa.PART_EST.items():
    near(f"{mod}: its requests add up to the section's price", sum(parts_est.values()), sa.MODULES[mod]["est"], 1e-9)
# KD is shown rounded to a whole number, so its band follows the rounded number (Python rounds a half to even,
# as the shown number does: 29.5 shows as 30, 14.5 as 14)
same("KD bands for numbers with decimals, as shown",
     [ui.kd_band(v)[0] for v in (0, 14, 14.4, 14.5, 14.6, 29.5, 49.5, 69.4, 84.6, 100, 104)],
     ["Very easy", "Very easy", "Very easy", "Very easy", "Easy", "Possible", "Difficult", "Difficult", "Very hard",
      "Very hard", "Very hard"])
same("a missing KD has no band (it was counted as Very hard)", [ui.kd_band(v) for v in (None, float("nan"), "n/a")],
     [(None, None)] * 3)

# Spent today, from the saved records: survives reloads, counts a site audit through its sections only, and a
# crawl at what it was charged
day = date(2026, 11, 2)
spend = [{"mode": "live", "created": "2026-11-02T09:00:00", "module": "keywords", "cost": 0.0132},
         {"mode": "live", "created": "2026-11-02T10:00:00", "module": "sa_overview", "cost": 0.0121},
         {"mode": "live", "created": "2026-11-02T10:00:05", "module": "site_audit", "cost": 0.0121},  # its section
         {"mode": "live", "created": "2026-11-02T11:00:00", "module": "technical", "cost": 0.1185},
         {"mode": "sandbox", "created": "2026-11-02T12:00:00", "module": "keywords", "cost": 0.0},
         {"mode": "live", "created": "2026-11-01T23:59:00", "module": "keywords", "cost": 0.5}]
near("spent on 2 Nov: 0.0132 + 0.0121 + 0.1185 (the audit itself, Sandbox and 1 Nov left out)",
     core.spent_on(day, spend, entries=[]), 0.1438, 1e-9)
# With the spending log from 10:30: the records before then (0.0132 + 0.0121), then the log, which keeps a charge
# even when its saved result was replaced (0.05 twice for the same search) and a crawl's refund (-0.021)
log = [{"started": "2026-11-02T10:30:00"}, {"time": "2026-11-02T10:30:00", "cost": 0.05},
       {"time": "2026-11-02T10:40:00", "cost": 0.05}, {"time": "2026-11-02T11:00:00", "cost": 0.045},
       {"time": "2026-11-02T11:20:00", "cost": -0.021}, {"time": "2026-11-03T08:00:00", "cost": 0.3}]
near("spent on 2 Nov with the log: 0.0132 + 0.0121 + 0.05 + 0.05 + 0.045 - 0.021", core.spent_on(day, spend, log),
     0.1493, 1e-9)
same("when the log began", core.ledger_started(log), "2026-11-02T10:30:00")
# Your usage over 30 days to 3 Nov (from 5 Oct), and what it went on. Records count only before the log began.
LABS, CRAWL, MAPS, LINKS = ("/v3/dataforseo_labs/google/keyword_ideas/live", "/v3/on_page/task_post",
                            "/v3/serp/google/maps/task_post", "/v3/backlinks/summary/live")
use_log = [{"started": "2026-11-02T10:30:00"},
           {"time": "2026-11-02T10:30:00", "cost": 0.05, "what": LABS},
           {"time": "2026-11-02T10:40:00", "cost": 0.05, "what": LABS},
           {"time": "2026-11-02T11:00:00", "cost": 0.045, "what": CRAWL},
           {"time": "2026-11-02T11:20:00", "cost": -0.021, "what": CRAWL},  # the crawl's refund
           {"time": "2026-11-03T08:00:00", "cost": 0.3, "what": MAPS},
           {"time": "2026-10-05T08:00:00", "cost": 0.2, "what": LINKS},     # the first of the 30 days
           {"time": "2026-10-04T08:00:00", "cost": 0.7, "what": LINKS}]     # a day too early
use_records = [
    {"mode": "live", "created": "2026-11-02T09:00:00", "module": "keywords", "cost": 0.0132,
     "path": "/v3/dataforseo_labs/google/keyword_suggestions/live"},
    {"mode": "live", "created": "2026-11-02T10:00:00", "module": "sa_overview", "cost": 0.0121,
     "path": "/v3/dataforseo_labs/google/domain_rank_overview/live"},
    {"mode": "live", "created": "2026-11-02T10:00:05", "module": "site_audit", "cost": 0.0121},  # its section
    {"mode": "live", "created": "2026-11-02T11:00:00", "module": "technical", "cost": 0.024},  # in the log already
    {"mode": "live", "created": "2026-10-20T10:00:00", "module": "localgrid", "cost": 0.06},
    {"mode": "sandbox", "created": "2026-11-02T12:00:00", "module": "keywords", "cost": 0.0}]
used = core.usage(30, date(2026, 11, 3), use_records, use_log)
near("30 days: 0.2 links + 0.06 + 0.3 maps + 0.05 + 0.05 + 0.0132 + 0.0121 data + 0.045 - 0.021 crawl",
     used["total"], 0.7093, 1e-9)
near("today, 3 Nov: the Maps scan", used["today"], 0.3, 1e-9)
same("by what it was for, most first", list(used["by_kind"]),
     ["Google Maps", "Backlinks", "Keyword and domain data", "Site crawls"])
near("Google Maps 0.3 + 0.06", used["by_kind"]["Google Maps"], 0.36, 1e-9)
near("keyword and domain data 0.05 + 0.05 + 0.0132 + 0.0121", used["by_kind"]["Keyword and domain data"], 0.1253, 1e-9)
near("site crawls after the refund 0.045 - 0.021", used["by_kind"]["Site crawls"], 0.024, 1e-9)
same("days with usage", list(used["by_day"]), ["2026-10-05", "2026-10-20", "2026-11-02", "2026-11-03"])
near("2 Nov matches Spent that day", used["by_day"]["2026-11-02"], core.spent_on(date(2026, 11, 2), use_records, use_log), 1e-9)
same("the window starts 29 days before", used["first"], "2026-10-05")
same("what counts as a domain", [core.valid_domain(d) for d in (
    "not a domain", "client.com", HTTPS + "www.shop.client.co.uk/page", "localhost", "client", "-bad.com", "kc_farm.com",
    "1.2.3.4", "münchen.de")], [False, True, True, False, False, False, False, False, True])
# A crawl of something that isn't a domain is refused before anything is sent, wherever it starts (the Start
# button, Retry, the daily update's scheduled crawl)
sent = len(harness.CALLS)
for typed in ("kcfarmstand", "www.client com", "not a domain"):
    try:
        ta.start_crawl(typed, {"pages": 100, "mode": "Standard"})
        refused = None
    except core.DataForSEOError as err:
        refused = str(err)
    same(f"no crawl of {typed!r}", refused, core.DOMAIN_HINT)
same("and nothing was sent", len(harness.CALLS), sent)
try:
    rt.create_project("Client", "kcfarmstand", ["dentist"], "United States", "English", None, "desktop", 20,
                      "Standard")
    refused = None
except ValueError as err:
    refused = str(err)
same("a project needs a real domain too", refused, core.DOMAIN_HINT)
core.save_app_state(mode="Live", fresh=False)
core.save_app_state(fresh=True)
same("the switches are remembered, each change kept", core.load_app_state(), {"mode": "Live", "fresh": True})
core.STATE_FILE.unlink()
same("nothing remembered yet: an empty state", core.load_app_state(), {})

# DataForSEO's new traffic estimate is the default from 1 November 2026
same("which estimate numbers use, by the day they were fetched",
     [core.etv_model(w) for w in ("2026-10-31T23:59:00", "2026-11-01T00:05:00", date(2026, 11, 2), "", None)],
     ["earlier", "new", "new", None, None])
across = [{"date": "2026-10-15", "traffic": 1000, "keywords": 100, "competitors": {"rival.com": {"traffic": 400}}},
          {"date": "2026-10-29", "traffic": 1100, "keywords": 110, "competitors": {"rival.com": {"traffic": 420}}},
          {"date": "2026-11-05", "traffic": 1500, "keywords": 120, "competitors": {"rival.com": {"traffic": 700}}},
          {"date": "2026-11-12", "traffic": 1560, "keywords": 125, "competitors": {"rival.com": {"traffic": 690}}}]
nov12 = date(2026, 11, 12)
same("traffic over 30 days: only since the switch, 1,560 - 1,500 = +60 (across it, it would read +560)",
     cl.trend(across, "traffic", 30, today=nov12), (1560, 60, [1500, 1560]))
same("a competitor's traffic the same way: 690 - 700", cl.trend(across, "traffic", 30, today=nov12, who="rival.com"),
     (690, -10, [700, 690]))
same("keyword counts aren't estimates, so they compare across it: 125 - 100",
     cl.trend(across, "keywords", 30, today=nov12)[:2], (125, 25))
same("before the switch nothing changes: 1,100 - 1,000", cl.trend(across[:2], "traffic", 30, today=date(2026, 10, 30)),
     (1100, 100, [1000, 1100]))
same("the card says so while the period reaches back before the switch, and not after",
     [cl.etv_switch_in_period(across, 30, today=nov12), cl.etv_switch_in_period(across, 7, today=nov12),
      cl.etv_switch_in_period(across[:2], 30, today=date(2026, 10, 30))], [True, False, False])
same("site audits after the switch explain the traffic history", (
    "earlier way of estimating" in sa.history_note({"created": "2026-11-02T10:00:00"}),
    sa.history_note({"created": "2026-10-20T10:00:00"})), (True, ""))

# ---------------------------------------------------------------------------
# 13. Look: tables fit their rows, and coloured labels stay readable on white
# ---------------------------------------------------------------------------

# 9 rows and the header at 31px each, plus 3px of border
same("table of 9 rows", ui.table_height(9, 360), 313)
same("table of 20 rows stops at the cap", ui.table_height(20, 360), 360)
same("empty table keeps its header", ui.table_height(0, 300), 34)
same("grade D label", ta.grade_style("D"), "background:#FFEDD5;color:#9A3412")


def contrast(one, two):
    """WCAG contrast ratio between two #RRGGBB colours."""
    def luminance(color):
        rgb = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        rgb = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
    light, dark = sorted((luminance(one), luminance(two)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


near("contrast of black on white", contrast("#000000", "#FFFFFF"), 21, 0.01)
# Text needs 4.5 to 1 (WCAG AA): letters on their tints, severity numbers on white cards, white on the accent button
for letter, (background, text) in ta.GRADE_STYLE.items():
    assert contrast(text, background) >= 4.5, f"grade {letter} label reads at {contrast(text, background):.2f} to 1"
for intent, (background, text) in ui.INTENT_TINT.items():
    assert contrast(text, background) >= 4.5, f"{intent} label reads at {contrast(text, background):.2f} to 1"
for severity, color in ta.SEVERITY_COLOR.items():
    assert contrast(color, ui.WHITE) >= 4.5, f"{severity} number reads at {contrast(color, ui.WHITE):.2f} to 1"
assert contrast(ui.WHITE, ui.ACCENT) >= 4.5, "white on the accent button"
print("Look: OK")

# ---- The desktop app (desktop_app.py): its window and splash, without opening anything
import desktop_app  # noqa: E402
same("the splash reads its colours from ui.py's tokens", [desktop_app.token(t) for t in ("WHITE", "LINE", "INK", "INK_3")],
     [ui.WHITE, ui.LINE, ui.INK, ui.INK_3])
window = desktop_app.edge_command(Path("msedge.exe"))
same("an Edge app window on the dashboard, with its own profile and no first-run screens",
     window[1:5], ["--app=" + "http:" + "/" * 2 + "127.0.0.1:8510", f"--user-data-dir={desktop_app.PROFILE}",
                   "--no-first-run", "--no-default-browser-check"])
same("its own port, so run.bat (8501) still works beside it", desktop_app.PORT, 8510)
print("Desktop app: OK")

# ---- Only this PC can reach the dashboard: run.bat and the previews read config.toml, the desktop app passes the same
import tomllib  # noqa: E402
server = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))["server"]
same("Streamlit listens on this PC only, not the Wi-Fi", server.get("address"), "127.0.0.1")
same("the desktop app uses the same address", desktop_app.HOST, "127.0.0.1")
same("run.bat doesn't override it", "--server.address" in (ROOT / "run.bat").read_text(encoding="utf-8"), False)
print("Local only: OK")

# ---------------------------------------------------------------------------
# 14. House rules in every project file: no em dashes, no double slashes
# ---------------------------------------------------------------------------

EM_DASH = chr(0x2014)
DOUBLE_SLASH = "/" * 2
sys.path.insert(0, str(ROOT / "tools"))
import team_copy  # noqa: E402
# Only the program's own files: static holds third-party fonts and Leaflet; the user's data files (client lists, Google
# numbers, which hold web addresses) are left out, and secrets.toml and the Google robot's key are never opened, not
# even by the tests. team_copy's lists are the data files the program never ships.
SKIP = {"static", ".git", "__pycache__"} | team_copy.NEVER_FOLDERS
problems = []
for folder, subfolders, files in os.walk(ROOT):
    subfolders[:] = [d for d in subfolders if d not in SKIP]
    for name in files:
        if name in team_copy.NEVER_FILES or Path(name).suffix not in (".py", ".md", ".toml", ".bat", ".txt", ".json"):
            continue
        path = Path(folder) / name
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if EM_DASH in line:
                problems.append(f"{path.relative_to(ROOT)} line {n} has an em dash")
            if DOUBLE_SLASH in line:
                problems.append(f"{path.relative_to(ROOT)} line {n} has a double slash")
same("house rules in project files", problems, [])
print("House rules: OK")
