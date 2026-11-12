"""PDF reports of the research screens: SERP checker, Schema checker, Keyword explorer (and the other keyword views:
keyword gap, domain overview, ranking keywords, backlink summary) and Competitors, and their buttons.

The right answers are worked out by hand from the sample data (tests/fixtures.py, tests/fixtures2.py,
tests/fixtures_schema.py). No credit is used: the screens run in Sandbox against the simulated DataForSEO, and one
PDF is printed by Edge to check a real file comes out.
"""
import html as htmllib
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
os.environ.setdefault("INTRYCKS_DATA_DIR", tempfile.mkdtemp(prefix="intrycks-test-"))
import harness
import fixtures as F
import fixtures2 as F2
import fixtures_schema as FS
sys.path.insert(0, str(ROOT))
import pdf_competitors
import pdf_keywords
import pdf_schema
import pdf_serp
import rank_tracker as rt
import schema_check as sc
import ui
from checks import same, has, identifies_only
from streamlit.testing.v1 import AppTest

APP = str(ROOT / "app.py")
HTTPS = "https:" + "/" * 2
DAY = "2026-11-01T10:00:00"


def ok(at, tag):
    errors = [e.value for e in at.exception]
    assert not errors, (tag, errors)


def body(page):
    """The report's own part: no styles, no inline pictures."""
    page = re.sub(r"<style>.*?</style>", "", page, flags=re.S)
    return page.split("<body>", 1)[1]


def words(page):
    """The report's text as a reader sees it."""
    return htmllib.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<svg.*?</svg>", "", body(page), flags=re.S)))


def tiles(page):
    return re.findall(r'r-tile-label">([^<]+)</div><div class="r-tile-value">([^<]+)</div>'
                      r'(?:<div class="r-tile-sub[^"]*">([^<]+)</div>)?', page)


def client_ready(page, label):
    """Nothing about what a search cost, the balance or credit, no em dashes, no hints for the dashboard user."""
    text = words(page).lower()
    same(f"{label}: no costs, balance, credit or screen hints",
         [w for w in ("credit", "balance", "spent", "charged", "cost $", "sandbox", "tick ", "saved copy",
                      "search again", "press ") if w in text], [])
    same(f"{label}: no em dashes", chr(0x2014) in body(page), False)


def first_rows(page, n):
    """The first n rows of the page's first table, cell text only."""
    table = body(page).split('<table class="r-table">', 1)[1].split("</table>", 1)[0]
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", table.split("<tbody>", 1)[1], flags=re.S)[:n]
    return [[htmllib.unescape(re.sub(r"<[^>]+>", " ", c)).split() for c in re.findall(r"<td[^>]*>(.*?)</td>", r,
                                                                                         flags=re.S)] for r in rows]


# A client on the Projects side, so reports about client.com are "Prepared for" it
rt.save_projects({"p1": {"id": "p1", "name": "Client Dental", "domain": "client.com"}})

# ---- SERP checker (tests/fixtures.py SERP: "emergency dentist", United States, desktop)
serp_record = {"key": "serp-test", "module": "serp", "mode": "sandbox", "created": DAY,
               "label": "emergency dentist in United States (desktop)",
               "payload": [{"keyword": "emergency dentist", "device": "desktop", "location_code": 2840, "depth": 10}],
               "result": F.SERP["tasks"][0]["result"], "extra": {"highlight": "client.com"}}
doc = pdf_serp.build(serp_record)
page = doc.html()
same("SERP: the search, its market and device, for the client", re.findall(r'class="r-title">([^<]+)<', page)
     + [("Google, United States, Desktop" in page, "Prepared for <b>Client Dental</b>" in page)],
     ["&quot;emergency dentist&quot;", (True, True)])
# 3 organic results; 123,000,000 results; 5 features besides organic (local pack, featured snippet, People also ask,
# related searches, AI overview); healthinfo.org's featured snippet is position 1, so www.client.com is #2
same("SERP: the numbers, as on screen", tiles(page), [
    ("Organic results checked", "3", ""), ("Google&#x27;s result count", "123M", ""),
    ("Search features", "5", "besides the organic results"), ("Best spot for client.com", "#2", "as Google counts it")])
