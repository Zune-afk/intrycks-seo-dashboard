"""The Competitors page and a client's Competitors tab, start to finish, against the simulated DataForSEO.

Expected rows are worked out by hand in tests/fixtures_comp.py and tests/fixtures_rank.py (the scoring itself is
checked in tests/test_rules.py, section 12c). Live searches go to the simulated queue; nothing is spent.
"""
import html
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
os.environ.setdefault("INTRYCKS_DATA_DIR", tempfile.mkdtemp(prefix="intrycks-test-"))
import harness
sys.path.insert(0, str(ROOT))
import clients as cl
import core
import fixtures_comp as FC
import fixtures_rank as FRK
import rank_tracker as rt
from checks import same, has, near
from streamlit.testing.v1 import AppTest

APP = str(ROOT / "app.py")


def errs(at): return [e.value for e in at.exception]
def ok(at, tag):
    e = errs(at); assert not e, (tag, e)
def tasks(part): return [c[1][0] for c in harness.CALLS if part in c[0]]
def table(at, column): return [d.value for d in at.dataframe if column in d.value.columns][0]
def tick(at, key, rows):
    at.session_state[key] = {"selection": {"rows": rows, "columns": [], "cells": []}}
    at.run()
def toasts(at): return " ".join(t.value for t in at.toast)
def captions(at): return " ".join(c.value for c in at.caption)
def text(at): return html.unescape(" ".join(m.value for m in at.markdown if "<style>" not in m.value))
def find(at, tag):
    at.button(key="FormSubmitter:comp_form-Find").click().run(); ok(at, tag)


at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run(); at.switch_page("views/competitors.py"); at.run(); ok(at, "page")

# ---- Country, on the client's keywords (Sandbox)
same("Country and the client's keywords to start with",
     (at.segmented_control(key="comp_scope").value, at.segmented_control(key="comp_basis").value), ("Country", "client"))
has("the cost before searching: $0.012 + 100 x $0.00012", text(at),
    "One search of DataForSEO's database for United States: about $0.0240 on Live, free in Sandbox.")
at.text_input(key="comp_target").input("www.farm.com")
find(at, "country")
same("100 candidates, organic only, DataForSEO's biggest sites left out", tasks("competitors_domain")[-1],
     {"target": "farm.com", "location_code": 2840, "language_code": "en", "limit": 100, "exclude_top_domains": True,
      "item_types": ["organic"]})
kept = table(at, "Match")
same("competitors, closest match first", list(kept["Competitor"]), ["cairnfarm.com", "meatfarm.com", "grassbeef.com"])
same("meatfarm.com: shared, share of the client's, their top 20, their keywords",
     kept.iloc[1][["Shared keywords", "Of the client's", "Their top 20", "Their keywords"]].tolist(), [27, 30, 16, 4800])
left = table(at, "Why it's left out")
same("left out, with the reason", list(zip(left["Site"], left["Why it's left out"]))[:3], [
    ("bigrecipes.com", "Giant site: 2M keywords, and only 1 in 66,667 is one of the client's"),
    ("beefclub.com", "Not in the top 20 for any shared keyword"), ("mapquest.com", "Directory or review site")])
same("all five left out", len(left), 5)

# ---- Worldwide: one search per market, added up
at.segmented_control(key="comp_scope").set_value("Worldwide").run(); ok(at, "worldwide picked")
has("worldwide cost: 5 x ($0.012 + 50 x $0.00012)", text(at),
    "One search of DataForSEO's database per market: about $0.0900 on Live, free in Sandbox.")
before = len(tasks("competitors_domain"))
find(at, "worldwide")
same("one search per market, 50 candidates each",
     [(t["location_code"], t["limit"]) for t in tasks("competitors_domain")[before:]],
     [(2840, 50), (2036, 50), (2826, 50), (2124, 50), (2554, 50)])
same("worldwide order", list(table(at, "Match")["Competitor"]),
     ["meatfarm.com", "cairnfarm.com", "newfarm.com.au", "grassbeef.com"])
has("the client's keywords over every market", captions(at), "farm.com ranks for 100 keywords across the five markets.")

