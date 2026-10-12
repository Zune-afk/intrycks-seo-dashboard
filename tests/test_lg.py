import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
os.environ.setdefault("INTRYCKS_DATA_DIR", tempfile.mkdtemp(prefix="intrycks-test-"))
DATA = Path(os.environ["INTRYCKS_DATA_DIR"])
import sys, re, json, math
import harness
import fixtures_lg as FL
from checks import same, near, has, geodesic_km
from streamlit.testing.v1 import AppTest
APP = str(ROOT / "app.py")
def errs(at): return [e.value for e in at.exception]
def ok(at, tag):
    e = errs(at); assert not e, (tag, e)
def kpis(at): return [(m.label.split(" (")[0], m.value) for m in at.metric if m.label.split(" (")[0] in ("SoLV", "ATRP", "ARP", "Found in")]
expected_kpis = FL.expected_kpis


at = AppTest.from_file(APP, default_timeout=180)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run(); at.switch_page("views/local_grid.py"); at.run(); ok(at, "page")
same("empty state shown", any("Map-pack rankings" in m.value for m in at.markdown), True)

# ---- Sandbox: lookup, pick, scan
at.text_input(key="lg_find_name").input("Client Dental"); at.text_input(key="lg_find_area").input("St Louis Park MN")
at.button(key="FormSubmitter:lg_find-Find").click().run(); ok(at, "lookup")
same("candidate listings", [o.split(",")[0] for o in at.radio(key="lg_cand_pick").options],
     ["Client Dental", "Park Dental Excelsior", "Edina Dental Group"])
at.button(key="lg_use").click().run(); ok(at, "use")
same("business picked", at.selectbox(key="lg_biz").value, "Client Dental, 4930 Excelsior Blvd, St Louis Park, MN 55416")
at.text_area(key="lg_keywords").input("dentist near me").run()
# 5 x 5 points x 1 keyword x $0.0006; default 1 mile apart, so 2 miles from the centre to the edge
has("sandbox estimate", [m.value for m in at.markdown if "map searches" in m.value][0],
    "25 map searches (5x5 grid x 1 keyword), 2 mi radius. Free in Sandbox. On Live it would cost about $0.0150.")
at.button(key="lg_go").click().run(); ok(at, "sandbox scan")
rec = at.session_state["record_lg"]
same("sandbox scan", (rec["status"], len(rec["results"]), rec["mode"]), ("finished", 25, "sandbox"))
same("sandbox SoLV, ATRP, ARP, found", kpis(at), expected_kpis(rec))

# ---- Live: business must be found again (sandbox profiles aren't saved), then a big batched scan
at.segmented_control(key="mode").set_value("Live").run(); ok(at, "live")
at.text_input(key="lg_find_name").input("Client Dental"); at.text_input(key="lg_find_area").input("St Louis Park MN")
at.button(key="FormSubmitter:lg_find-Find").click().run(); at.button(key="lg_use").click().run(); ok(at, "live use")
at.segmented_control(key="lg_size").set_value(9); at.text_area(key="lg_keywords").input("dentist near me\nemergency dentist").run()
has("live estimate: 9 x 9 x 2 keywords x $0.0006", [m.value for m in at.markdown if "map searches" in m.value][0],
    "about $0.0972 on the Standard queue")
at.button(key="lg_go").click().run(); ok(at, "live start")
rec = at.session_state["record_lg"]
same("162 points sent in batches of up to 100", (harness.LG["post_calls"], len(rec["tasks"]), rec["status"]), (2, 162, "running"))
near("credit charged", rec["cost"], 162 * 0.0006, 1e-9)
t0 = list(harness.LG["posted"].values())[0]
same("point request", {k: t0[k] for k in ("keyword", "depth", "device", "search_places", "priority")},
     {"keyword": "dentist near me", "depth": 20, "device": "desktop", "search_places": False, "priority": 1})
lat, lng, z = t0["location_coordinate"].split(",")
same("coordinates have at most 7 decimals, zoom 13z", (len(lat.split(".")[1]) <= 7, len(lng.split(".")[1]) <= 7, z),
     (True, True, "13z"))
same("point tag: scan, keyword, row, column", re.fullmatch(rf"{rec['scan_id']}\|0\|0\|0", t0["tag"]) is not None, True)
pts = rec["extra"]["points"]
size = rec["extra"]["settings"]["size"]
for a, b in ((pts[0], pts[1]), (pts[0], pts[size]), (pts[-2], pts[-1]), (pts[-1 - size], pts[-1])):
    near("points 1 mile apart on the real shape of the Earth", geodesic_km(a, b), 1.609344, 1.609344 * 0.0001)
mid = pts[int(len(pts) / 2)]
same("centre point sits on the business", (mid["lat"], mid["lng"]), (44.9483, -93.348))
for i in range(6):
    at.run(); ok(at, f"poll {i}")
    rec = at.session_state["record_lg"]
    if rec["status"] == "finished": break
same("every point collected", (rec["status"], len(rec["results"])), ("finished", 162))
same("live SoLV, ATRP, ARP, found", kpis(at), expected_kpis(rec))
same("matched by Google listing id, so no fallback note", [c.value for c in at.caption if "Matched by" in c.value], [])
comp = [d for d in at.dataframe if "SoLV %" in d.value.columns][0].value
same("your business flagged once in competitors", int(comp["Yours"].sum()), 1)
same("your competitors row matches the headline SoLV", f"{comp[comp['Yours']]['SoLV %'].iloc[0]}%", kpis(at)[0][1])
rows = list(zip(comp["SoLV %"], comp["ATRP"]))
same("competitors sorted by SoLV, then ATRP", all(a[0] > b[0] or (a[0] == b[0] and a[1] <= b[1]) for a, b in zip(rows, rows[1:])), True)
same("keyword switcher", [s.options for s in at.segmented_control if s.key and s.key.endswith("-kw")],
     [["dentist near me", "emergency dentist"]])

# ---- Same scan again today is guarded
same("repeat guard", (any("already ran this exact scan today" in i.value for i in at.info), at.button(key="lg_go").disabled),
     (True, True))

# ---- Library
at.switch_page("views/saved.py"); at.run(); ok(at, "library")
tbl = [d for d in at.dataframe if d.key == "saved-table"][0].value
same("library", sorted(set(tbl["Type"])), ["Local rank grid"])
print("Local rank grid: OK")
