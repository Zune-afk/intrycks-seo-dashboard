import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
os.environ.setdefault("INTRYCKS_DATA_DIR", tempfile.mkdtemp(prefix="intrycks-test-"))
DATA = Path(os.environ["INTRYCKS_DATA_DIR"])
import sys, json
import harness
import fixtures_audit as FA
from checks import same, has
from streamlit.testing.v1 import AppTest
APP = str(ROOT / "app.py")
HTTPS = "https:" + "/" * 2
SITE = HTTPS + "client.com"
def errs(at): return [e.value for e in at.exception]
def ok(at, tag):
    e = errs(at); assert not e, (tag, e)
def mk():
    at = AppTest.from_file(APP, default_timeout=90)
    at.secrets["dataforseo"] = {"login": "me@x.com", "password": "abc123"}
    return at
def md(at): return " ".join(m.value for m in at.markdown)
def items(reply): return reply["tasks"][0]["result"][0]["items"]

# The right answers for the sample site audit, worked out from the sample data itself.
months = sorted(items(FA.HISTORY), key=lambda i: (i["year"], i["month"]))
then, now = months[0]["metrics"]["organic"], months[-1]["metrics"]["organic"]
traffic_change = (now["etv"] - then["etv"]) / then["etv"] * 100
ranked = [(i["keyword_data"]["keyword"], i["keyword_data"]["search_intent_info"]["main_intent"],
           round(i["ranked_serp_element"]["serp_item"]["etv"]), i["ranked_serp_element"]["serp_item"]["rank_group"])
          for i in items(FA.RANKED_RICH)]
# Shares use the unrounded traffic (a small site has many keywords under 1 visit); "client" as a whole word is the
# brand (the sample audit has no site title and no client on the Projects page)
raw = [(i["keyword_data"]["keyword"], i["keyword_data"]["search_intent_info"]["main_intent"],
        i["ranked_serp_element"]["serp_item"]["etv"]) for i in items(FA.RANKED_RICH)]
visits = sum(v for _, _, v in raw)
branded = sum(v for k, _, v in raw if "client" in k.split())
buyer = sum(v for _, intent, v in raw if intent in ("commercial", "transactional"))
gained = sum(i["new_referring_domains"] for i in items(FA.LINK_HISTORY))
lost = sum(i["lost_referring_domains"] for i in items(FA.LINK_HISTORY))
assert traffic_change >= 10 and gained > lost and branded / visits <= 0.2, "the sample data changed; rework the answers"

at = mk(); at.run(); ok(at, "load")
# ---------------- Site audit
at.switch_page("views/site_audit.py"); at.run(); ok(at, "sa page")
hint = [m.value for m in at.markdown if "Free in Sandbox" in m.value][0]
has("SA sections in the Standard preset", hint, "6 of 9 sections selected")
has("SA cost: 0.012 + 0.136 + 0.015 + 0.024 + 0.016 + 0.048 = 0.251", hint, "about $0.25")
n0 = len(harness.CALLS)
at.text_input(key="sa_domain").input("not a domain")
at.button(key="FormSubmitter:sa_form-Run audit").click().run(); ok(at, "sa not a domain")
has("SA text that isn't a domain is stopped", " ".join(e.value for e in at.error), "That doesn't look like a domain.")
same("SA and nothing is sent", len(harness.CALLS), n0)
at.button(key="sa_preset_Full audit").click().run(); ok(at, "preset")
same("SA Full audit ticks every section", [at.checkbox(key=f"sa_mod_{m}").value for m in (
    "overview", "history", "pages", "keywords", "competitors", "backlinks", "refdomains", "linkgrowth", "tech")], [True] * 9)
has("SA and the count under the boxes says so", [m.value for m in at.markdown if "Free in Sandbox" in m.value][0],
    "9 of 9 sections selected")
n0 = len(harness.CALLS)
at.text_input(key="sa_domain").input(HTTPS + "www.client.com/")
at.button(key="FormSubmitter:sa_form-Run audit").click().run(); ok(at, "sa run")
same("SA requests for a full audit", sorted({c[0].split(".com", 1)[1] for c in harness.CALLS[n0:]} - {"/v3/appendix/user_data"}), [
    "/v3/backlinks/anchors/live", "/v3/backlinks/history/live", "/v3/backlinks/referring_domains/live",
    "/v3/backlinks/summary/live", "/v3/dataforseo_labs/google/competitors_domain/live",
    "/v3/dataforseo_labs/google/domain_rank_overview/live", "/v3/dataforseo_labs/google/historical_rank_overview/live",
    "/v3/dataforseo_labs/google/ranked_keywords/live", "/v3/dataforseo_labs/google/relevant_pages/live",
    "/v3/domain_analytics/technologies/domain_technologies/live", "/v3/domain_analytics/whois/overview/live"])
