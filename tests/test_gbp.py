"""The Business Profile audit page, start to finish, on Live against the simulated DataForSEO."""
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
import fixtures_lg as FL
from checks import same, near, has
from streamlit.testing.v1 import AppTest

APP = str(ROOT / "app.py")
HTTPS = "https:" + "/" * 2
CID = FL.CLIENT["cid"]


def errs(at): return [e.value for e in at.exception]
def ok(at, tag):
    e = errs(at); assert not e, (tag, e)
def sent(part): return [c[1][0] for c in harness.CALLS if part in c[0] and c[1]]
def md(at): return " ".join(m.value for m in at.markdown)


maps_items = FL.point_result(44.9483, -93.348, "Dentist")["tasks"][0]["result"][0]["items"]
position = next(i["rank_group"] for i in maps_items if i["cid"] == CID)

at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run(); at.segmented_control(key="mode").set_value("Live").run()
at.switch_page("views/gbp_audit.py"); at.run(); ok(at, "page")
same("empty page", any("Audit a client's Google Business Profile" in m.value for m in at.markdown), True)
same("Run audit waits for a business", at.button(key="gbp_go").disabled, True)

# ---- Add the business from its Google Maps link (free)
link = (HTTPS + "www.google.com/maps/place/Client+Dental/@44.95,-93.35,17z/data=!4m6!3m5!1s0x52b3aa:0x"
        + format(int(CID), "x") + "!8m2!3d44.9483!4d-93.348")
at.text_input(key="gbp_link_url").input(link)
at.button(key="FormSubmitter:gbp_link-Read link").click().run()
at.button(key="gbp_use_link").click().run(); ok(at, "use link")
same("business picked", at.selectbox(key="gbp_biz").value, "Client Dental")
has("cost shown before running", " ".join(m.value for m in at.markdown if "class='estimate'" in m.value),
    "Estimated cost: about <b>$0.0194</b> for the profile, one Maps search, 50 reviews and the latest posts.")

# ---- Not enough credit: stopped before anything is sent
at.session_state["balance"] = 0.01
at.button(key="gbp_go").click().run(); ok(at, "blocked")
has("blocked with the cost and balance", " ".join(e.value for e in at.error),
    "This would cost about $0.0194, but your DataForSEO balance is $0.01.")
same("nothing sent", sent("my_business_info"), [])

# ---- Run it
at.session_state["balance"] = 1.0
at.button(key="gbp_go").click().run(); ok(at, "start")
rec = at.session_state["record_gbp"]
same("profile read; reviews and posts queued", (rec["status"], sorted(rec["tasks"])), ("collecting", ["posts", "reviews"]))
same("profile asked for by its Google id", sent("my_business_info"),
     [{"keyword": f"cid:{CID}", "location_code": 2840, "language_code": "en"}])
same("competitors: the main category, at the business's own location", sent("maps/live/advanced")[-1],
     {"keyword": "Dentist", "location_coordinate": "44.9483,-93.348,13z", "language_code": "en", "depth": 20,
      "search_places": False})
same("the newest 50 reviews, on the fast queue", sent("reviews/task_post"),
     [{"cid": CID, "location_code": 2840, "language_code": "en", "depth": 50, "sort_by": "newest", "priority": 2}])
same("the latest posts, on the fast queue", sent("my_business_updates/task_post"),
     [{"keyword": f"cid:{CID}", "location_code": 2840, "language_code": "en", "depth": 10, "priority": 2}])
near("cost so far: profile, Maps search, reviews and posts tasks", rec["cost"], 0.0054 + 0.0075 + 0.0045, 1e-9)
near("added to what was spent this session", at.session_state["spent"], 0.0054 + 0.0075 + 0.0045, 1e-9)
# The page checks once straight after starting: the posts are back, the reviews are still queued.
same("first check: posts back, reviews still queued", (at.session_state["record_gbp"]["parts"]["reviews"],
     any("1 of 2 parts back" in p.proto.text for p in at.get("progress"))), (None, True))
at.run(); ok(at, "poll")
rec = at.session_state["record_gbp"]
same("finished once both are back", rec["status"], "finished")

# ---- The report (answers worked out by hand in test_rules.py)
tiles = re.findall(r'tile-label">([^<]+)</div><div class="tile-value"[^>]*>([^<]+)', md(at))
same("score tiles", tiles, [("Profile score", "80"), ("Critical", "0"), ("High", "1"), ("Medium", "3"), ("Low", "3"),
                            ("Rating", "4.8"), ("Photos", "6"), ("Map position", f"#{position}")])
picker_tabs = ("Paste its Google Maps link (free)", "Search by name")
same("tabs", [t.label for t in at.tabs if t.label not in picker_tabs], ["Findings (7)", "What's working (15)", "Competitors (5)", "Reviews", "Posts",
                                              "Profile details", "Needs confirmation"])
cards = [e.label for e in at.expander if "-badge[" in e.label]
same("finding cards, most severe first", (len(cards), cards[0]), (7, ":orange-badge[High] 1 and 2 star reviews without a reply"))
comp = [d.value for d in at.dataframe if "Yours" in d.value.columns][0]
same("the client sits in its map position among the competitors", comp.loc[comp["Yours"], "Position"].tolist(), [position])
same("review numbers", [(m.label, m.value) for m in at.metric if m.label in (
    "Reply rate", "Median reply time", "Newest review", "Reviews in the last 90 days")],
     [("Reply rate", "30%"), ("Median reply time", "2 days"), ("Newest review", "3 days ago"),
      ("Reviews in the last 90 days", "6 of 10")])

# ---- Saved: in the page's own list and in the library
same("listed under Your Business Profile audits", len([d for d in at.dataframe if d.key == "gbp-audits-table"]), 1)
at.switch_page("views/saved.py"); at.run(); ok(at, "library")
tbl = [d for d in at.dataframe if d.key == "saved-table"][0].value
same("in the library", sorted(set(tbl["Type"])), ["Business Profile audit"])
print("Business Profile audit page: OK")
