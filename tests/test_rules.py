"""The dashboard's calculations and house rules, checked against answers worked out by hand.

No app screens here: each piece of logic is called directly, so a wrong number fails with a clear message.
"""
import os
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
same("findings per severity", {s: len([f for f in findings if f["severity"] == s]) for s in ta.SEVERITY_ORDER},
     {"Critical": 2, "High": 7, "Medium": 13, "Low": 12})
same("checks that ran and passed", len(passed), 31)
same("category scores and finding counts", {c["Category"]: (c["Score"], c["Findings"])
                                            for c in ta.category_scores(findings, passed)}, {
    "Site-wide setup": (99, 1),             # site loads on its bare IP address (Low)
    "Status codes and redirects": (80, 4),  # 4xx (Critical), soft 404 (Medium), redirecting URL and links to it (Low)
    "Indexing and canonicals": (88, 3),     # canonical to a redirect (High), orphan (Medium), missing canonical (Low)
    "Titles and metadata": (64, 9),         # 15 + 8 + 3 + 3 + 3 + 1 + 1 + 1 + 1 = 36 points
    "Content": (81, 3),                     # duplicate content and lorem ipsum (High), thin pages (Medium)
    "Links": (89, 2),                       # broken links (High), https pages linking to http (Medium)
    "Images": (97, 1),                      # images without alt text (Medium)
    "Performance": (76, 7),                 # slow pages (High), 5 Medium, render-blocking files (Low)
    "Security": (91, 2),                    # SSL expiring within 30 days (High), server software visible (Low)
    "HTML and URLs": (98, 2),               # frames, unfriendly URL (Low)
})
same("category points still follow the Intrycks rule: 137 deducted, floored at 0", ta.score(findings), 0)
# Pages with a Critical or High finding: /old-offer/ (4xx), /faq/ (no title), /about/ and /contact/ (duplicate title),
# /blog/, /services/ and /insurance/ (broken links), / and /gallery/ (slow, and /gallery/ canonical to a redirect),
# /blog/page/2/ (duplicate content) and /services/veneers/ (lorem ipsum): 11 of 30
crawled_pages = crawl["report"]["pages"]
same("health score: share of pages with no Critical or High finding",
     (ta.page_health(findings, crawled_pages), ta.health(findings, crawled_pages)), ((19, 30), 63))
home, a, b = ({"url": f"{SITE}{path}"} for path in ("/", "/a/", "/b/"))
same("only Medium and Low findings: full health", ta.health([finding("Medium"), finding("Low")], [home, a]), 100)
same("a site-wide High finding counts against the home page",
     ta.health([{"severity": "High", "affected": [{"URL": SITE + "/"}], "site": True}], [home, a, b]), 67)
same("a finding on a page that wasn't crawled doesn't count",
     ta.health([{"severity": "Critical", "affected": [{"URL": SITE + "/elsewhere/"}]}], [home, a]), 100)
same("nothing crawled: no score", ta.health([], []), None)
same("needs confirmation", [t for t, _ in ta.needs_confirmation(crawl)], ["Pages blocked from indexing"])

standard = {**crawl, "extra": {**crawl["extra"], "settings": {**crawl["extra"]["settings"], "mode": "Standard",
                                                              "lighthouse": False}}}
checked = {f["id"] for f in sum(ta.build_findings(standard), [])}
same("broken images only checked when resources are loaded", "broken_resources" in checked, False)
same("LCP and CLS only checked in Browser rendering mode", {"slow_lcp", "high_cls"} & checked, set())
same("spelling only checked when turned on", "misspelling" in checked, False)
same("needs confirmation, Standard crawl without Lighthouse", [t for t, _ in ta.needs_confirmation(standard)],
     ["Pages blocked from indexing", "Core Web Vitals not measured", "Images, scripts and stylesheets not loaded"])
near("estimate: 200 pages with resources plus Lighthouse", ta.estimate(200, "With resources", True), 0.095, 1e-9)
near("estimate: 100 pages, Standard", ta.estimate(100, "Standard", False), 0.015, 1e-9)

for spec in ta.PAGE_FINDINGS:
    identifies_only(spec["id"], " ".join((spec["title"], spec["what"], spec["impact"])))
for f in findings + passed:
    identifies_only(f["id"], " ".join((f["title"], f["what"], f["impact"])))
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
same("brand name in a keyword", sa.is_branded("client dental reviews", "clientdental.com"), True)
same("hyphenated brand, words in any order", sa.is_branded("dental client", "client-dental.com"), True)
same("not a branded keyword", sa.is_branded("dentist near me", "clientdental.com"), False)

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
print("Keyword filters: OK")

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
    "This would cost about $0.1020, but your DataForSEO balance is $0.05.")
has("tiny balances show 4 decimals", core.funds_problem(0.002, 0.0012, True), "balance is $0.0012")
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

near("audit cost, 50 reviews: profile 0.0054, Maps 0.002, reviews 5 x 0.0015, posts 0.003 + 0.0015", gbp.estimate(50), 0.0194, 1e-9)
near("audit cost, 20 reviews", gbp.estimate(20), 0.0149, 1e-9)
same("Maps link for a listing", gbp.maps_url("123"), HTTPS + "www.google.com/maps?cid=123")
same("listing targeted by its Google id", gbp.target_of({"cid": "123", "name": "X"}), "cid:123")

