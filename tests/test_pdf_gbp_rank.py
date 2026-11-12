"""PDF reports of a Business Profile audit, a Rank tracker project and a client on the Projects page, and their buttons.
No credit is used: everything runs on Live against the simulated DataForSEO (tests/harness.py). One PDF is printed by
Edge, to check a real file comes out.

The right answers are worked out by hand from the sample data: tests/fixtures_gbp.py and fixtures_lg.py (the profile),
fixtures_rank.py (two rank checks), fixtures_projects.py and fixtures_audit.py (a client's numbers and crawl).
"""
import html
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
import fixtures_gbp as FG
import fixtures_lg as FL
import fixtures_rank as FRK
sys.path.insert(0, str(ROOT))
import clients as cl
import core
import daily_update as du
import pdf_client
import pdf_gbp
import pdf_rank
import rank_tracker as rt
import ui
from checks import same, has, identifies_only
from streamlit.testing.v1 import AppTest

APP = str(ROOT / "app.py")
HTTPS = "https:" + "/" * 2
CID = FL.CLIENT["cid"]


def ok(at, tag):
    errors = [e.value for e in at.exception]
    assert not errors, (tag, errors)


def body(page):
    """The page without its style sheet, so only what's printed is checked, with &#x27; and the like read as text."""
    return html.unescape(re.sub(r"<style>.*?</style>", "", page, flags=re.S))


def clean(text, label):
    """Nothing about what a search cost, the balance or credit, no screen instructions, and no em dashes."""
    low = text.lower()
    same(f"{label}: no costs, balance, credit or screen instructions",
         [w for w in ("credit", "balance", "spent", "charged", "cost $", "$0.", "tick a row", "opening is free",
                      "press ", "teamwork", "owner") if w in low], [])
    same(f"{label}: no em dashes", chr(8212) in text, False)


def tiles(page):
    """(label, value) of each tile, with any grade label after the value."""
    found = re.findall(r'r-tile-label">([^<]+)</div><div class="r-tile-value"[^>]*>(.*?)</div>', page)
    return [(label, re.sub(r"<[^>]+>", "", value).replace("  ", " ").strip()) for label, value in found]


def tile_subs(page):
    return dict(re.findall(r'r-tile-label">([^<]+)</div><div class="r-tile-value"[^>]*>.*?</div>'
                           r'<div class="r-tile-sub[^"]*">([^<]+)</div>', page))


def sections(page):
    return re.findall(r'class="r-h2">([^<]+)<', page)


def pdf_keys(at):
    return [b.key for b in at.get("download_button") if b.key.startswith("pdf-")]


# ---- Business Profile audit (run on Live as in test_gbp.py)
maps_items = FL.point_result(44.9483, -93.348, "Dentist")["tasks"][0]["result"][0]["items"]
position = next(i["rank_group"] for i in maps_items if i["cid"] == CID)

at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run(); at.segmented_control(key="mode").set_value("Live").run()
at.switch_page("views/gbp_audit.py"); at.run(); ok(at, "gbp page")
link = (HTTPS + "www.google.com/maps/place/Client+Dental/@44.95,-93.35,17z/data=!4m6!3m5!1s0x52b3aa:0x"
        + format(int(CID), "x") + "!8m2!3d44.9483!4d-93.348")
at.text_input(key="gbp_link_url").input(link)
at.button(key="FormSubmitter:gbp_link-Read link").click().run()
at.button(key="gbp_use_link").click().run(); ok(at, "use link")
at.session_state["balance"] = 1.0
at.button(key="gbp_go").click().run(); ok(at, "start audit")
at.run(); ok(at, "collect")
record = at.session_state["record_gbp"]
same("audit finished", record["status"], "finished")
same("the PDF button is on the audit", pdf_keys(at), [f"pdf-gbp-{record['key']}"])

page = body(pdf_gbp.build(record).html())
# Findings (test_rules.py): 2 High, 3 Medium, 3 Low: 100 - 16 - 9 - 3 = 72, a C (70 to 79)
same("the score and the profile's numbers, as on screen", tiles(page)[:8], [
    ("Profile score", "72 C"), ("Rating", "4.8"), ("Photos", "6"), ("Map position", f"#{position}"),
    ("Critical", "0"), ("High", "2"), ("Medium", "3"), ("Low", "3")])
has("points deducted: 2 x 8 + 3 x 3 + 3 x 1", tile_subs(page)["Profile score"], "28 points deducted")
same("every tab, one after another, in the screen's order", sections(page), [
    "Findings (8)", "What's working (18)", "Competitors (5)", "Reviews", "Name, address, phone", "Posts",
    "Profile details", "Needs confirmation"])
same("prepared for the business", re.search(r"Prepared for <b>([^<]+)</b>", page).group(1), "Client Dental")
has("the most severe finding first, with its What and Impact", page.split("Finding details", 1)[1],
    "1 and 2 star reviews without a reply")
