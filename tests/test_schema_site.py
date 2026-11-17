"""Schema across a site: the home page and its menu pages, or the pages in its sitemap. Pages come from the simulated
web in tests/fixtures_schema.py (smileco.com), where the right answers are worked out by hand. Nothing goes to
DataForSEO.
"""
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
sys.path.insert(0, str(ROOT))
import core
import pdf_schema
import schema_site
from checks import same, has
from streamlit.testing.v1 import AppTest

APP = str(ROOT / "app.py")
S = FS.SMILE


def ok(at, tag):
    errors = [e.value for e in at.exception]
    assert not errors, (tag, errors)


# ---- Finding the pages
same("menu links: own-site pages only, once each, no #parts, files, email or outside links",
     schema_site.links(FS.SMILE_HOME, S, menu_only=True), [S + "services/", S + "about/", S + "contact/"])
same("all links on the home page add the blog, linked from the body", schema_site.links(FS.SMILE_HOME, S, menu_only=False),
     [S + "services/", S + "about/", S + "contact/", S + "blog/"])
same("the sitemap's pages", schema_site.sitemap_pages(S)[0],
     [S, S + "services/", S + "about/", S + "contact/", S + "blog/", S + "old-page/"])

# ---- Menu pages
sent = len(harness.CALLS)
seen = []
site = schema_site.check_site("smileco.com", "Menu pages", 50, progress=lambda d, t, u: seen.append((d, t)), pause=0)
same("the home page first, then the menu's pages", [p["url"] for p in site["pages"]],
     [S, S + "services/", S + "about/", S + "contact/"])
same("each page read once, nothing sent to DataForSEO",
     ([c[0] for c in harness.CALLS[sent:] if "dataforseo" in c[0]], len(seen)), ([], 5))
s = schema_site.summary(site)
same("4 read, 3 with structured data, 3 top-level types, 1 error",
     (s["read"], s["with_schema"], s["types"], s["errors"]), (4, 3, ["Dentist", "Organization", "Service"], 1))
types = {r["Type"]: (r["Pages"], r["Top level"]) for r in schema_site.type_rows(site)}
same("types across the site: Dentist on 2 pages (1 as its own item), the rest on 1",
     types, {"Dentist": (2, 1), "Organization": (1, 1), "PostalAddress": (1, 0), "Service": (1, 1)})
same("types used as their own item come first, the most used first; then the nested ones",
     [r["Type"] for r in schema_site.type_rows(site)], ["Dentist", "Organization", "Service", "PostalAddress"])
rows = {r["Page"]: (r["Types"], r["Errors"], r["Note"]) for r in schema_site.page_rows(site)}
same("the contact page has none", rows[S + "contact/"], ("None", 0, "No structured data"))
same("the about page's error", rows[S + "about/"], ("Organization", 1, ""))
page = schema_site.page_record(site["pages"][2])
same("each page's full check is kept, out of the library's lists",
     (page["extra"]["url"], page["module"], [i["Message"].split()[0] for it in page["items"] for i in it["issues"]],
      page["key"] in {r["key"] for r in core.list_saved()}),
     (S + "about/", "sc_page", ["telphone"], False))
same("the site check itself is in the library", site["key"] in {r["key"] for r in core.list_saved()}, True)

# ---- Whole site, and a limit
whole = schema_site.check_site("smileco.com", "Whole site", 50, pause=0)
w = schema_site.summary(whole)
same("whole site: 6 pages from the sitemap, 5 read, the gone page noted", (w["pages"], w["read"], w["unread"]), (6, 5, 1))
same("its note", [p.get("error") for p in whole["pages"] if p.get("error")], ["The site answered with HTTP 404."])
same("the blog's Article joins the types", "Article" in w["types"], True)
short = schema_site.check_site("smileco.com", "Whole site", 3, pause=0)
same("up to 3 pages: the home page and the first 2 others, of 6 found",
     ([p["url"] for p in short["pages"]], short["extra"]["found"], short["extra"]["tried"]),
     ([S, S + "services/", S + "about/"], 6, 3))
html_page = pdf_schema.build_site(site).html()
has("the PDF names the site", html_page, "Schema across the site")
same("and lists every page", sum(1 for u in (S, S + "services/", S + "about/", S + "contact/") if u in html_page), 4)
print("Schema across a site: OK")

# ---- On the page
at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run(); at.switch_page("views/schema_checker.py"); at.run(); ok(at, "page")
at.segmented_control(key="schema_source").set_value("Site pages").run(); ok(at, "site pages")
has("it says it's free", " ".join(m.value for m in at.markdown), "Free: each page is read straight from your computer")
at.text_input(key="schema_home").input("smileco.com")
at.button(key="schema_go").click().run(); ok(at, "check pages")
record = at.session_state["record_schema"]
same("a site check, menu pages by default", (record["module"], record["extra"]["scope"], len(record["pages"])),
     ("schema_site", "Menu pages", 4))
same("the headline numbers", [(m.label, m.value) for m in at.metric][:5],
     [("Pages checked", "4"), ("With structured data", "3 of 4"), ("Schema types", "3"), ("Errors", "1"),
      ("Warnings", "0")])
same("its PDF button", [b.key for b in at.get("download_button") if b.key.startswith("pdf-")], [f"pdf-schema-{record['key']}"])
has("listed with the other schema checks", " ".join(str(v) for v in at.dataframe[-1].value["Page"]),
    "(menu pages, 4 pages)")
print("Schema across a site on the page: OK")
