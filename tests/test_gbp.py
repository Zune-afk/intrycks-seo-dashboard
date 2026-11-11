"""The Business Profile audit page, start to finish, on Live against the simulated DataForSEO."""
import copy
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
import fixtures_gbp as FG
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
def estimate_text(at): return " ".join(m.value for m in at.markdown if "class='estimate'" in m.value)
has("cost shown before running, with the NAP check", estimate_text(at),
    "Estimated cost: about <b>$0.0246</b> for the profile, one Maps search, 50 reviews and the latest posts, and the "
    "name, address and phone check.")
same("NAP check on by default", at.toggle(key="gbp_nap").value, True)
at.toggle(key="gbp_nap").set_value(False).run()
has("switched off: cheaper", estimate_text(at), "about <b>$0.0194</b> for the profile, one Maps search, 50 reviews and the latest posts.")
at.toggle(key="gbp_nap").set_value(True).run()

# ---- Not enough credit: stopped before anything is sent
at.session_state["balance"] = 0.01
at.button(key="gbp_go").click().run(); ok(at, "blocked")
has("blocked with the cost and balance", " ".join(e.value for e in at.error),
    "This would cost about $0.0246, which is more than the credit left on the DataForSEO account.")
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
same("NAP: one Google search for the name and city", sent("organic/live/advanced"),
     [{"keyword": "Client Dental St Louis Park", "location_code": 2840, "language_code": "en", "depth": 20}])
same("NAP: the home and contact pages and 6 listings read", len(sent("content_parsing")), 8)
near("cost so far: profile, Maps search, reviews and posts tasks, NAP search and 8 pages", rec["cost"],
     0.0054 + 0.0075 + 0.0045 + 0.004 + 8 * 0.00015, 1e-9)
near("added to what was spent this session", at.session_state["spent"], 0.0054 + 0.0075 + 0.0045 + 0.0052, 1e-9)
# The page checks once straight after starting: the posts are back, the reviews are still queued.
same("first check: posts back, reviews still queued", (at.session_state["record_gbp"]["parts"]["reviews"],
     any("1 of 2 parts back" in p.proto.text for p in at.get("progress"))), (None, True))
at.run(); ok(at, "poll")
rec = at.session_state["record_gbp"]
same("finished once both are back", rec["status"], "finished")

# ---- The report (answers worked out by hand in test_rules.py)
tiles = re.findall(r'tile-label">([^<]+)</div><div class="tile-value"[^>]*>([^<]+)', md(at))
same("score tiles", tiles, [("Profile score", "72"), ("Critical", "0"), ("High", "2"), ("Medium", "3"), ("Low", "3"),
                            ("Rating", "4.8"), ("Photos", "6"), ("Map position", f"#{position}")])
picker_tabs = ("Paste its Google Maps link (free)", "Search by name")
same("tabs", [t.label for t in at.tabs if t.label not in picker_tabs],
     ["Findings (8)", "What's working (18)", "Competitors (5)", "Reviews", "Name, address, phone", "Posts",
      "Profile details", "Needs confirmation"])
cards = [e.label for e in at.expander if "-badge[" in e.label]
same("finding cards, most severe first", (len(cards), cards[:2]), (8, [
    ":orange-badge[High] 1 and 2 star reviews without a reply",
    ":orange-badge[High] Directory listings show a different phone number or address"]))
comp = [d.value for d in at.dataframe if "Yours" in d.value.columns][0]
same("the client sits in its map position among the competitors", comp.loc[comp["Yours"], "Position"].tolist(), [position])
same("review numbers, without reply time", [(m.label, m.value) for m in at.metric if m.label in (
    "Reply rate", "Median reply time", "Newest review", "Reviews in the last 90 days", "Name the city", "Name the service")],
     [("Reply rate", "30%"), ("Newest review", "3 days ago"), ("Reviews in the last 90 days", "6 of 10"),
      ("Name the city", "2 of 9"), ("Name the service", "3 of 9")])