same("a card per finding", page.split("Finding details", 1)[1].count("<b>What:</b>"), 8)
identifies_only("the findings", page.split("Findings (8)", 1)[1].split("What's working", 1)[0])
# Reviews: 3 of the 10 have a reply (fixtures_gbp.REVIEW_PLAN); 6 are from the last 90 days; 9 have text, 2 name the
# city and 3 the service
review_tiles = dict(tiles(page))
same("review numbers", [review_tiles[k] for k in ("Reply rate", "Newest review", "Reviews in the last 90 days",
                                                  "Name the city", "Name the service")],
     ["30%", "3 days ago", "6 of 10", "2 of 9", "3 of 9"])
same("all 10 reviews listed, each linked", page.split("The newest 10 reviews", 1)[1].count("client-dental-review-"), 10)
competitors = page.split("Competitors (5)", 1)[1].split("The top", 1)[0]
same("the business is the highlighted row, at its map position", re.findall(
    r'<tr class="mine"><td class="num">(\d+)</td><td class="">([^<]+)<', competitors), [(str(position), "Client Dental")])
nap = page.split("Name, address, phone", 1)[1].split('class="r-h2">Posts', 1)[0]
has("NAP: Yellow Pages shows another phone number, in red", nap,
    f'<span style="color:{ui.BAD};font-weight:600">Differs</span>')
has("NAP: every page read, linked in full", nap, f'href="{FG.YELP}"')
same("NAP: a row per page", nap.count("<tr") - 1, 8)
has("posts", page, "Free whitening with every new patient exam this month.")
clean(page, "Business Profile PDF")
print("Business Profile audit PDF: OK")

# ---- Rank tracker: two Live checks, as in test_rank.py
at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run(); at.segmented_control(key="mode").set_value("Live").run()
at.switch_page("views/rank_tracker.py"); at.run(); ok(at, "rank page")
at.text_input(key="rank_new_name").input("Client Dental")
at.text_input(key="rank_new_domain").input("www.clientdental.com")
at.text_area(key="rank_new_keywords").input("\n".join(FRK.PLAN))
at.button(key="rank_create").click().run(); ok(at, "create project")
pid = list(rt.load_projects())[0]
at.session_state["balance"] = 1.0
at.button(key="rank_go").click().run(); ok(at, "check 1")
at.checkbox(key="rank_again").check().run()
at.button(key="rank_go").click().run(); ok(at, "check 2")
checks = rt.checks_for(pid) or rt.saved_checks(pid)
same("two checks", len(pdf_rank.finished(checks)), 2)
same("the PDF button is on the rankings", pdf_keys(at), [f"pdf-rank-{checks[-1]['key']}"])

project = rt.load_projects()[pid]
page = body(pdf_rank.build(project, checks).html())
same("every tab, one after another", sections(page),
     ["Rankings", "Keywords (5)", "History (2)", "Movers", "Competing domains"])
same("prepared for the client (the project's name)", re.search(r"Prepared for <b>([^<]+)</b>", page).group(1),
     "Client Dental")
# Check 2 positions: 3, 9, 18, not found (21), 1: 52 / 5 = 10.4, against check 1's 47 / 5 = 9.4: worse by 1.0
same("the latest numbers", tiles(page)[:4], [("Average position", "10.4"), ("In the top 3", "2 of 5"),
                                             ("In the top 10", "3 of 5"), ("In the top 20", "4 of 5")])
subs = tile_subs(page)
day1 = pdf_rank.check_day(checks[0])
same("changes since the check before, a higher average in red",
     [subs["Average position"], subs["In the top 3"], subs["In the top 10"]],
     [f"+1.0 since {day1}", f"+1 since {day1}", f"no change since {day1}"])
has("the average's change is marked as worse", page, f'r-tile-sub bad">+1.0 since {day1}')
has("what moved: 3 up, 0 down, 1 new, 1 lost", page, ">3 up</span>")
has("lost", page, ">1 lost</span>")
same("position groups now: 3 and 1 in #1-3, 9 in #4-10, 18 in #11-20, one not found", tiles(page)[4:8],
     [("Position #1-3", "2"), ("Position #4-10", "1"), ("Position #11-20", "1"), ("Not in the top 20", "1")])
rows = re.findall(r"<tr><td class=\"\">([a-z ]+)</td><td class=\"\">(\d*)</td><td class=\"\">(?:<span[^>]*>)?([^<]+)",
                  page.split("Keywords (5)", 1)[1].split("History", 1)[0])
same("each keyword's position and change", rows, [
    ("dentist st louis park", "3", "Up 2"), ("emergency dentist", "9", "Up 3"), ("teeth whitening", "18", "New"),
    ("dental implants", "", "Lost"), ("invisalign", "1", "Up 1")])