same("SA every request asked about client.com", {(c[1] or [{}])[0].get("target") for c in harness.CALLS[n0:] if c[1]
                                                 and "whois" not in c[0]}, {"client.com"})
same("SA competitors from Google's organic results only",
     [c[1][0].get("item_types") for c in harness.CALLS[n0:] if "competitors_domain" in c[0]], [["organic"]])
sigs = [m.value for m in at.markdown if 'class="sig"' in m.value]
import re
titles = re.findall(r'sig-title">([^<]+)', " ".join(sigs))
kinds = re.findall(r'sig-tag"[^>]*>([^<]+)', " ".join(sigs))
same("SA what stands out", list(zip(kinds, titles)), [
    ("Risk", "The domain registration expires in 39 days"),      # sample WHOIS expiry is 39 days from today
    ("Watch", "12 backlinks point to pages that return errors"),
    ("Opportunity", "100 keywords rank in positions 4 to 20"),   # 40 in 4 to 10, 60 in 11 to 20
    ("Strength", "More keywords gained (3) than lost (1)"),
    ("Strength", f"Estimated organic traffic is up {traffic_change:.0f}% since Oct 2025"),
    ("Strength", f"Gained more linking domains ({gained}) than lost ({lost}) since Oct 2025"),  # first month of data
    ("Note", f"{100 - branded / visits * 100:.0f}% of keyword traffic comes from non-branded searches"),
    ("Note", f"{buyer / visits * 100:.0f}% of keyword traffic has commercial or transactional intent"),
    ("Note", "Closest competitor: rival.com"),                    # client.com itself is left out
])
same("SA headline numbers", [(m.label, m.value, m.delta) for m in at.metric][:4], [
    ("Est. monthly organic traffic", "1.2K", f"{traffic_change:+.0f}% since Oct 2025"),
    ("Ranking keywords", "189", "+34% since Oct 2025"),           # 140 keywords a year ago, 188 now
    ("Keywords in top 10", "57", ""), ("Referring domains", "210", "181 without spam")])  # FA.CLEAN: 181
same("SA tabs", [t.label for t in at.tabs], ["Traffic", "Keywords", "Pages", "Competitors", "Backlinks", "Technology"])
same("SA no section failed", [w.value for w in at.warning], [])
# brand filter + striking toggle
seg = [s for s in at.segmented_control if s.key and s.key.startswith("sa-brand")][0]
seg.set_value("Branded").run(); ok(at, "branded")
caption = " ".join(c.value for c in at.caption if "top keywords shown" in c.value)
has("SA branded keywords", caption,
    f"2 of {len(ranked)} top keywords shown. 2 are branded, bringing {branded / visits * 100:.0f}% of their estimated traffic.")
tog = [t for t in at.toggle if t.key and t.key.startswith("sa-strike")][0]
seg = [s for s in at.segmented_control if s.key and s.key.startswith("sa-brand")][0]; seg.set_value("All")
tog.set_value(True).run(); ok(at, "striking")
caption = " ".join(c.value for c in at.caption if "top keywords shown" in c.value)
has("SA keywords in positions 4 to 20", caption, f"{len([r for *_, r in ranked if 4 <= r <= 20])} of {len(ranked)} top keywords shown")

# ---------------- Technical audit
at.switch_page("views/technical_audit.py"); at.run(); ok(at, "ta page")
at.radio(key="ta_mode").set_value("With resources"); at.checkbox(key="ta_lighthouse").check(); at.slider(key="ta_pages").set_value(200)
at.run(); ok(at, "ta settings")
estimate = [m.value for m in at.markdown if "class='estimate'" in m.value][0]
has("TA estimate: 200 pages x $0.00045, plus $0.005 for Lighthouse", estimate, "$0.095")
for typed in ("kcfarmstand", "www.client com"):  # no dot, a space: what a tester types first
    n0 = len(harness.CALLS)
    at.text_input(key="ta_target").input(typed)
    at.button(key="FormSubmitter:ta_form-Start crawl").click().run(); ok(at, f"ta {typed}")
    has(f"TA {typed!r} is stopped with the Site audit's hint", " ".join(e.value for e in at.error),
        "That doesn't look like a domain.")
    same(f"TA {typed!r}: nothing is sent", len(harness.CALLS), n0)