revs = [d.value for d in at.dataframe if "Mentions" in d.value.columns][0]
same("each review's city and service words", [list(x) for x in revs["Mentions"].tolist()[:3]], [["St Louis Park", "dentist"], [], []])
cats = [d.value for d in at.dataframe if "Not on this profile" in d.value.columns][0]
same("the top 4 competitors' categories", (len(cats), cats["Business"].tolist()), (4, comp.loc[~comp["Yours"], "Business"].tolist()[:4]))
nap_df = [d.value for d in at.dataframe if "Numbers on the page" in d.value.columns][0]
same("NAP table: every page read, with its address and phone", list(zip(nap_df["Source"], nap_df["Address"], nap_df["Phone"])),
     [("Website", "Matches", "Matches"), ("Website", "Matches", "Matches"), ("Yelp", "Matches", "Matches"),
      ("Facebook", "Not read", "Not read"), ("Yellow Pages", "Matches", "Differs"), ("Healthgrades", "Differs", "Matches"),
      ("BBB", "Not found", "Not found"), ("MapQuest", "Matches", "Matches")])
same("NAP table links each page", nap_df["Page"].tolist()[2], FG.YELP)

# ---- Again with the NAP check switched off: nothing extra sent, and the tab says so
before = len(sent("content_parsing"))
at.toggle(key="gbp_nap").set_value(False).run()
at.button(key="gbp_go").click().run(); ok(at, "start without NAP")
at.run(); ok(at, "poll without NAP")
same("no pages read the second time", len(sent("content_parsing")), before)
same("no NAP part", (at.session_state["record_gbp"]["extra"]["nap"], at.session_state["record_gbp"]["parts"]["nap"]), (False, None))
has("the tab says it was off", " ".join(c.value for c in at.caption), "This audit was run without the name, address and phone check.")
same("no NAP grade", "Name, address and phone" in md(at), False)

# ---- Listings with the client's website (worked out in test_rules.py): a dentist's own listing at 1 and another
# branch at 3 link to clientdental.com, competitors at 2 and 5, the client at 4
def on_map(title, cid, domain, rank):
    return FL.item({**FL.COMPETITORS[0], "title": title, "cid": cid, "place_id": "ChIJ" + cid, "domain": domain}, rank)


shared = copy.deepcopy(at.session_state["record_gbp"])
shared["parts"]["maps"] = [on_map("Dr. Jane Smith DDS", "7001", "clientdental.com", 1), FL.item(FL.COMPETITORS[0], 2),
                           on_map("Client Dental Edina", "7003", "www.clientdental.com", 3), FL.item(FL.CLIENT, 4),
                           FL.item(FL.COMPETITORS[1], 5)]
at.session_state["record_gbp"] = shared
at.run(); ok(at, "shared website")
same("the map position is the client's own listing's", dict(re.findall(
    r'tile-label">([^<]+)</div><div class="tile-value"[^>]*>([^<]+)', md(at)))["Map position"], "#4")
same("two competitors; the listings with the client's website aren't counted",
     [t.label for t in at.tabs if t.label.startswith("Competitors")], ["Competitors (2)"])
comp = [d.value for d in at.dataframe if "Yours" in d.value.columns][0]
same("the comparison: the client at 4 among the 2 competitors", list(zip(comp["Position"], comp["Yours"])),
     [(2, False), (4, True), (5, False)])
related = [d.value for d in at.dataframe if list(d.value.columns) == ["Position", "Business", "Website", "Maps"]][0]
same("the other listings with the client's website, listed apart", list(zip(related["Position"], related["Business"])),
     [(1, "Dr. Jane Smith DDS"), (3, "Client Dental Edina")])
has("explained", md(at), "Other listings with the client's website")

# ---- Saved: in the page's own list and in the library
same("both audits listed under Your Business Profile audits", len([d for d in at.dataframe if d.key == "gbp-audits-table"][0].value), 2)
at.switch_page("views/saved.py"); at.run(); ok(at, "library")
tbl = [d for d in at.dataframe if d.key == "saved-table"][0].value
same("in the library", sorted(set(tbl["Type"])), ["Business Profile audit"])
print("Business Profile audit page: OK")
