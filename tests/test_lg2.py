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
APP = str(ROOT / "app.py")
def errs(at): return [e.value for e in at.exception]

print("40101 now reads:", core.explain_error(40101, "Internal SE Server Error.")[:70])
print("40100 still means login:", core.explain_error(40100, "x")[:40])
print("50000 reads:", core.explain_error(50000, "Internal Error.")[:95])

at = AppTest.from_file(APP, default_timeout=180); at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.run(); at.segmented_control(key="mode").set_value("Live").run(); at.switch_page("views/local_grid.py"); at.run()

# 1. DataForSEO 50000 once: the automatic retry recovers
harness.LG_FAIL["lookup_errors"] = 1
at.text_input(key="lg_find_name").input("Client Dental"); at.text_input(key="lg_find_area").input("St Louis Park MN")
at.button(key="FormSubmitter:lg_find-Find").click().run()
print("retry recovered:", bool(at.session_state["lg_candidates"]) if "lg_candidates" in at.session_state else False,
      "| attempts:", len(harness.LOOKUPS), "| retry used search_places:", harness.LOOKUPS[-1].get("search_places"), "| errors:", errs(at)[:1])

# 2. Fails twice: clear message pointing to the free link option
harness.LG_FAIL["lookup_errors"] = 2
at.button(key="FormSubmitter:lg_find-Find").click().run()
print("double failure message:", [e.value[:150] for e in at.error][:1])

# 3. Paste a Google Maps link for the simulated client (CID 4527791366812345678)
H = "https:" + "/" * 2
hexcid = format(int(FL.CLIENT["cid"]), "x")
link = H + f"www.google.com/maps/place/Client+Dental/@44.95,-93.35,17z/data=!4m6!3m5!1s0x52b3aa:0x{hexcid}!8m2!3d44.9483!4d-93.348"
at.text_input(key="lg_link_url").input(link)
at.button(key="FormSubmitter:lg_link-Read link").click().run()
print("link read:", {k: at.session_state["lg_link_result"][k] for k in ("name", "cid", "lat", "lng")})
at.button(key="lg_use_link").click().run()
print("business picked:", at.selectbox(key="lg_biz").value, "| errors:", errs(at)[:1])

# 4. Scan with that business; one point returns 40102 (no listings)
harness.LG_FAIL["empty_points"] = True
at.text_area(key="lg_keywords").input("dentist near me").run()
at.button(key="lg_go").click().run()
for _ in range(5):
    at.run()
    if at.session_state["record_lg"]["status"] == "finished": break
rec = at.session_state["record_lg"]
k = [x for x in rec["results"] if x.endswith("|0|0")][0]
print("40102 point stored as:", rec["results"][k])
print("KPIs:", [(m.label.split(" (")[0], m.value) for m in at.metric if m.label.split(" (")[0] in ("SoLV", "ATRP", "Found in")])
print("matched by listing id (no fallback note):", not any("Matched by" in c.value for c in at.caption), "| errors:", errs(at)[:1])