same("SERP: the features named", re.findall(r'<span class="tag saved">([^<]+)</span>', page.split("On this results", 1)[1]
                                             .split("</div>", 1)[0]),
     ["Local pack", "Featured snippet", "People also ask", "Related searches", "AI overview"])
same("SERP: the result cards, the snippet first and labelled, then the organic results from 2",
     re.findall(r'serp-rank">(\d+)</div><div><div class="serp-crumb">(<span class="tag saved">Featured snippet</span> )?'
                r'([^<]+)', page),
     [("1", '<span class="tag saved">Featured snippet</span> ', "healthinfo.org"), ("2", "", "client.com &gt; emergency"),
      ("3", "", "other.com"), ("4", "", "other.com")])
same("SERP: the client's result highlighted, once", page.count('class="serp-result mine"'), 1)
same("SERP: a javascript: address is never a link", 'href="javascript' in page, False)
has("SERP: titles shown as text", page, "Emergency Dentist &lt;24/7&gt;")
same("SERP: the local pack, with its rating and reviews", first_rows(page, 1),
     [[["Smile", "Co"], ["4.8"], ["210"], ["smileco.com"]]])
has("SERP: People also ask", words(page), "Is a toothache an emergency?")
same("SERP: related searches", all(q in words(page) for q in ("dentist open now", "24 hour dentist")), True)
domains = body(page).split("Domains with more than one result", 1)[1].split("</table>", 1)[0]
same("SERP: other.com has two results", re.findall(r"<td[^>]*>([^<]+)</td>", domains), ["other.com", "2"])
table = body(page).split("The results as a table", 1)[1]
same("SERP: every listing in the table, the client's row marked", (table.count("<tr") - 1, table.count('class="mine"')),
     (4, 1))
has("SERP: the javascript: address as plain text", table, "javascript:alert(1)")
same("SERP: file name", pdf_serp.file_name(serp_record), "serp-check-emergency-dentist-2026-11-01.pdf")
client_ready(page, "SERP")
serp_doc = doc
print("SERP PDF: OK")

# ---- Schema checker (tests/fixtures_schema.py: 7 items, 7 errors, 6 warnings, worked out there by hand)
schema_record = sc.check_code(FS.PAGE, url=FS.SITE + "schema-sample")
page = pdf_schema.build(schema_record).html()
same("Schema: the page checked, for the client", (re.findall(r'class="r-title">([^<]+)<', page),
                                                  "Prepared for" in page),
     ([FS.SITE + "schema-sample"], False))
same("Schema: items, types, errors and warnings", [(t[0], t[1]) for t in tiles(page)],
     [("Items", "7"), ("Types", "7"), ("Errors", "7"), ("Warnings", "6")])
detected = re.findall(r'class="ps-row"><b>([^<]+)</b><span>(.*?)</span></div>', page)
same("Schema: Detected, A to Z, each type's errors, warnings and items",
     [(name, re.findall(r'sv-count[^"]*">([^<]+)<', counts)) for name, counts in detected], [
         ("BreadcrumbList", ["0 errors", "0 warnings", "1 item"]), ("Dentist", ["3 errors", "3 warnings", "1 item"]),
         ("LocalBuisness", ["1 error", "0 warnings", "1 item"]), ("Person", ["0 errors", "1 warning", "1 item"]),
         ("Product", ["1 error", "2 warnings", "1 item"]), ("Thing (another vocabulary)", ["0 errors", "0 warnings", "1 item"]),
         ("WebSite", ["0 errors", "0 warnings", "1 item"])])
problems = page.split('class="sv-problems"', 1)[1].split("</div></div>", 1)[0]
same("Schema: what couldn't be read, up front", ("JSON-LD block on line 38" in problems, "Microdata on line 59" in problems),
     (True, True))
trees = re.findall(r'<table class="sv-tree">(.*?)</table>', page)
same("Schema: a property tree per item", len(trees), 7)
dentist = [t for t in trees if ">Dentist<" in t][0]
same("Schema: the Dentist's errors and warnings on the rows they belong to",
     re.findall(r'<tr class="sv-(error|warning)"><td class="sv-k"[^>]*>([^<]+)', dentist),
     [("error", "phone"), ("error", "postalcode"), ("warning", "foundingDate"), ("warning", "dayOfWeek"),
      ("error", "author"), ("warning", "serviceArea")])