at.text_input(key="ta_target").input("client.com")
at.button(key="FormSubmitter:ta_form-Start crawl").click().run(); ok(at, "ta start")
same("TA a real domain clears the hint", [e.value for e in at.error if "look like a domain" in e.value], [])
post = [c[1] for c in harness.CALLS if "task_post" in c[0]][-1][0]
same("TA crawl request", post, {"target": "client.com", "max_crawl_pages": 200, "enable_www_redirect_check": True,
                                "tag": "intrycks-dashboard", "load_resources": True, "respect_sitemap": True,
                                "validate_micromarkup": True})
same("TA status after start", at.session_state["record_ta"]["status"], "crawling")
for i in range(4):
    at.run(); ok(at, f"poll {i}")
    if at.session_state["record_ta"]["status"] == "finished":
        break
rec = at.session_state["record_ta"]
same("TA crawl finished", rec["status"], "finished")
same("TA report parts", (sorted(rec["report"].keys()), rec["report"]["notes"]), (
    ["broken_links", "details", "dup_desc", "dup_titles", "fetched", "hreflang_links", "http_links", "lighthouse",
     "nofollow_links", "non_indexable", "notes", "page_details", "pages", "redirect_links", "redirects", "sitemap",
     "summary"], []))
tiles = re.findall(r'tile-label">([^<]+)</div><div class="tile-value"[^>]*>([^<]+)', md(at))
# Worked out by hand in test_rules.py: 22 of 30 pages have no Critical or High finding, so 73. The sitemap adds
# two Medium and two Low findings to the 2 Critical, 4 High, 16 Medium and 14 Low found there.
same("TA score tiles", tiles[:7], [("Health score", "73"), ("Critical", "2"), ("High", "4"), ("Medium", "18"),
                                   ("Low", "16"), ("OnPage score", "87"), ("Mobile performance", "58")])
has("TA health score explained on its tile", md(at), "22 of 30 pages with no Critical or High issue")
has("TA cost line in Sandbox", md(at), "Sandbox sample data, free.")
same("TA category grades", re.findall(r'cat-name">([^<]+)</div><div class="cat-sub">([^<]+)', md(at)), [
    ("Site-wide setup", "99 / 100, 1 finding"), ("Status codes and redirects", "80 / 100, 4 findings"),
    ("Indexing and canonicals", "80 / 100, 7 findings"), ("Titles and metadata", "68 / 100, 10 findings"),
    ("Content", "89 / 100, 2 findings"), ("Links", "89 / 100, 2 findings"), ("Images", "97 / 100, 1 finding"),
    ("Structured data", "96 / 100, 2 findings"), ("Performance", "81 / 100, 7 findings"),
    ("Security", "91 / 100, 2 findings"), ("HTML and URLs", "98 / 100, 2 findings")])
same("TA tabs", [t.label for t in at.tabs][:7], ["Findings (40)", "What's working (33)", "Needs confirmation", "Pages (30)",
                                                 "Indexing and links", "Structured data", "Performance"])
cards = [e.label for e in at.expander if "-badge[" in e.label]
same("TA finding cards", len(cards), 40)
same("TA cards sorted by severity, then pages affected", cards[:3], [
    ":red-badge[Critical] Pages returning 4xx errors, 1 page", ":red-badge[Critical] Missing title tags, 1 page",
    ":orange-badge[High] Pages with broken links, 3 pages"])
# each card has a Where and evidence table, in the order of the cards
titles = [re.sub(r"^:[a-z]+-badge\[[A-Za-z]+\] (.*), [^,]+$", r"\1", c) for c in cards]
evidence = dict(zip(titles, [d.value for d in at.dataframe if list(d.value.columns) == ["URL", "Evidence"]]))
same("TA evidence in the alt text card: images without alt, from each page's image list",
     list(evidence["Images without alt text"]["Evidence"])[-1],
     f"3 of 14 images have no alt text: {SITE}/img/gallery-0.jpg, {SITE}/img/gallery-1.jpg, {SITE}/img/gallery-2.jpg")
same("TA evidence in the frames card: the frame's address, read from the page", list(
    evidence["Frames or iframes"]["Evidence"]), ["Frame: " + HTTPS + "www.google.com/maps/embed?pb=1"])
same("TA evidence in the structured data card", list(evidence["Structured data with errors"]["Evidence"]),
     ["Dentist > telephone: missing field 'telephone'"] * 2)
same("TA needs confirmation", re.findall(r"\*\*([^*]+)\.\*\*", " ".join(m.value for m in at.markdown)),
     ["Pages kept out of search", "Pages left out of the content checks", "No hreflang annotations"])
