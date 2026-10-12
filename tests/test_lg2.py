import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
os.environ.setdefault("INTRYCKS_DATA_DIR", tempfile.mkdtemp(prefix="intrycks-test-"))
DATA = Path(os.environ["INTRYCKS_DATA_DIR"])
import sys
import harness
sys.path.insert(0, str(ROOT))
from streamlit.testing.v1 import AppTest
import fixtures_lg as FL
import core
from checks import same, has
APP = str(ROOT / "app.py")
core.RETRY_WAIT = 0
def errs(at): return [e.value for e in at.exception]

has("40101 explained", core.explain_error(40101, "Internal SE Server Error."), "Google returned an error for this search")
has("40100 means the login", core.explain_error(40100, "x"), "DataForSEO didn't accept your login")
has("50000 explained", core.explain_error(50000, "Internal Error."), "temporary problem on their side (error 50000")

at = AppTest.from_file(APP, default_timeout=180); at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run(); at.segmented_control(key="mode").set_value("Live").run(); at.switch_page("views/local_grid.py"); at.run()

# 1. DataForSEO 50000 once: the automatic retry recovers, with the same request
harness.LG_FAIL["lookup_errors"] = 1
at.text_input(key="lg_find_name").input("Client Dental"); at.text_input(key="lg_find_area").input("St Louis Park MN")
at.button(key="FormSubmitter:lg_find-Find").click().run()
found = bool(at.session_state["lg_candidates"]) if "lg_candidates" in at.session_state else False
same("one fault, then the retry works", (found, len(harness.LOOKUPS), [e.value[:80] for e in at.error], errs(at)),
     (True, 2, [], []))
same("the retry sends the same request", harness.LOOKUPS[0], harness.LOOKUPS[1])

# 2. Fails twice: clear message pointing to the free link option, and no third try
harness.LG_FAIL["lookup_errors"] = 2
at.button(key="FormSubmitter:lg_find-Find").click().run()
same("two faults: tried twice, not more", len(harness.LOOKUPS), 4)
message = " ".join(e.value for e in at.error)
has("explains the fault", message, "temporary problem on their side")
has("points to the free option", message, "Pasting the business's Google Maps link instead is free")

# 3. Paste a Google Maps link for the simulated client (CID 4527791366812345678)
H = "https:" + "/" * 2
hexcid = format(int(FL.CLIENT["cid"]), "x")
link = H + f"www.google.com/maps/place/Client+Dental/@44.95,-93.35,17z/data=!4m6!3m5!1s0x52b3aa:0x{hexcid}!8m2!3d44.9483!4d-93.348"
at.text_input(key="lg_link_url").input(link)
at.button(key="FormSubmitter:lg_link-Read link").click().run()
same("link read: name, listing id and the pin, not the map view",
     {k: at.session_state["lg_link_result"][k] for k in ("name", "cid", "lat", "lng")},
     {"name": "Client Dental", "cid": FL.CLIENT["cid"], "lat": 44.9483, "lng": -93.348})
at.button(key="lg_use_link").click().run()
same("business picked", (at.selectbox(key="lg_biz").value, errs(at)), ("Client Dental", []))

# 4. Scan with that business; one point returns 40102 (no listings)
harness.LG_FAIL["empty_points"] = True
at.text_area(key="lg_keywords").input("dentist near me").run()
at.button(key="lg_go").click().run()
for _ in range(5):
    at.run()
    if at.session_state["record_lg"]["status"] == "finished": break
rec = at.session_state["record_lg"]
k = [x for x in rec["results"] if x.endswith("|0|0")][0]
same("a point with no listings (40102) counts as not in the top 20", rec["results"][k], {"rank": None, "items": [], "matched_by": None})
same("SoLV, ATRP, ARP, found, with that point as a miss", [kv for kv in
     [(m.label.split(" (")[0], m.value) for m in at.metric] if kv[0] in ("SoLV", "ATRP", "ARP", "Found in")],
     FL.expected_kpis(rec, empty={(0, 0)}))
same("matched by listing id, so no fallback note", ([c.value for c in at.caption if "Matched by" in c.value], errs(at)), ([], []))
print("Local rank grid retries, links and empty points: OK")