same("Schema: each item's own code under it; the @graph block (lines 30 to 37) printed once for its 3 items",
     (page.count("<i>6</i>"), page.count("<i>29</i>"), page.count("<i>30</i>"), page.count("<i>37</i>")), (1, 1, 1, 1))
issues = body(page).split("All errors and warnings (13)", 1)[1].split("</table>", 1)[0]
same("Schema: all 13 errors and warnings, errors first", re.findall(r'class="r-pill"[^>]*>(Error|Warning)<', issues),
     ["Error"] * 7 + ["Warning"] * 6)
has("Schema: how the check works", words(page), "Checked against schema.org 30.1")
identifies_only("Schema PDF wording", re.sub(r'<div class="ps-code">.*?</div>', "", words(page), flags=re.S))
client_ready(page, "Schema")
# A long item is cut short on paper: the Dentist has 29 property rows (tests/fixtures_schema.py, lines 6 to 29)
pdf_schema.TREE_ROWS = 3
cut = pdf_schema.item_tree([it for it in schema_record["items"] if it["types"] == ["Dentist"]][0])
pdf_schema.TREE_ROWS = 300
same("Schema: a long tree is cut short, saying how many rows and issues are left out",
     (re.findall(r'<td class="sv-k"[^>]*>([^<]+)', cut), re.findall(r'r-note">([^<]+)<', cut)),
     (["@type", "name", "telephone"], ["The first 3 of 29 property rows are shown; 6 more issues in the rows left out "
                                       "are in the list of every error and warning."]))
same("Schema: file name", pdf_schema.file_name(schema_record)[:-15], "schema-check-clientdental-com-schema-sample")
print("Schema PDF: OK")

# ---- Keyword explorer (tests/fixtures2.py: 8 keywords for "teeth whitening", 2,400 in the database)
NO_FILTERS = {"intents": [], "secondary": False, "questions": False, "vol_min": None, "vol_max": None, "kd_min": None,
              "kd_max": None, "cpc_min": None, "cpc_max": None, "words_min": None, "words_max": None,
              "competition": [], "trend": "Any", "rd_max": None, "include": [], "include_mode": "Any word",
              "exclude": [], "serp": [], "serp_mode": "Has any", "hide_lang": False}
kw_record = {"key": "kw-test", "module": "keywords", "mode": "sandbox", "created": DAY,
             "label": "Matching terms: teeth whitening (United States)",
             "result": [{"seed_keyword": "teeth whitening", "seed_keyword_data": F2.SEED, "total_count": 2400,
                         "items": F2.ITEMS}],
             "extra": {"spec": NO_FILTERS, "settings": {"report": "Matching terms", "seeds": ["teeth whitening"],
                                                        "sort": "Highest volume", "country": "United States",
                                                        "language": "English"}}}
page = pdf_keywords.build(kw_record, spec=NO_FILTERS).html()
same("Keywords: the seed, the report and the market", (re.findall(r'class="r-title">([^<]+)<', page),
                                                         "Matching terms, Google, United States, English" in page),
     (["&quot;teeth whitening&quot;"], True))
has("Keywords: the seed strip as on screen", page, "<strong>40,500</strong>")
has("Keywords: the seed strip's database", page, "Database: United States, English")
# Volume 40,500 + 9,900 + 2,900 + 1,300 + 6,600 + 880 + 500 + 12,100 = 74,680; KD (55 + 30 + 18 + 12 + 22 + 15 + 20
# + 40) / 8 = 26.5, shown 26 (rounded half to even, as on screen), Easy
same("Keywords: the numbers line", tiles(page), [
    ("Keywords", "8", "of 8 loaded"), ("Total volume", "74.7K", "searches a month"), ("Average KD", "26", "Easy"),
    ("In the database", "2.4K", "keywords for this search")])
rows = first_rows(page, 8)
same("Keywords: highest volume first", [" ".join(r[0][:3]) for r in rows][:4],
     ["teeth whitening SERP:", "crest whitening strips", "teeth whitening near", "teeth whitening cost"])
same("Keywords: teeth whitening: intent C then T, volume, KD, CPC, competition, words, YoY, top RDs",
     [rows[0][i] for i in (1, 2, 3, 4, 5, 6, 7, 9)],
     [["C", "T"], ["40,500"], ["55"], ["$3.50"], ["High"], ["2"], ["+12%"], ["80"]])
