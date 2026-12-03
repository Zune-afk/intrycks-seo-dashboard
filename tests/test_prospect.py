"""Prospecting, step 1: finding businesses with their own website, from a Google Maps search or a CSV of domains.
The Maps answer is tests/fixtures_prospect.py, whose docstring lists each listing and whether it's kept; the right
answers below are worked out from it by hand. Nothing reaches DataForSEO.
"""
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
os.environ.setdefault("INTRYCKS_DATA_DIR", tempfile.mkdtemp(prefix="intrycks-test-"))
import harness
import fixtures_prospect as FPR
sys.path.insert(0, str(ROOT))
import core
import prospect as pr
from checks import same, has
from streamlit.testing.v1 import AppTest

APP = str(ROOT / "app.py")


def ok(at, tag):
    errors = [e.value for e in at.exception]
    assert not errors, (tag, errors)


# ---- The rules
same("directories and social sites, subdomains too; a business's own site isn't one",
     [pr.is_directory(d) for d in ("yelp.com", "m.facebook.com", "business.yelp.com", "brightsmile.com", "yelpdental.com")],
     [True, True, True, False, False])
m = {"loc_code": 2840, "lang_code": "en"}
same("the search: category and place, the country's code, how many", pr.search_payload(" dentist ", "Austin,  Texas", m, 50),
     [{"keyword": "dentist Austin, Texas", "location_code": 2840, "language_code": "en", "depth": 50}])
rows, skipped = pr.businesses({"result": [{"items": FPR.ITEMS}]})
same("kept: the 3 businesses with their own website, in Google's order",
     [(r["Name"], r["Domain"], r["Phone"], r["Branches"]) for r in rows],
     [("Bright Smile Dental", "brightsmile.com", "+1 512-555-0101", 2),
      ("Austin Family Dentistry", "austinfamilydentistry.com", "+1 512-555-0102", 1),
      ("Oak Hill Dental", "oakhilldental.com", "", 1)])
same("left out: Yelp and Facebook, one with no website, a second branch (the ad isn't a listing)", skipped,
     {"directory": 2, "no website": 1, "duplicate": 1, "not a domain": 0})
same("said plainly", pr.skipped_text(skipped),
     "Left out: 2 directory or social listings (Yelp, Facebook and the like); 1 with no website; 1 more branches of a "
     "business already listed.")

# ---- A CSV of domains
csv_rows, csv_skipped = pr.read_csv(("Business,Website,Phone\r\nAcme,https:" + "/" * 2 + "www.acme.com/about,555-1\r\n"
                                     "Bad,not a domain,\r\nYelp page,yelp.com/biz/acme,\r\nAcme again,acme.com,\r\n"
                                     "Beta,beta.io,555-2\r\n\r\n").encode("utf-8-sig"))
same("the Website column, with names and phones", [(r["Name"], r["Domain"], r["Phone"]) for r in csv_rows],
     [("Acme", "acme.com", "555-1"), ("Beta", "beta.io", "555-2")])
same("and what was left out", csv_skipped, {"directory": 1, "no website": 0, "duplicate": 1, "not a domain": 1})
plain, _ = pr.read_csv(b"acme.com\nbeta.io\n")
same("no heading: one domain per line", [r["Domain"] for r in plain], ["acme.com", "beta.io"])
print("Prospecting rules: OK")

# ---- On the page, Sandbox first (free sample data)
at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run()
at.switch_page("views/prospecting.py")
at.run(); ok(at, "page")
has("Sandbox says it's free", " ".join(m.value for m in at.markdown), "Sandbox: free made-up businesses")
at.button(key="pr_go").click().run(); ok(at, "no category")
has("a category is needed", " ".join(e.value for e in at.error), "Type the kind of business first")
at.text_input(key="pr_category").input("dentist")
at.text_input(key="pr_place").input("Austin, Texas")
at.button(key="pr_go").click().run(); ok(at, "sandbox search")
same("the Sandbox search went to the free sample host, nothing saved",
     (harness.CALLS[-1][0].startswith("https:" + "/" * 2 + core.SANDBOX_HOST), len(core.list_saved())), (True, 0))
same("the table", list(at.dataframe[0].value["Domain"]), ["brightsmile.com", "austinfamilydentistry.com", "oakhilldental.com"])

# ---- Live: the cost is shown first, the search is saved, and reused for 30 days
at.session_state["mode"] = core.LIVE
at.run(); ok(at, "live")
has("the cost before searching", " ".join(m.value for m in at.markdown), "Live: one Google Maps search, $0.002")
sent = len(FPR.CALLS)
at.button(key="pr_go").click().run(); ok(at, "live search")
saved = [r for r in core.list_saved() if r.get("module") == pr.MODULE]
same("one paid search, saved with what was asked", (len(FPR.CALLS) - sent, len(saved), saved[0]["extra"]["place"]),
     (1, 1, "Austin, Texas"))
has("the summary", " ".join(m.value for m in at.markdown), "3 businesses with their own website.")
at.button(key="pr_go").click().run(); ok(at, "again")
same("the same search again is free: the saved copy", len(FPR.CALLS) - sent, 1)
record = saved[0]
record["created"] = (datetime.now() - timedelta(days=31)).isoformat(timespec="seconds")
core.save_record(record)
at.button(key="pr_go").click().run(); ok(at, "after 30 days")
same("after 30 days it's asked for again", len(FPR.CALLS) - sent, 2)

# ---- A CSV, free
at.segmented_control(key="pr_source").set_value("Upload a CSV").run(); ok(at, "csv mode")
has("free", " ".join(m.value for m in at.markdown), "Free: the file is read on your computer.")
print("Prospecting on the page: OK")
