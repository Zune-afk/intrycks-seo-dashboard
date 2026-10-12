import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
os.environ.setdefault("INTRYCKS_DATA_DIR", tempfile.mkdtemp(prefix="intrycks-test-"))
DATA = Path(os.environ["INTRYCKS_DATA_DIR"])
import sys, json, glob
import harness
from checks import same
from streamlit.testing.v1 import AppTest
APP = str(ROOT / "app.py")
at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.secrets["teamwork"] = {"site": "intrycks", "api_key": "tw-key"}
at.run(); at.segmented_control(key="mode").set_value("Live").run()
at.switch_page("views/technical_audit.py"); at.run()
at.text_input(key="ta_target").input("client.com"); at.button(key="FormSubmitter:ta_form-Start crawl").click().run()
for _ in range(4):
    at.run()
    if at.session_state["record_ta"]["status"] == "finished": break
# owners are saved with the audit; set them on the saved file the way the Owner column does, then reopen
f = glob.glob(str(DATA / "saved_results" / "crawl-*.json"))[0]
rec = json.load(open(f)); rec["owners"] = {"no_title": "TJ", "http_4xx": "Alaina", "broken_links": "Developer"}; json.dump(rec, open(f, "w"))
at.session_state["record_ta"] = rec; at.run()
key = "ta-" + rec["key"]
same("Teamwork people loaded for the Owner column", sorted(at.session_state["teamwork_cache"]["people"]),
     ["Alaina Smith", "Bob Jones", "TJ Brown", "ZunNurain Khalid"])
same("findings with an owner are picked for sending",
     sorted([m for m in at.multiselect if m.key and m.key.startswith(f"{key}-twpick")][0].value),
     ["Missing title tags", "Pages returning 4xx errors", "Pages with broken links"])
at.selectbox(key=f"{key}-twproject").set_value("Client Dental SEO").run()
at.selectbox(key=f"{key}-twlist").set_value("Technical fixes").run()
at.button(key=f"{key}-twgo").click().run()
# TJ is TJ Brown (13), Alaina is Alaina Smith (12); Developer has no Teamwork account, so nobody is assigned.
same("each task assigned to its owner's Teamwork account",
     sorted((t["name"].split(" (")[0], t.get("assignees")) for t in harness.TW_POSTS), [
         ("Missing title tags", {"userIds": [13]}), ("Pages returning 4xx errors", {"userIds": [12]}),
         ("Pages with broken links", None)])
same("no errors", [e.value for e in at.exception], [])
print("Teamwork owners: OK")