has("the ranking page in full", page, f'href="{HTTPS}www.clientdental.com/invisalign/"')
history = page.split("History (2)", 1)[1].split("Movers", 1)[0]
# Both checks ran the same day, so there's no chart of position groups by day (it needs two days)
same("history charts drawn: average position, and the top 3 and top 10", history.count("<svg"), 2)
same("history table, newest first: averages 10.4 and 9.4, where found 7.8 and 6.5", re.findall(
    r'<td class="num">(\d+\.\d)</td><td class="num">(\d+\.\d)</td></tr>', history), [("10.4", "7.8"), ("9.4", "6.5")])
movers = page.split('class="r-h2">Movers', 1)[1].split("Competing domains", 1)[0]
same("biggest gains", re.findall(r'<tr><td class="">([a-z ]+)</td><td class="num">(\d+)</td><td class="num">(\d+)',
                                 movers), [("emergency dentist", "9", "3"), ("dentist st louis park", "3", "2"),
                                           ("invisalign", "1", "1")])
has("new and lost", movers, "<b>Dropped out of the top 20:</b> dental implants")
# rival1.com is at position 1 or 2 for every keyword in check 2 (fixtures_rank.py)
has("the most common competing domain", page.split("Competing domains", 1)[1], "rival1.com")
clean(page, "Rank tracker PDF")
rt.delete_project(pid)  # the Projects part below adds the same client again
print("Rank tracker PDF: OK")

# ---- A client on the Projects page, after the daily update (as in test_projects.py)
at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run(); at.segmented_control(key="mode").set_value("Live").run(); ok(at, "projects")
at.text_input(key="pj_new_name").input("Client Dental")
at.text_input(key="pj_new_domain").input("clientdental.com")
at.text_input(key="pj_new_competitors").input("brightsmiles.com, parkdental.com")
at.text_area(key="pj_new_keywords").input("\n".join(FRK.PLAN))
at.button(key="pj_new_create").click().run(); ok(at, "add client")
pid = at.session_state["pj_open"]
entry = du.run(sleep=lambda s: None, poll_every=0, wait_minutes=5)
same("the daily update checked, refreshed and crawled", len(entry["done"]), 3)
at.run(); ok(at, "client page")
same("the client PDF button is on the client's page", [k for k in pdf_keys(at) if k == f"pdf-pj-{pid}"],
     [f"pdf-pj-{pid}"])

client = cl.load()[pid]
checks = rt.saved_checks(pid)
doc = pdf_client.build(client, checks, core.list_saved(), cl.load_history()[pid], 30)
page = body(doc.html())
same("prepared for the client, titled with its domain", (re.search(r"Prepared for <b>([^<]+)</b>", page).group(1),
                                                          re.search(r'class="r-title">([^<]+)<', page).group(1)),
     ("Client Dental", "clientdental.com"))
# The card (test_projects.py): health 73 (22 of 30 pages clean), rank 31, 132 referring domains, traffic 1.2K,
# 189 keywords, 5 tracked
bigs = re.findall(r'pj-big[^"]*">(?:<span class="pj-badge"[^>]*>)?([^<]+)', page)
same("the card's six numbers", bigs, ["73", "31", "132", "1.2K", "189", "5"])
# The simulated Google answers every check after the second with check 2's positions (fixtures_rank.py), and the
# rank tracker part above already ran two: 3, 9, 18, not found, 1
same("tracked keywords in groups (invisalign 1, dentist 3; emergency 9; whitening 18)",
     re.findall(r"<div><span>(#[^<]+)</span><b>(\d+)", page), [("#1-3", "2"), ("#4-10", "1"), ("#11-20", "1"),
                                                               ("#21+", "0")])
same("the parts, in order (no site audit yet, one refresh so no trend lines)", sections(page), [
    "At a glance", "Tracked rankings", "Keywords (5)", "History (1)", "Competing domains", "Technical audit",
    "Competitors"])
# One check: 3, 9, 18, not found (21), 1: 52 / 5 = 10.4
same("the rankings", tiles(page)[:4], [("Average position", "10.4"), ("In the top 3", "2 of 5"),
                                       ("In the top 10", "3 of 5"), ("In the top 20", "4 of 5")])
technical = dict(tiles(page.split('class="r-h2">Technical audit', 1)[1]))
same("the crawl's summary: health 73 is a C (70 to 79); 30 pages, 1 redirect, 1 broken, 1 blocked",
     [technical[k] for k in ("Health score", "Pages crawled", "Redirects", "Broken", "Blocked")],
     ["73 C", "30", "1", "1", "1"])
has("its Critical and High findings", page, "Critical and High findings")
rivals = page.split('class="r-h2">Competitors', 1)[1]
same("the client's row is marked, next to its competitors", re.findall(
    r'<tr(?: class="mine")?><td class="">([a-z.]+)</td><td class="num">(\d+)</td>', rivals),
     [("clientdental.com", "31"), ("brightsmiles.com", "44"), ("parkdental.com", "27")])
same("only the client's row is marked", rivals.count('class="mine"'), 1)
clean(page, "client PDF")

pdf = doc.pdf()
same("Edge prints it to a real PDF", (pdf[:5], len(pdf) > 20000), (b"%PDF-", True))
print("Client PDF: OK")