has("Keywords: KD 55 on the Difficult tint", page, f'background:{ui.KD_TINT["Difficult"]}">55</span>')
has("Keywords: the SERP features under the keyword", page, "SERP: People also ask, Local pack")
same("Keywords: the trend drawn in each row", body(page).count('aria-label="Search volume over the last 12 months"'),
     8 + 1)
same("Keywords: the difficulty and intent charts", ("How hard these keywords are" in page, "Main search intent" in page),
     (True, True))
client_ready(page, "Keywords")
# Narrowed as on screen: main intent Informational leaves how to whiten teeth at home and does teeth whitening hurt
page = pdf_keywords.build(kw_record, spec={**NO_FILTERS, "intents": ["Informational"]}).html()
same("Keywords filtered: Informational only", ([t[1:] for t in tiles(page)][0], [" ".join(r[0][:4]) for r in
                                                                                  first_rows(page, 5)]),
     (("2", "of 8 loaded"), ["how to whiten teeth", "does teeth whitening hurt"]))
has("Keywords filtered: says how", words(page), "Filtered by Intent: Informational.")
# Keyword groups: with no seed words set aside, "whitening" is in 6 keywords (all but the home and the Spanish one)
grouped = {**kw_record, "extra": {**kw_record["extra"], "settings": {**kw_record["extra"]["settings"], "seeds": []}}}
page = pdf_keywords.build(grouped, spec=NO_FILTERS, groups=["whitening 6"]).html()
same("Keywords by group: the 6 with whitening, highest volume first", [" ".join(r[0][:2]) for r in first_rows(page, 8)],
     ["teeth whitening", "crest whitening", "teeth whitening", "teeth whitening", "does teeth", "teeth whitening"])
has("Keywords by group: says which", words(page), "Keyword groups: whitening 6.")
same("Keywords: file name", pdf_keywords.file_name(kw_record), "keyword-research-teeth-whitening-2026-11-01.pdf")
print("Keyword research PDF: OK")

# ---- Keyword gap (tests/fixtures.py GAP: one organic keyword, one Google ad left out)
gap_record = {"key": "gap-test", "module": "gap", "mode": "sandbox", "created": DAY, "payload": [{"item_types": ["organic"]}],
              "result": F.GAP["tasks"][0]["result"],
              "extra": {"competitor": "rival.com", "client": "client.com", "country": "United States",
                        "language": "English"}}
page = pdf_keywords.build(gap_record).html()
same("Gap: the two sites, for the client", (re.findall(r'class="r-title">([^<]+)<', page),
                                            "Prepared for <b>Client Dental</b>" in page),
     (["rival.com vs client.com"], True))
# 400 in total; the listed one: 1,300 searches, rival.com at 4 with 88.2 visits (88), KD 25 (Easy)
same("Gap: the numbers", tiles(page), [
    ("Gap keywords", "400", "1 listed here"), ("Search volume", "1.3K", "a month, across the listed keywords"),
    ("Their visits", "88", "a month to rival.com"), ("Average KD", "25", "Easy")])
same("Gap: the keyword, their page under it, their position and visits", [first_rows(page, 1)[0][i] for i in (0, 2, 3)],
     [["dentist", "open", "saturday", HTTPS + "rival.com/sat"], ["4"], ["88"]])
has("Gap: the ad left out", words(page), "Left out: 1 keyword where rival.com only had a Google ad.")
client_ready(page, "Gap")

# ---- Domain overview, ranking keywords, backlinks (tests/fixtures.py OVERVIEW, RANKED, BACKLINKS for client.com)
page = pdf_keywords.build({"key": "ov", "module": "overview", "created": DAY, "result": F.OVERVIEW["tasks"][0]["result"],
                           "payload": [{"target": "client.com", "location_code": 2840, "language_code": "en"}]}).html()
# 1,234.5 visits; 189 keywords, 5 + 12 in the top 3 and 40 more in the top 10; $5,678.9 of Google Ads clicks
same("Overview: the numbers", tiles(page), [
    ("Est. monthly organic traffic", "1.2K", "visits a month"), ("Ranking keywords", "189", "57 in the top 10"),
    ("Keywords in top 10", "57", "17 in the top 3"), ("Traffic value per month", "$5,679", "as Google Ads clicks")])
