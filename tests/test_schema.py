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
def counts_in(text): return re.findall(r'class="sv-count[^"]*">([^<]+)</span>', text)
def detected(at): return counts_in([m.value for m in at.markdown if 'sv-title">Detected' in m.value][0])
def groups(at): return [b.label for b in at.button if "-group-" in (b.key or "")]
def group_counts(at): return [counts_in(m.value) for m in at.markdown if 'class="sv-count' in m.value and "sv-title" not in m.value]
def code_panel(at): return at.get("iframe")[0].proto.srcdoc
def marked(at): return [int(n) for n in re.findall(r'<tr id="L(\d+)" class=hl>', code_panel(at))]
def item_cards(at): return [e.label for e in at.expander if e.label.startswith("**")]
def tree_issues(at): return [re.findall(r'<tr class="sv-(error|warning)"><td class="sv-k"[^>]*>([^<]+)', m.value)
                             for m in at.markdown if 'class="sv-tree"' in m.value]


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
KEY = rec["key"]

# Laid out like validator.schema.org: "Detected" lists the types with their counts, the page's code beside it
same("Detected: the page's totals (worked out in tests/fixtures_schema.py)", detected(at), ["7 errors", "6 warnings", "7 items"])
has("formats shown", md(at), "JSON-LD 5")
problems = [m.value for m in at.markdown if 'class="sv-problems"' in m.value][0]
same("what couldn't be read is said up front", (counts_in(problems), "JSON-LD block on line 38: The block isn" in problems,
                                                "Microdata on line 59: itemprop" in problems), ([], True, True))
same("the types found, A to Z, another vocabulary marked", groups(at), [
    "BreadcrumbList", "Dentist", "LocalBuisness", "Person", "Product", "Thing (another vocabulary)", "WebSite"])
same("each type's errors, warnings and items", group_counts(at), [
    ["0 errors", "0 warnings", "1 item"], ["3 errors", "3 warnings", "1 item"], ["1 error", "0 warnings", "1 item"],
    ["0 errors", "1 warning", "1 item"], ["1 error", "2 warnings", "1 item"], ["0 errors", "0 warnings", "1 item"],
    ["0 errors", "0 warnings", "1 item"]])
same("the page's code beside it, every line numbered (67 lines), nothing marked yet",
     (len(re.findall(r'<tr id="L\d+"', code_panel(at))), marked(at)), (67, []))
issues = [d.value for d in at.dataframe if list(d.value.columns) == ["Severity", "Where", "Message"]][0]
same("every error and warning in one list, errors first",
     (len(issues), issues["Severity"].tolist()[:7], issues["Severity"].tolist()[7:], issues["Where"].tolist()[0]),
     (13, ["Error"] * 7, ["Warning"] * 6, "Dentist on line 6 › phone"))
same("folded away below", [e.label for e in at.expander], ["All errors and warnings (13)", "About this check"])

# ---- Opening a type: its item, properties as a tree, issues on their rows, its code marked
at.button(key=f"schema-{KEY}-group-1").click().run(); ok(at, "Dentist")
has("named, with its definition on schema.org", md(at), f'sv-title">Dentist</span> <a class="sv-def" href="{FS.SCHEMA}/Dentist"')
same("one item, open, with its counts", item_cards(at), ["**Dentist**  :red-badge[3 errors] :orange-badge[3 warnings]"])
has("where it is", " ".join(c.value for c in at.caption), "JSON-LD, line 6 of the page's code")
same("its errors and warnings on the rows they belong to", tree_issues(at), [[
    ("error", "phone"), ("error", "postalcode"), ("warning", "foundingDate"), ("warning", "dayOfWeek"),
    ("error", "author"), ("warning", "serviceArea")]])
same("its code marked: the script from line 6 to 29, scrolled to", (marked(at), "getElementById('L6')" in code_panel(at)),
     (list(range(6, 30)), True))
at.button(key=f"schema-{KEY}-back").click().run(); ok(at, "back")
same("back to Detected", (groups(at)[:2], marked(at)), (["BreadcrumbList", "Dentist"], []))
at.button(key=f"schema-{KEY}-group-3").click().run(); ok(at, "Person")
same("an RDFa item, marked from its first line to its last",
     (item_cards(at), tree_issues(at), marked(at)),
     (["**Person**  :green-badge[0 errors] :orange-badge[1 warning]"], [[("warning", "birthDate")]], list(range(60, 66))))
