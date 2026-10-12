import os
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
os.environ.setdefault("INTRYCKS_DATA_DIR", tempfile.mkdtemp(prefix="intrycks-test-"))
DATA = Path(os.environ["INTRYCKS_DATA_DIR"])
import sys, re
import harness
from checks import same, has, identifies_only
from streamlit.testing.v1 import AppTest
APP = str(ROOT / "app.py")
HTTPS = "https:" + "/" * 2
def errs(at): return [e.value for e in at.exception]

# unit checks
sys.path.insert(0, str(ROOT))
import teamwork as tw
people = {"ZunNurain Khalid": 11, "Alaina Smith": 12, "TJ Brown": 13, "Bob Jones": 14}
same("owners matched to Teamwork people by first name",
     {o: tw.match_person(o, people) for o in ["TJ", "Alaina", "ZunNurain", "Developer", "Unassigned"]},
     {"TJ": "TJ Brown", "Alaina": "Alaina Smith", "ZunNurain": "ZunNurain Khalid", "Developer": None, "Unassigned": None})

at = AppTest.from_file(APP, default_timeout=120)
at.secrets["dataforseo"] = {"login": "a", "password": "b"}
at.secrets["teamwork"] = {"site": "intrycks", "api_key": "tw-key"}
at.run()
at.segmented_control(key="mode").set_value("Live").run()
at.switch_page("views/technical_audit.py"); at.run()
at.text_input(key="ta_target").input("client.com")
at.button(key="FormSubmitter:ta_form-Start crawl").click().run()
for _ in range(4):
    at.run()
    if at.session_state["record_ta"]["status"] == "finished": break
same("crawl finished without errors", (at.session_state["record_ta"]["status"], errs(at)), ("finished", []))
key = "ta-" + at.session_state["record_ta"]["key"]
same("Teamwork projects offered", at.selectbox(key=f"{key}-twproject").options, ["Client Dental SEO", "Intrycks internal"])
at.selectbox(key=f"{key}-twproject").set_value("Client Dental SEO").run()
same("task lists offered", at.selectbox(key=f"{key}-twlist").options, ["Technical fixes", "Content"])
at.selectbox(key=f"{key}-twlist").set_value("Technical fixes").run()
ms = [m for m in at.multiselect if m.key and m.key.startswith(f"{key}-twpick")][0]
ms.set_value(["Missing title tags", "Pages returning 4xx errors"]).run()
at.checkbox(key=f"{key}-twdue").check().run()
btn = at.button(key=f"{key}-twgo")
same("send button", (btn.label, btn.disabled), ("Create 2 tasks in Teamwork", False))
btn.click().run()
same("no errors after sending", errs(at), [])
due = (date.today() + timedelta(days=7)).isoformat()
# Both findings are Critical, so high priority; nobody was picked as owner, so nobody is assigned.
same("tasks created", [(t["name"], t.get("priority"), t.get("dueAt"), t.get("assignees")) for t in harness.TW_POSTS], [
    ("Missing title tags (1 page) on client.com", "high", due, None),
    ("Pages returning 4xx errors (1 page) on client.com", "high", due, None)])
desc = harness.TW_POSTS[0]["description"]
same("task text opens with What", desc.splitlines()[0], "What: Pages with an empty or missing title tag.")
has("task text lists the full URL with its evidence", desc, f"- {HTTPS}client.com/faq/  (No title)")
identifies_only("task text", desc)
same("success messages link to each task", [re.findall(r"\(([^)]+)\)", s.value)[0] for s in at.success],
     [HTTPS + "intrycks.teamwork.com/app/tasks/70001", HTTPS + "intrycks.teamwork.com/app/tasks/70002"])
sent = at.session_state["record_ta"].get("teamwork") or {}
same("sent tasks saved with the audit", {fid: s["url"] for fid, s in sent.items()},
     {"no_title": HTTPS + "intrycks.teamwork.com/app/tasks/70001", "http_4xx": HTTPS + "intrycks.teamwork.com/app/tasks/70002"})

# retry without optional fields when Teamwork rejects them
harness.TW_REJECT_OPTIONAL["on"] = True
[m for m in at.multiselect if m.key and m.key.startswith(f"{key}-twpick")][0].set_value(["Duplicate titles"]).run()
at.button(key=f"{key}-twgo").click().run()
same("rejected priority and due date: created without them", sorted(harness.TW_POSTS[-1].keys()), ["description", "name"])
has("and the dashboard says so", at.success[-1].value, "created without priority or due date")
# duplicates are guarded
[m for m in at.multiselect if m.key and m.key.startswith(f"{key}-twpick")][0].set_value(["Missing title tags"]).run()
same("a finding already sent isn't sent twice", (at.button(key=f"{key}-twgo").disabled, at.button(key=f"{key}-twgo").label),
     (True, "Create 0 tasks in Teamwork"))
same("tasks created in total", len(harness.TW_POSTS), 3)
print("Teamwork: OK")