# ---- Keywords you choose
at.segmented_control(key="comp_scope").set_value("Country")
at.segmented_control(key="comp_basis").set_value("topics").run(); ok(at, "topics picked")
at.text_area(key="comp_keywords").input("\n".join(FC.TOPICS)).run()
at.text_input(key="comp_target").input("client.com")  # in the form, so it goes with the Find button
find(at, "topics")
same("one search on the chosen keywords", tasks("serp_competitors")[-1],
     {"keywords": FC.TOPICS, "location_code": 2840, "language_code": "en", "item_types": ["organic"], "limit": 100})
vis = table(at, "Visibility")
same("most visible first", list(vis["Competitor"]), ["rivaldental.com", "smiles.com"])
same("rivaldental.com: top 10, top 20, best", vis.iloc[0][["Top 10", "Top 20", "Best"]].tolist(), [3, 3, 1])
has("the client's own line", captions(at), "client.com: in the top 10 for 1 of 4 searches, visibility 21%.")
same("left out", list(table(at, "Why it's left out")["Site"]), ["yelp.com", "oneoff.com"])

at.segmented_control(key="comp_scope").set_value("Worldwide").run(); ok(at, "worldwide topics picked")
before = len(tasks("serp_competitors"))
at.text_input(key="comp_target").input("client.com")
find(at, "worldwide topics")
same("the chosen keywords in each market, 50 sites each",
     [(t["location_code"], t["limit"], t["keywords"]) for t in tasks("serp_competitors")[before:]],
     [(code, 50, FC.TOPICS) for code in (2840, 2036, 2826, 2124, 2554)])
# The sample answers the same in every market: 20 searches. oneoff.com now shows up in 5 of them (2 needed).
same("worldwide, most visible first", list(table(at, "Visibility")["Competitor"]),
     ["rivaldental.com", "smiles.com", "oneoff.com"])
has("the client's line over 20 searches", captions(at), "client.com: in the top 10 for 5 of 20 searches, visibility 21%.")

# ---- Local, on Live: searches in the client's city, sent to the queue and collected
at.segmented_control(key="mode").set_value("Live").run(); ok(at, "live")
at.session_state["balance"] = 1.0
at.segmented_control(key="comp_scope").set_value("Local").run(); ok(at, "local picked")
at.text_area(key="comp_keywords").input("\n".join(FRK.PLAN))
at.text_input(key="comp_city").input("Saint Louis Park").run()
at.button(key="comp_loc_dl").click().run(); ok(at, "location list")
same("the city picked", at.selectbox(key="comp_pick").value, "Saint Louis Park, Minnesota, United States (City)")
has("local cost: 5 searches x $0.0006", text(at),
    "5 searches of Google's first page in Saint Louis Park, Standard queue: about $0.0030 on Live")
at.text_input(key="comp_target").input("clientdental.com")
find(at, "local")
sent = [c[1] for c in harness.CALLS if "organic/task_post" in c[0]][-1]
same("one first-page search per keyword, from the city, Standard queue",
     [{k: v for k, v in t.items() if k != "tag"} for t in sent],
     [{"location_code": 1022762, "language_code": "en", "device": "desktop", "depth": 10, "keyword": kw, "priority": 1}
      for kw in FRK.PLAN])
# The first check in the sample queue: the client at 5, 12, not found, 7 and 2; rivalN at N where the client isn't.
# rival1 is first everywhere: 100%. rival3: 0.8 x 5 = 80%. rival2: 0.9 x 4 = 72%. rival4: 0.7 x 5 = 70%.
local = table(at, "Visibility")
same("local competitors, most visible first", list(local["Competitor"])[:4],
     ["rival1.com", "rival3.com", "rival2.com", "rival4.com"])
same("their visibility", local["Visibility"].tolist()[:4], [100.0, 80.0, 72.0, 70.0])
has("the client's line: 0.6 + 0.05 + 0.4 + 0.9 over 5 is 39%", captions(at),
    "clientdental.com: in the top 10 for 3 of 5 searches, visibility 39%, in the map pack for 1.")
same("a map pack business seen once is left out", list(table(at, "Why it's left out")["Site"]), ["smileco.com"])
saved = [r for r in core.list_saved() if r.get("module") == "comp_local"]
same("the search is saved, finished", [(r["status"], len(r["results"])) for r in saved], [("finished", 5)])
near("its cost: 5 x $0.0006", saved[0]["cost"], 0.003, 1e-9)