same("TA what's working", len(re.findall(r'class="tag ok"', md(at))), 33)
# page filter: all pages, plus one option per page-level finding (40 minus 4 site-wide and 3 Lighthouse)
sel = [s for s in at.selectbox if s.key and s.key.endswith("-pagefilter")][0]
same("TA page filter options", len(sel.options), 34)
sel.set_value("Missing title tags").run(); ok(at, "page filter")
pages = [d.value for d in at.dataframe if "Indexable" in d.value.columns][0]
same("TA pages with a missing title", list(pages["URL"]), [SITE + "/faq/"])
same("TA pages table columns", list(pages.columns), ["URL", "Status", "Type", "Indexable", "Title", "H1", "Words",
                                                     "Links in", "Click depth", "Load time (s)", "Schema", "Canonical",
                                                     "Issues", "In sitemap"])
same("TA the page's indexability, canonical, structured data and sitemap", pages.iloc[0][
    ["Indexable", "Canonical", "Schema", "In sitemap"]].tolist(), ["Yes", "None", "WebPage", "Yes"])
broken = [d.value for d in at.dataframe if "Pages linking" in d.value.columns][0]  # the first: broken links
same("TA broken links grouped by where they point", list(zip(broken["Links to"], broken["Pages linking"], broken["Where"])),
     [(SITE + "/old-offer/", 2, "Page content"), (HTTPS + "partner-insurer.com/plans", 1, "Page content")])
same("TA blocked pages are in the Indexing and links tab, as the note says",
     len([d.value for d in at.dataframe if list(d.value.columns) == ["URL", "Reason"]][0]), 3)
# 27 listed in 3 files, all crawled but /sedation-dentistry/; indexable pages that aren't listed: /careers/,
# /privacy-policy/ and /sitemap/ (/blog/page/2/ is a paginated list, left out)
same("TA sitemap against the crawl", [(m.label, m.value) for m in at.metric
                                      if m.label in ("URLs in the sitemap", "Of those, crawled", "Indexable pages not in it",
                                                     "Sitemap files")],
     [("URLs in the sitemap", "27"), ("Of those, crawled", "26"), ("Indexable pages not in it", "3"), ("Sitemap files", "3")])
# 28 pages load (30 minus the 404 and the redirect); /contact/, /thank-you/, /gallery/ and /privacy-policy/ have none
same("TA structured data tab", [(m.label, m.value) for m in at.metric if m.label in (
    "Pages with structured data", "Pages without any", "Pages with validator errors")],
     [("Pages with structured data", "24 of 28"), ("Pages without any", "4"), ("Pages with validator errors", "2")])

# Leave the blog out of the report: 25 pages, 18 of them clean (worked out in test_rules.py), so 72
at.text_area(key=f"ta-{rec['key']}-view-exclude").input("/blog/*")
at.button(key=f"FormSubmitter:ta-{rec['key']}-view-form-Apply").click().run(); ok(at, "leave out")
tiles = dict(re.findall(r'tile-label">([^<]+)</div><div class="tile-value"[^>]*>([^<]+)', md(at)))
same("TA health without the blog", tiles["Health score"], "72")
has("TA and the pattern is named", " ".join(m.value for m in at.markdown),
    "5 crawled pages match /blog/* and aren't in this report.")
at.text_area(key=f"ta-{rec['key']}-view-exclude").input("")
at.button(key=f"FormSubmitter:ta-{rec['key']}-view-form-Apply").click().run(); ok(at, "back")

# Crawls side by side: the same crawl again is refused while it runs
at.text_input(key="ta_target").input("client.com")
at.button(key="FormSubmitter:ta_form-Start crawl").click().run(); ok(at, "second crawl")
second = at.session_state["record_ta"]
at.button(key="FormSubmitter:ta_form-Start crawl").click().run(); ok(at, "same again")
has("TA the same crawl isn't started twice", " ".join(e.value for e in at.error),
    "A With resources crawl of client.com is already running.")
listed = [d for d in at.dataframe if d.key == "ta-crawls"][0].value
same("TA two crawls in the list, one running", list(zip(listed["Site"], listed["Status"])),
     [("client.com", "Crawling"), ("client.com", "Finished")])
for i in range(4):
    at.run(); ok(at, f"second poll {i}")
    if at.session_state["record_ta"]["status"] == "finished":
        break
same("TA second crawl finished", (at.session_state["record_ta"]["key"], at.session_state["record_ta"]["status"]),
     (second["key"], "finished"))
same("TA compare: the sample data is the same both times, so nothing is new or fixed",
     re.findall(r'tile-label">(New issues|Fixed)</div><div class="tile-value"[^>]*>([^<]+)', md(at)),
     [("New issues", "0"), ("Fixed", "0")])
# library
at.switch_page("views/saved.py"); at.run(); ok(at, "saved")
same("Sandbox reports aren't saved", [d.value.shape for d in at.dataframe if d.key == "saved-table"], [])
print("Site audit and technical audit: OK")