has("Overview: keyword movement", words(page), "3 new, 7 up, 2 down and 1 lost.")
same("Overview: the market and the client", ("Google, United States, English" in page,
                                             "Prepared for <b>Client Dental</b>" in page), (True, True))
page = pdf_keywords.build({"key": "rk", "module": "ranked", "created": DAY, "result": F.RANKED["tasks"][0]["result"]}).html()
same("Ranking keywords: emergency dentist at 1, 300 visits, its page", [first_rows(page, 1)[0][i] for i in (0, 2, 3, 4)],
     [["emergency", "dentist", HTTPS + "client.com/e"], ["1"], ["300"], ["8,100"]])
same("Ranking keywords: the numbers", [t[:2] for t in tiles(page)],
     [("Ranking keywords", "189"), ("Est. visits", "300"), ("In the top 10", "1")])
page = pdf_keywords.build({"key": "bl", "module": "backlinks", "created": DAY,
                           "result": F.BACKLINKS["tasks"][0]["result"]}).html()
same("Backlinks: the numbers", tiles(page), [
    ("Domain rank", "34", "out of 100"), ("Referring domains", "210", "190 unique main domains"),
    ("Backlinks", "4.6K", "12 of them broken"), ("Spam score", "4", "0 to 100, higher is spammier")])
client_ready(page, "Backlinks")
print("Keyword gap, overview, ranking keywords and backlinks PDFs: OK")

rt.save_projects({})

# ---- The buttons, on each screen (Sandbox)
def pdf_keys(at):
    return [b.key for b in at.get("download_button") if (b.key or "").startswith("pdf-")]


at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run()
at.switch_page("views/serp.py"); at.run(); ok(at, "serp page")
at.text_input(key="serp_kw").input("emergency dentist"); at.text_input(key="serp_hl").input("client.com")
at.button(key="FormSubmitter:serp_form-Check").click().run(); ok(at, "serp")
same("SERP checker: the PDF button", pdf_keys(at), [f"pdf-serp-{at.session_state['record_serp']['key']}"])

at.switch_page("views/keywords.py"); at.run(); ok(at, "keyword page")
at.text_input(key="kw_query").input("teeth whitening")
at.button(key="FormSubmitter:kw_form-Search").click().run(); ok(at, "keywords")
same("Keyword explorer: the PDF button", pdf_keys(at), [f"pdf-kw-{at.session_state['record_kw']['key']}"])

at.switch_page("views/competitors.py"); at.run(); ok(at, "competitors page")
at.text_input(key="comp_target").input("client.com")
at.button(key="FormSubmitter:comp_form-Find").click().run(); ok(at, "competitors")
at.text_input(key="gap_typed").input("rival.com")
at.button(key="FormSubmitter:gap_form-Compare").click().run(); ok(at, "gap")
comp, gap = at.session_state["record_comp"], at.session_state["record_gap"]
same("Competitors page: a PDF button for the competitors and one for the gap", pdf_keys(at),
     [f"pdf-comp-{comp['key']}", f"pdf-gap-{gap['key']}"])
page = pdf_competitors.build(comp).html()
same("Competitors PDF: the competitors found (tests/fixtures.py COMP)", re.findall(r"<tr><td[^>]*>([a-z0-9.]+)</td>", page),
     ["rival.com", "rival2.com"])
client_ready(page, "Competitors")

at.switch_page("views/schema_checker.py"); at.run(); ok(at, "schema page")
at.text_input(key="schema_url").input(FS.SITE + "schema-sample")
at.button(key="schema_go").click().run(); ok(at, "schema")
key = at.session_state["record_schema"]["key"]
same("Schema checker: the PDF button", pdf_keys(at), [f"pdf-schema-{key}"])
at.switch_page("views/saved.py"); at.run(); ok(at, "library")
at.session_state["saved-table"] = {"selection": {"rows": [0], "columns": [], "cells": []}}
at.run(); ok(at, "saved schema")
same("Saved reports: the PDF button on a saved check", pdf_keys(at), [f"pdf-saved-{key}"])
saved = sc.page_code(at.session_state["record_schema"])
same("Saved reports: the saved check's code is read back for its PDF", (saved or "").count("\n") >= 66, True)
print("PDF buttons: OK")

pdf = serp_doc.pdf()
same("Edge prints it to a real PDF", pdf[:5], b"%PDF-")
print("Research PDFs: OK")