# ---- Track them for a client
pid = rt.create_project("Client Dental", "clientdental.com", list(FRK.PLAN), "United States", "English",
                        {"name": "Saint Louis Park,Minnesota,United States", "code": 1022762}, "desktop", 20, "Standard")
at.run()
key = f"comp-{at.session_state['record_comp']['key']}"
tick(at, f"{key}-vis", [0])
same("one ticked competitor goes into step 2", at.text_input(key="gap_typed").value, "rival1.com")
tick(at, f"{key}-vis", [0, 1])
same("the client is picked for the domain searched", at.selectbox(key=f"{key}-client").value, pid)
at.button(key=f"{key}-track").click().run(); ok(at, "track")
same("tracked", cl.load()[pid]["competitors"], ["rival1.com", "rival3.com"])
has("and said so", toasts(at), "Client Dental now tracks rival1.com, rival3.com.")
tick(at, f"{key}-vis", [2, 3, 4, 5])
at.button(key=f"{key}-track").click().run(); ok(at, "too many")
has("5 at most: 2 tracked, room for 3", toasts(at),
    "Client Dental tracks 2 of 5 competitors, so there's room for 3 more. Remove some under Settings first.")
same("nothing added", cl.load()[pid]["competitors"], ["rival1.com", "rival3.com"])

# ---- The client's Competitors tab on the Projects page
at.switch_page("views/projects.py"); at.session_state["pj_open"] = pid; at.run(); ok(at, "client")
ctx = f"pj-{pid}-comp"
same("Local first, for a client with a city", at.segmented_control(key=f"{ctx}-scope").value, "Local")
has("no rank check yet", text(at), "Local competitors come from the client's rank checks")
at.button(key=f"pj-{pid}-check").click().run(); ok(at, "rank check")
# The second check in the sample queue: rivals 1, 2, 4, 3 first (98%, 88%, 68%, 62%, worked out in test_rules)
check = [r for r in core.list_saved() if r.get("module") == "rank_check"][0]
mine = table(at, "Visibility")
same("local competitors from the rank check, free", list(mine["Competitor"])[:4],
     ["rival1.com", "rival2.com", "rival4.com", "rival3.com"])
tick(at, f"{ctx}-{check['key']}-vis", [2])
at.button(key=f"{ctx}-{check['key']}-track").click().run(); ok(at, "track from the tab")
same("tracked from the client's tab", cl.load()[pid]["competitors"], ["rival1.com", "rival3.com", "rival4.com"])
tracked = table(at, "Domain rank")
same("tracked competitors next to the client", list(tracked["Site"]),
     ["clientdental.com", "rival1.com", "rival3.com", "rival4.com"])

at.segmented_control(key=f"{ctx}-scope").set_value("Country").run(); ok(at, "country tab")
at.button(key=f"{ctx}-find-go").click().run(); ok(at, "country search")
same("the client's country search", tasks("competitors_domain")[-1],
     {"target": "clientdental.com", "location_code": 2840, "language_code": "en", "limit": 100,
      "exclude_top_domains": True, "item_types": ["organic"]})
same("country competitors on the tab", list(table(at, "Match")["Competitor"]),
     ["cairnfarm.com", "meatfarm.com", "grassbeef.com"])
del at.session_state[f"record_pjcomp_{pid}_country"]  # as on another day: only the library has it
at.run(); ok(at, "reopened")
same("reopened from the library next time, free", list(table(at, "Match")["Competitor"]),
     ["cairnfarm.com", "meatfarm.com", "grassbeef.com"])

# ---- Saved reports: the Live competitor searches under Competitors
at.switch_page("views/saved.py"); at.run()
at.segmented_control(key="saved_type").set_value("Competitors").run(); ok(at, "library")
same("both Live searches listed", sorted(table(at, "Search")["Search"].tolist()),
     ["Competitors of clientdental.com (United States)",
      "Local competitors of clientdental.com in Saint Louis Park (5 keywords)"])
print("Competitors page and the client's Competitors tab: OK")