at.button(key=f"schema-{KEY}-back").click().run()
at.button(key=f"schema-{KEY}-group-2").click().run(); ok(at, "LocalBuisness")
same("a misspelt type: no definition to link to, its error on its @type row",
     ('class="sv-def"' in md(at), tree_issues(at)), (False, [[("error", "@type")]]))
at.button(key=f"schema-{KEY}-back").click().run()

# ---- Linked items (tests/fixtures_schema.py GRAPH): shown inside the item that links to them
at.text_input(key="schema_url").input(FS.SITE + "whitening/")
at.button(key="schema_go").click().run(); ok(at, "graph")
KEY2 = at.session_state["record_schema"]["key"]
same("3 items, as validator.schema.org lists this page", (detected(at), groups(at), group_counts(at)),
     (["1 error", "0 warnings", "3 items"], ["BreadcrumbList", "Product"],
      [["0 errors", "0 warnings", "1 item"], ["1 error", "0 warnings", "2 items"]]))
at.button(key=f"schema-{KEY2}-group-1").click().run(); ok(at, "two products")
pick = at.selectbox(key=f"schema-pick-schema-{KEY2}")
same("two Products: a list to pick one, told apart by their @id", pick.options,
     ["All (2)", "Product 1: #schema-1", "Product 2: #product"])
same("both shown, closed, each with its counts", item_cards(at), [
    "**Product** · #schema-1  :green-badge[0 errors] :green-badge[0 warnings]",
    "**Product** · #product  :red-badge[1 error] :green-badge[0 warnings]"])
same("both marked in the code", marked(at), list(range(3, 22)))
pick.set_value("item-2").run(); ok(at, "pick")
same("one picked: only it, and only its code marked", (item_cards(at), marked(at)),
     (["**Product** · #product  :red-badge[1 error] :green-badge[0 warnings]"], list(range(7, 22))))
tree = [m.value for m in at.markdown if 'class="sv-tree"' in m.value][0]
same("the linked page, website and organisation inside it, the mistake on the organisation's row",
     (["ItemPage" in tree, "WebSite" in tree, "Organization" in tree], tree_issues(at)),
     ([True, True, True], [[("error", "telphone")]]))

# ---- Pasted code
at.segmented_control(key="schema_source").set_value("Pasted code").run()
at.button(key="schema_go").click().run(); ok(at, "empty code")
has("asks for the code", " ".join(e.value for e in at.error), "Paste the code first.")
before = len(pages_read())
at.text_area(key="schema_code").input(FS.CLEAN)
at.button(key="schema_go").click().run(); ok(at, "code")
same("pasted code isn't fetched", len(pages_read()), before)
same("clean code", (detected(at), groups(at), group_counts(at)),
     (["0 errors", "0 warnings", "1 item"], ["LocalBusiness"], [["0 errors", "0 warnings", "1 item"]]))
same("the pasted code shown beside it", len(re.findall(r'<tr id="L\d+"', code_panel(at))), FS.CLEAN.count("\n") + 1)
has("says it was pasted", md(at), "Pasted code, no credit used.")

# ---- A page with no structured data
at.segmented_control(key="schema_source").set_value("Page address").run()
at.text_input(key="schema_url").input(FS.SITE + "plain")
at.button(key="schema_go").click().run(); ok(at, "plain")
same("says there's none, and why some can't be seen", (detected(at), groups(at), "No structured data found" in md(at)),
     (["0 errors", "0 warnings", "0 items"], [], True))

# ---- Saved: listed on the page and in the library
table = [d for d in at.dataframe if d.key == "schema-checks-table"][0].value
same("every check listed, newest first", (table["Page"].tolist(), table["Items"].tolist(), table["Errors"].tolist()),
     ([FS.SITE + "plain", "Pasted code", FS.SITE + "whitening/", FS.SITE + "schema-sample"], [0, 1, 3, 7], [0, 0, 1, 7]))
at.switch_page("views/saved.py"); at.run(); ok(at, "library")
lib = [d for d in at.dataframe if d.key == "saved-table"][0].value
same("in the library", sorted(set(lib["Type"])), ["Schema check"])
at.segmented_control(key="saved_type").set_value("Schema checks").run(); ok(at, "library filter")
same("filter by schema checks", len([d for d in at.dataframe if d.key == "saved-table"][0].value), 4)
print("Schema checker page: OK")