maps_items = items_of(FL.point_result(44.9483, -93.348, "Dentist"))
base = {"extra": {"business": {"cid": FL.CLIENT["cid"], "name": "Client Dental"}, "keyword": "Dentist"},
        "parts": {"profile": FG.PROFILE, "maps": maps_items, "reviews": {"items": FG.REVIEWS, "count": 512},
                  "posts": {"items": FG.POSTS, "count": None}}, "notes": []}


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
same("reviews: 3 of 10 have a reply, replies after 1, 2 and 9 days", (rs["reply_rate"], rs["median_reply_days"]), (30.0, 2.0))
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
    ("unanswered_negative", "High"), ("few_photos", "Medium"), ("single_category", "Medium"), ("low_reply_rate", "Medium"),
    ("short_description", "Low"), ("no_logo", "Low"), ("stale_posts", "Low")]))
same("profile score: 100 - 8 - 3 x 3 - 1 x 3", (ta.score(findings), ta.grade(ta.score(findings))), (80, "B"))
same("checks that passed (22 ran)", len(passed), 15)
same("category grades", [(c["Category"], c["Score"], c["Findings"]) for c in gbp.category_scores(findings, passed)],
     [("Profile basics", 95, 3), ("Reviews", 89, 2), ("Photos and posts", 96, 2), ("Local competition", 100, 0)])
by_id = {f["id"]: f for f in findings}
same("unanswered low ratings point at the reviews themselves", [a["URL"] for a in by_id["unanswered_negative"]["affected"]],
     [HTTPS + "www.google.com/maps/reviews/client-dental-review-3", HTTPS + "www.google.com/maps/reviews/client-dental-review-6"])
has("with the stars, age and text", by_id["unanswered_negative"]["affected"][0]["Evidence"], '1 star, 20 days ago: "Review number 3."')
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
no_reviews = gbp.build_findings(audit_of(reviews__reviews=None))
same("reviews that didn't load: their checks are left out, not passed",
     {"unanswered_negative", "low_reply_rate", "no_recent_reviews"} & {f["id"] for f in sum(no_reviews, [])}, set())
for f in sum(gbp.build_findings(audit_of(is_claimed=False, work_time=closed, url=None, phone=None, logo=None)), []) + findings:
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
    "dental implants": (None, "Lost", None, 7), "invisalign": (2, "Same", 0, 2),
    "dental crowns": (None, "Not checked yet", None, None)})
same("trend: 21 minus the position, 0 when not found (up is better)",
     (rows["dentist st louis park"]["Trend"], rows["dental implants"]["Trend"]), ([16, 18], [14, 0]))
same("map pack and page features", (rows["dentist st louis park"]["Local pack"], rows["teeth whitening"]["Features"]),
     ("Yes", ["AI overview"]))
same("first check: 5, 12, 7, 2 found", rt.check_summary(first), {"checked": 5, "found": 4, "top3": 1, "top10": 3, "average": 6.5})
same("second check: 3, 9, 18, 2 found", rt.check_summary(second), {"checked": 5, "found": 4, "top3": 2, "top10": 3, "average": 8.0})
same("movement counts", rt.movement_counts(list(rows.values())), {"Up": 2, "Down": 0, "New": 1, "Lost": 1, "Same": 1})
same("only one check: no movement yet", {r["Status"] for r in rt.keyword_rows(tracked, [first])}, {"", "Not checked yet"})
# In the second check the client holds positions 3, 9 and 2 within the top 10, so rival3, rival9 and rival2 each miss
# one keyword; every other rivalN is at position N for all 5 keywords.
same("competing domains in the top 10", [(r["Domain"], r["Keywords in top 10"], r["Average position"])
                                         for r in rt.competitors(second, "clientdental.com")],
     [("rival1.com", 5, 1.0), ("rival4.com", 5, 4.0), ("rival5.com", 5, 5.0), ("rival6.com", 5, 6.0), ("rival7.com", 5, 7.0),
      ("rival8.com", 5, 8.0), ("rival10.com", 5, 10.0), ("rival2.com", 4, 2.0), ("rival3.com", 4, 3.0), ("rival9.com", 4, 9.0)])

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
# 12. House rules in every project file: no em dashes, no double slashes
# ---------------------------------------------------------------------------

EM_DASH = chr(0x2014)
DOUBLE_SLASH = "/" * 2
SKIP = {"static", ".git", "saved_results", "location_cache", "__pycache__"}  # static: third-party fonts and Leaflet
problems = []
for folder, subfolders, files in os.walk(ROOT):
    subfolders[:] = [d for d in subfolders if d not in SKIP]
    for name in files:
        # secrets.toml is never opened, not even by the tests
        if name == "secrets.toml" or Path(name).suffix not in (".py", ".md", ".toml", ".bat", ".txt", ".json"):
            continue
        path = Path(folder) / name
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if EM_DASH in line:
                problems.append(f"{path.relative_to(ROOT)} line {n} has an em dash")
            if DOUBLE_SLASH in line:
                problems.append(f"{path.relative_to(ROOT)} line {n} has a double slash")
same("house rules in project files", problems, [])
print("House rules: OK")
