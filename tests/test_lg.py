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
from streamlit.testing.v1 import AppTest
APP = str(ROOT / "app.py")
def errs(at): return [e.value for e in at.exception]
def ok(at, tag):
    e = errs(at); assert not e, (tag, e)
def kpis(at): return [(m.label.split(" (")[0], m.value, m.delta) for m in at.metric if m.label.split(" (")[0] in ("SoLV", "ATRP", "ARP", "Found in")]

at = AppTest.from_file(APP, default_timeout=180)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run(); at.switch_page("views/local_grid.py"); at.run(); ok(at, "page")
print("empty state:", any("Map-pack rankings" in m.value for m in at.markdown))

# ---- Sandbox: lookup, pick, scan
at.text_input(key="lg_find_name").input("Client Dental"); at.text_input(key="lg_find_area").input("St Louis Park MN")
at.button(key="FormSubmitter:lg_find-Find").click().run(); ok(at, "lookup")
print("candidates:", at.radio(key="lg_cand_pick").options)
at.button(key="lg_use").click().run(); ok(at, "use")
print("business picked:", at.selectbox(key="lg_biz").value)
at.text_area(key="lg_keywords").input("dentist near me").run()
print("estimate:", [m.value[:140] for m in at.markdown if "map searches" in m.value][0])
at.button(key="lg_go").click().run(); ok(at, "sandbox scan")
rec = at.session_state["record_lg"]
print("sandbox status:", rec["status"], "| points:", len(rec["results"]), "| mode:", rec["mode"])
print("sandbox KPIs:", kpis(at))

# ---- Live: business must be found again (sandbox profiles aren't saved), then a big batched scan
at.segmented_control(key="mode").set_value("Live").run(); ok(at, "live")
at.text_input(key="lg_find_name").input("Client Dental"); at.text_input(key="lg_find_area").input("St Louis Park MN")
at.button(key="FormSubmitter:lg_find-Find").click().run(); at.button(key="lg_use").click().run(); ok(at, "live use")
at.segmented_control(key="lg_size").set_value(9); at.text_area(key="lg_keywords").input("dentist near me\nemergency dentist").run()
print("live estimate:", re.findall(r"about \$[0-9.]+", [m.value for m in at.markdown if "map searches" in m.value][0]))
at.button(key="lg_go").click().run(); ok(at, "live start")
rec = at.session_state["record_lg"]
print("task_post calls (batches of 100):", harness.LG["post_calls"], "| tasks:", len(rec["tasks"]), "| cost:", round(rec["cost"], 4), "| status:", rec["status"])
t0 = list(harness.LG["posted"].values())[0]
print("payload sample:", json.dumps({k: t0[k] for k in ("keyword", "location_coordinate", "depth", "device", "search_places", "priority", "tag")}))
lat, lng, z = t0["location_coordinate"].split(",")
print("decimals:", len(lat.split(".")[1]), len(lng.split(".")[1]), "| zoom:", z)
pts = rec["extra"]["points"]
p0, p1 = pts[0], pts[1]
def haversine(a, b):
    R = 6371.0088
    p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
    dp, dl = p2 - p1, math.radians(b["lng"] - a["lng"])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))
size = rec["extra"]["settings"]["size"]
print(f"spacing along top row: {haversine(pts[0], pts[1]):.4f} km, down a column: {haversine(pts[0], pts[size]):.4f} km (1 mile = 1.6093 km)")
mid = pts[int(len(pts) / 2)]
print(f"centre point vs business: {haversine(mid, {'lat': 44.9483, 'lng': -93.3480}) * 1000:.2f} m")
for i in range(6):
    at.run(); ok(at, f"poll {i}")
    rec = at.session_state["record_lg"]
    print(f"  poll {i + 1}: {len(rec['results'])} of {len(rec['tasks'])} back, status {rec['status']}")
    if rec["status"] == "finished": break
print("live KPIs:", kpis(at))
print("matched by:", [c.value for c in at.caption if "Matched by" in c.value] or "Google listing id (no note shown)")
comp = [d for d in at.dataframe if "SoLV %" in d.value.columns][0].value
print("competitors top 3:", comp[["Business", "SoLV %", "ATRP"]].head(3).values.tolist(), "| yours flagged:", comp["Yours"].sum())
print("keyword switcher:", [s.options for s in at.segmented_control if s.key and s.key.endswith("-kw")])

# ---- Same scan again today is guarded
print("repeat guard shown:", any("already ran this exact scan today" in i.value for i in at.info), "| run disabled:", at.button(key="lg_go").disabled)

# ---- Library
at.switch_page("views/saved.py"); at.run(); ok(at, "library")
tbl = [d for d in at.dataframe if d.key == "saved-table"][0].value
print("library types:", sorted(set(tbl["Type"])))
