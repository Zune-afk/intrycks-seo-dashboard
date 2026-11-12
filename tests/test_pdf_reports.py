"""PDF reports: the shared engine (tables, the still map), the Site audit and Local rank grid PDFs and their buttons.
No credit is used: the audit and the scan run in Sandbox against the simulated DataForSEO, and map tiles come from a
stand-in, so nothing is fetched from the internet. One PDF is printed by Edge, to check a real file comes out.

The right answers are worked out by hand from the sample data (tests/fixtures_audit.py, tests/fixtures_lg.py).
"""
import io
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
import fixtures_audit as FA
import fixtures_lg as FL
sys.path.insert(0, str(ROOT))
import pandas as pd
import pdf_local_grid
import pdf_report as pr
import pdf_site_audit
from checks import same, near, has
from streamlit.testing.v1 import AppTest

APP = str(ROOT / "app.py")
HTTPS = "https:" + "/" * 2


def ok(at, tag):
    errors = [e.value for e in at.exception]
    assert not errors, (tag, errors)


def no_money(text, label):
    """Nothing about what a search cost, the balance or credit."""
    low = text.lower()
    same(f"{label}: no costs, balance or credit", [w for w in ("credit", "balance", "spent", "charged", "cost $")
                                                   if w in low], [])


# ---- The engine
same("whole numbers with separators, money, shares and scores",
     [pr.fmt_cell(1234, "int"), pr.fmt_cell(12.5, "money"), pr.fmt_cell(42.4, "pct"), pr.fmt_cell(3.25, "dec")],
     ["1,234", "$12.50", "42%", "3.2"])
has("a share as a bar: 42.4% of 60px is 25.4px wide", pr.fmt_cell(42.4, "bar"), 'width:25.4px"></i></span>42%')
has("a score out of 100 has no % sign", pr.fmt_cell(7, "score"), "</span>7</span>")
same("missing values say n/a", "n/a" in pr.fmt_cell(float("nan"), "int"), True)
table = pr.table_html(pd.DataFrame({"Site": ["a.com", "b.com", "c.com"], "Visits": [10, 2000, 3],
                                    "Mine": [False, True, False]}), {"Visits": "int"}, max_rows=2, mine="Mine")
same("the client's own row is marked, and the marking column isn't printed",
     (table.count('class="mine"'), "Mine" in table), (1, False))
has("only the first two rows, and it says so", table, "The first 2 of 3 rows are shown.")
same("rows printed", len(re.findall(r"<tr", table)) - 1, 2)
same("the world map's middle at zoom 0 is pixel 128, 128", pr.world_px(0, 0, 0), (128.0, 128.0))

# A map: two points 2 degrees apart on the equator, in a 680 x 470 map with 50px of room all round. They should sit
# 50px from each side, halfway down; pins are drawn with their tip (15, 40) on the point.
fetched = []


def blank_tile(z, x, y):
    from PIL import Image
    fetched.append((z, x, y))
    out = io.BytesIO()
    Image.new("RGB", (256, 256), (200, 200, 200)).save(out, "PNG")
    return out.getvalue()


block, complete = pr.static_map([(0, -1), (0, 1)], [(0, -1, "A", 15, 40), (0, 1, "B", 15, 40)], width=680, height=470,
                                fetch=blank_tile)
spots = [(float(x), float(y)) for x, y in re.findall(r'class="map-pin" style="left:([\d.]+)px;top:([\d.]+)px', block)]
near("first pin: 50 - 15 across, 235 - 40 down", spots[0][0], 35, 0.2)
near("second pin: 680 - 50 - 15 across", spots[1][0], 615, 0.2)
near("both halfway down: 470 / 2 - 40", spots[0][1], 195, 0.2)
same("every tile loaded", complete, True)
_, complete = pr.static_map([(0, -1), (0, 1)], [], fetch=lambda z, x, y: (_ for _ in ()).throw(OSError("offline")))
same("offline: the map still comes out, marked incomplete", complete, False)
print("PDF engine: OK")

# ---- Site audit PDF (the sample audit, run in Sandbox as in test_audits.py)
months = sorted(FA.HISTORY["tasks"][0]["result"][0]["items"], key=lambda i: (i["year"], i["month"]))
then, now = months[0]["metrics"]["organic"], months[-1]["metrics"]["organic"]
traffic_change = (now["etv"] - then["etv"]) / then["etv"] * 100
at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run(); at.switch_page("views/site_audit.py"); at.run(); ok(at, "site audit page")
at.button(key="sa_preset_Full audit").click().run()
at.text_input(key="sa_domain").input(HTTPS + "www.client.com/")
at.button(key="FormSubmitter:sa_form-Run audit").click().run(); ok(at, "audit")
record = at.session_state["record_sa"]
same("the PDF button is on the audit", [b.key for b in at.get("download_button") if b.key.startswith("pdf-")],
     [f"pdf-sa-{record['key']}"])
