"""The Schema checker page, start to finish, against the simulated web pages in tests/fixtures_schema.py."""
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
import fixtures_schema as FS
from checks import same, has
from streamlit.testing.v1 import AppTest

APP = str(ROOT / "app.py")


def errs(at): return [e.value for e in at.exception]
def ok(at, tag):
    e = errs(at); assert not e, (tag, e)
def md(at): return " ".join(m.value for m in at.markdown)
def pages_read(): return [c[0] for c in harness.CALLS if c[0].startswith(FS.SITE)]


at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run()
at.switch_page("views/schema_checker.py"); at.run(); ok(at, "page")
same("empty page", any("Check a page's structured data" in m.value for m in at.markdown), True)
has("free, and says so", md(at), "Free: the page is read straight from your computer, not through DataForSEO.")

# ---- Nothing typed: a message, nothing read
at.button(key="schema_go").click().run(); ok(at, "empty")
has("asks for the address", " ".join(e.value for e in at.error), "Paste the page's address first.")
same("nothing read", pages_read(), [])

# ---- A page that blocks automated visits
at.text_input(key="schema_url").input(FS.SITE + "blocked")
at.button(key="schema_go").click().run(); ok(at, "blocked")
has("blocked, with what to do", " ".join(e.value for e in at.error), "The site answered with HTTP 403.")

# ---- The sample page, through a redirect, typed without https
at.text_input(key="schema_url").input("clientdental.com/old-schema-page")
at.button(key="schema_go").click().run(); ok(at, "check")
rec = at.session_state["record_schema"]
same("read the address it redirected to", rec["extra"]["url"], FS.SITE + "schema-sample")
same("no error left showing", len(at.error), 0)
tiles = re.findall(r'tile-label">([^<]+)</div><div class="tile-value"[^>]*>([^<]+)', md(at))
same("tiles: items, types, errors, warnings (worked out in tests/fixtures_schema.py)", tiles,
     [("Schema items", "7"), ("Types", "6"), ("Errors", "7"), ("Warnings", "6")])
has("formats shown", md(at), "JSON-LD 5")
same("tabs", [t.label for t in at.tabs], ["Items (7)", "Errors and warnings (13)", "Types (12)", "About this check"])
items = [d.value for d in at.dataframe if "Nested items" in d.value.columns][0]
same("items table", list(zip(items["Format"], items["Type"], items["Errors"], items["Warnings"], items["Checked"])), [
    ("JSON-LD", "Dentist", 3, 3, "Yes"), ("JSON-LD", "WebSite", 0, 0, "Yes"), ("JSON-LD", "BreadcrumbList", 0, 0, "Yes"),
    ("JSON-LD", "LocalBuisness", 1, 0, "Yes"), ("JSON-LD", "Thing", 0, 0, "Not schema.org"),
    ("Microdata", "Product", 1, 2, "Yes"), ("RDFa", "Person", 0, 1, "Yes")])
cards = [e.label for e in at.expander if "JSON-LD, line" in e.label or "Microdata, line" in e.label or "RDFa, line" in e.label]
same("one card per item, with its counts", cards[0], ":red-badge[3 errors] :orange-badge[3 warnings] 1. Dentist (JSON-LD, line 6)")
same("a clean item says so", cards[1], ":green-badge[No issues] 2. WebSite (JSON-LD, line 30)")
same("another vocabulary is marked", cards[4], ":gray-badge[Not schema.org] 5. Thing (JSON-LD, line 43)")
issues = max((d.value for d in at.dataframe if list(d.value.columns) == ["Severity", "Where", "Message"]), key=len)
same("all errors first, then warnings", (len(issues), issues["Severity"].tolist()[:7], issues["Severity"].tolist()[7:]),
     (13, ["Error"] * 7, ["Warning"] * 6))
types = [d.value for d in at.dataframe if "On schema.org" in d.value.columns][0]
same("types, top level and nested", dict(zip(types["Type"], zip(types["Top level"], types["Nested"])))["OpeningHoursSpecification"],
     (0, 2))
same("an unknown type has no schema.org page", types.loc[types["Type"] == "LocalBuisness", "On schema.org"].isna().tolist(), [True])
same("a known one links to its definition", types.loc[types["Type"] == "Dentist", "On schema.org"].tolist(),
     ["https:" + "/" * 2 + "schema.org/Dentist"])

# ---- Pasted code
at.segmented_control(key="schema_source").set_value("Pasted code").run()
at.button(key="schema_go").click().run(); ok(at, "empty code")
has("asks for the code", " ".join(e.value for e in at.error), "Paste the code first.")
before = len(pages_read())
at.text_area(key="schema_code").input(FS.CLEAN)
at.button(key="schema_go").click().run(); ok(at, "code")
same("pasted code isn't fetched", len(pages_read()), before)
same("clean code", re.findall(r'tile-label">([^<]+)</div><div class="tile-value"[^>]*>([^<]+)', md(at)),
     [("Schema items", "1"), ("Types", "1"), ("Errors", "0"), ("Warnings", "0")])
has("says it was pasted", md(at), "Pasted code, no credit used.")

# ---- Saved: listed on the page and in the library, and reopened
table = [d for d in at.dataframe if d.key == "schema-checks-table"][0].value
same("both checks listed, newest first", (table["Page"].tolist(), table["Errors"].tolist()),
     (["Pasted code", FS.SITE + "schema-sample"], [0, 7]))
at.switch_page("views/saved.py"); at.run(); ok(at, "library")
lib = [d for d in at.dataframe if d.key == "saved-table"][0].value
same("in the library", sorted(set(lib["Type"])), ["Schema check"])
at.segmented_control(key="saved_type").set_value("Schema checks").run(); ok(at, "library filter")
same("filter by schema checks", len([d for d in at.dataframe if d.key == "saved-table"][0].value), 2)
print("Schema checker page: OK")