doc = pdf_site_audit.build(record)
page = doc.html()
tiles = re.findall(r'r-tile-label">([^<]+)</div><div class="r-tile-value">([^<]+)</div>'
                   r'(?:<div class="r-tile-sub[^"]*">([^<]+)</div>)?', page)
same("the headline numbers, as on screen", tiles[:4], [
    ("Est. monthly organic traffic", "1.2K", f"{traffic_change:+.0f}% since Oct 2025"),
    ("Ranking keywords", "189", "+34% since Oct 2025"),
    ("Keywords in top 10", "57", "17 in the top 3"),     # fixtures.OVERVIEW: 5 at #1 and 12 at #2 to 3 (+ 40 = 57)
    ("Referring domains", "210", "181 without spam")])
same("every tab, in the screen's order", re.findall(r'class="r-h2">([^<]+)<', page),
     ["What stands out", "Traffic", "Keywords", "Pages", "Competitors", "Backlinks", "Technology"])
has("the signals as on screen", page, "The domain registration expires in 39 days")
has("prepared from the audit's own day", page, "Data from ")
same("charts drawn into the page", page.count("<svg") >= 8, True)
no_money(re.sub(r"<style>.*?</style>", "", page, flags=re.S), "site audit")
print("Site audit PDF: OK")

# ---- Local rank grid PDF (the sample scan, run in Sandbox as in test_lg.py)
at = AppTest.from_file(APP, default_timeout=180)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run(); at.switch_page("views/local_grid.py"); at.run()
at.text_input(key="lg_find_name").input("Client Dental"); at.text_input(key="lg_find_area").input("St Louis Park MN")
at.button(key="FormSubmitter:lg_find-Find").click().run()
at.button(key="lg_use").click().run()
at.text_area(key="lg_keywords").input("dentist near me\ndental implants").run()
at.button(key="lg_go").click().run(); ok(at, "scan")
rec = at.session_state["record_lg"]
same("the PDF button is on the scan", [b.key for b in at.get("download_button") if b.key.startswith("pdf-")],
     [f"pdf-lg-{rec['key']}"])
fetched.clear()
doc = pdf_local_grid.build(rec, fetch=blank_tile)
page = doc.html()
for k, keyword in enumerate(rec["extra"]["keywords"]):
    want = dict(FL.expected_kpis(rec, k))
    part = page.split(f"&quot;{keyword}&quot;", 1)[1]
    values = dict(re.findall(r'r-tile-label">(SoLV|ATRP|ARP)[^<]*</div><div class="r-tile-value">([^<]+)<', part)[:3])
    same(f"{keyword}: SoLV, ATRP and ARP as worked out from the sample results",
         [values["SoLV"], values["ATRP"], values["ARP"]], [want["SoLV"], want["ATRP"], want["ARP"]])
same("a section per keyword, the second on a new page",
     re.findall(r'class="r-section( new-page)?"><h2 class="r-h2">([^<]+)<', page),
     [("", "&quot;dentist near me&quot;"), (" new-page", "&quot;dental implants&quot;")])
same("a pin per grid point on each map", page.count('class="map-pin"'), 2 * len(rec["extra"]["points"]))
same("the business's own spot is ringed on each map", page.count('class="map-ring"'), 2)
same("tiles were fetched, at one zoom", len({z for z, _, _ in fetched}), 1)
has("the grid as on screen", page, 'class="lg-grid"')
has("local competitors, with this business marked", page, 'class="mine"')
no_money(re.sub(r"<style>.*?</style>", "", page, flags=re.S), "local grid")

pdf = doc.pdf()
same("Edge prints it to a real PDF", (pdf[:5], len(pdf) > 50000), (b"%PDF-", True))
print("Local rank grid PDF: OK")

# ---- The Technical audit PDF tells the client what a screen note means, not which button to press
import tech_pdf  # noqa: E402
same("notes about the dashboard's own controls, reworded for paper", [
    tech_pdf.client_wording("Structured data not validated", "Turn on Check structured data to include schema markup."),
    tech_pdf.client_wording("Pages left out of the content checks",
                            "3 pages aren't checked: 3 tag archive. Change this under Leave out of this report."),
    tech_pdf.client_wording("Pages left out by your patterns", "2 crawled pages match /tag/ and aren't in this report."),
], [("Structured data not validated", "This crawl didn't check schema markup."),
    ("Pages left out of the content checks", "3 pages aren't checked: 3 tag archive."),
    ("Pages left out of this report", "2 crawled pages match /tag/ and aren't in this report.")])
print("Technical audit PDF wording: OK")
